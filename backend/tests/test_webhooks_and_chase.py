import hashlib
import hmac
import json
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.main import create_app


APP_SECRET = "test-meta-app-secret"
VERIFY_TOKEN = "test-verify-token"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("MOCK_EXTRACTION", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("META_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("META_VERIFY_TOKEN", VERIFY_TOKEN)
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    app = create_app()

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def _sign(raw_body: bytes, secret: str = APP_SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _register_and_add_client(client: TestClient, firm_name: str, email: str, phone: str):
    reg = client.post(
        "/api/auth/register",
        json={
            "firm_name": firm_name,
            "full_name": f"CA {firm_name}",
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    cli = client.post(
        "/api/clients",
        headers=hdr,
        json={
            "business_name": f"{firm_name} Client",
            "contact_phone": phone,
            "chase_enabled": True,
        },
    ).json()
    return hdr, cli


def _wa_payload(wamid: str, from_phone: str, media_id: str = "media_123") -> bytes:
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "id": wamid,
                                        "from": from_phone,
                                        "type": "image",
                                        "image": {
                                            "id": media_id,
                                            "mime_type": "image/jpeg",
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            ],
        }
    ).encode("utf-8")


def test_whatsapp_webhook_get_verification(client: TestClient):
    ok = client.get(
        f"/api/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token={VERIFY_TOKEN}&hub.challenge=123456"
    )
    assert ok.status_code == 200
    assert ok.text == "123456"

    bad = client.get(
        "/api/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=123456"
    )
    assert bad.status_code == 403


def test_whatsapp_webhook_hmac_and_idempotency(client: TestClient):
    _register_and_add_client(client, "Mehta CA", "mehta@ca.in", "+919876543210")
    body = _wa_payload("wamid.HBgM919876543210", "919876543210", "img_001")

    # Missing or invalid HMAC -> 403
    assert client.post("/api/webhooks/whatsapp", content=body).status_code == 403
    assert (
        client.post(
            "/api/webhooks/whatsapp",
            content=body,
            headers={"X-Hub-Signature-256": _sign(body, "wrong-secret")},
        ).status_code
        == 403
    )

    with patch("app.routes.webhooks.process_whatsapp_media_task.delay") as mock_delay:
        t0 = time.perf_counter()
        resp = client.post(
            "/api/webhooks/whatsapp",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _sign(body),
            },
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert resp.status_code == 200
        assert elapsed_ms < 500
        assert resp.json() == {"status": "ok", "queued": 1, "duplicates": 0, "ignored": 0}
        assert mock_delay.call_count == 1

        # Re-delivering exact same wamid is ignored idempotently
        dup = client.post(
            "/api/webhooks/whatsapp",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _sign(body),
            },
        )
        assert dup.status_code == 200
        assert dup.json() == {"status": "ok", "queued": 0, "duplicates": 1, "ignored": 0}
        assert mock_delay.call_count == 1

    # Unknown sender phone is safely ignored
    unknown_body = _wa_payload("wamid.UNKNOWN", "910000000000", "img_999")
    with patch("app.routes.webhooks.process_whatsapp_media_task.delay") as mock_delay:
        unk = client.post(
            "/api/webhooks/whatsapp",
            content=unknown_body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _sign(unknown_body),
            },
        )
        assert unk.status_code == 200
        assert unk.json()["ignored"] == 1
        assert mock_delay.call_count == 0


def test_chase_trigger_isolation_and_idempotency(client: TestClient):
    hdr_a, cli_pending = _register_and_add_client(client, "Firm A", "a@ca.in", "+919811111111")
    cli_uploaded = client.post(
        "/api/clients",
        headers=hdr_a,
        json={"business_name": "Uploaded Client", "contact_phone": "+919822222222", "chase_enabled": True},
    ).json()
    _hdr_b, _cli_b = _register_and_add_client(client, "Firm B", "b@ca.in", "+919833333333")

    # Upload one PDF for cli_uploaded in 2026-11
    client.post(
        f"/api/intake/magic/{cli_uploaded['magic_token']}",
        data={"filing_month": "2026-11"},
        files=[("files", ("bill.pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n", "application/pdf"))],
    )

    # First chase for Firm A on reminder day 1: only cli_pending should receive a reminder
    r1 = client.post(
        "/api/chase/trigger",
        headers=hdr_a,
        json={"filing_month": "2026-11", "reminder_day": 1},
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["sent_count"] == 1
    assert b1["skipped_uploaded"] == 1
    assert b1["sent_client_ids"] == [cli_pending["id"]]

    # Second chase on same day 1 is strictly idempotent
    r2 = client.post(
        "/api/chase/trigger",
        headers=hdr_a,
        json={"filing_month": "2026-11", "reminder_day": 1},
    )
    assert r2.status_code == 200
    assert r2.json()["sent_count"] == 0
    assert r2.json()["skipped_already_chased"] == 1

    # Day 5 reminder IS allowed
    r3 = client.post(
        "/api/chase/trigger",
        headers=hdr_a,
        json={"filing_month": "2026-11", "reminder_day": 5},
    )
    assert r3.status_code == 200
    assert r3.json()["sent_count"] == 1
