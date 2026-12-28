import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.main import create_app
from app.services import storage
from app.services.vision_extractor import preprocess_for_vision


def _make_png_bytes(width: int = 800, height: int = 600) -> bytes:
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("MOCK_EXTRACTION", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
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


def _create_firm_and_client(client: TestClient) -> tuple[str, dict]:
    reg = client.post(
        "/api/auth/register",
        json={
            "firm_name": "Patel CA Firm",
            "full_name": "CA Patel",
            "email": "ca@patel.in",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}

    c = client.post(
        "/api/clients",
        headers=hdr,
        json={"business_name": "Surya Enterprises", "gstin": "27AABCU9603R1ZM"},
    )
    assert c.status_code == 201
    return token, c.json()


def test_magic_byte_validation():
    mime, ext = storage.validate_upload_bytes(_make_pdf_bytes())
    assert (mime, ext) == ("application/pdf", "pdf")

    mime, ext = storage.validate_upload_bytes(_make_png_bytes())
    assert (mime, ext) == ("image/png", "png")

    with pytest.raises(ValueError, match="Unsupported file format"):
        storage.validate_upload_bytes(b"not actually a pdf file at all")

    with pytest.raises(ValueError, match="15 MB"):
        storage.validate_upload_bytes(b"%PDF-" + b"0" * (storage.MAX_UPLOAD_BYTES + 10))


def test_preprocess_resizes_wide_images():
    wide_png = _make_png_bytes(width=2400, height=1200)
    out_bytes, out_mime = preprocess_for_vision(wide_png, "image/png")
    assert out_mime == "image/jpeg"
    with Image.open(io.BytesIO(out_bytes)) as img:
        assert img.width == 1600
        assert img.height == 800


def test_magic_upload_end_to_end_flags_and_duplicates(client: TestClient):
    _, cli = _create_firm_and_client(client)
    magic_token = cli["magic_token"]

    # Unknown token -> 404
    assert client.get("/api/intake/magic/invalid-token").status_code == 404

    # Public info
    info = client.get(f"/api/intake/magic/{magic_token}")
    assert info.status_code == 200
    assert info.json()["firm_name"] == "Patel CA Firm"
    assert info.json()["client_name"] == "Surya Enterprises"

    # Batch upload: clean + mismatch + badgstin + spoofed non-pdf
    clean_png = _make_png_bytes()
    mismatch_png = _make_png_bytes()
    badgstin_pdf = _make_pdf_bytes()
    fake_pdf = b"hello world spoofed content"

    resp = client.post(
        f"/api/intake/magic/{magic_token}",
        data={"filing_month": "2026-11"},
        files=[
            ("files", ("clean_bill.png", clean_png, "image/png")),
            ("files", ("mismatch_bill.png", mismatch_png, "image/png")),
            ("files", ("badgstin_bill.pdf", badgstin_pdf, "application/pdf")),
            ("files", ("spoofed.pdf", fake_pdf, "application/pdf")),
        ],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["accepted_count"] == 3
    assert body["duplicate_count"] == 0
    assert body["rejected_count"] == 1

    by_name = {r["filename"]: r for r in body["results"]}
    assert by_name["clean_bill.png"]["status"] == "EXTRACTED"
    assert by_name["clean_bill.png"]["validation_flags"] == []

    assert by_name["mismatch_bill.png"]["status"] == "FLAGGED"
    assert "TOTAL_MISMATCH_INR_50.00" in by_name["mismatch_bill.png"]["validation_flags"]

    assert by_name["badgstin_bill.pdf"]["status"] == "FLAGGED"
    assert "INVALID_GSTIN_CHECKSUM" in by_name["badgstin_bill.pdf"]["validation_flags"]

    assert by_name["spoofed.pdf"]["status"] == "UNSUPPORTED_FILE"

    # Re-uploading the exact same filename triggers duplicate detection
    # and MUST NOT inflate dashboard uploaded_count
    dup_resp = client.post(
        f"/api/intake/magic/{magic_token}",
        data={"filing_month": "2026-11"},
        files=[("files", ("clean_bill.png", clean_png, "image/png"))],
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["duplicate_count"] == 1
    assert dup_resp.json()["results"][0]["status"] == "DUPLICATE_SKIPPED"
    assert dup_resp.json()["results"][0]["document_id"] is None


def test_local_signed_url_access_control(client: TestClient):
    key = storage.build_storage_key("firm-1", "client-1", "2026-11", "pdf")
    pdf = _make_pdf_bytes()
    storage.upload_bytes(key, pdf, "application/pdf")

    url = storage.generate_presigned_url(key, expires_in=60)
    ok = client.get(url)
    assert ok.status_code == 200
    assert ok.content == pdf

    # Tampered signature -> 403
    assert client.get(url + "deadbeef").status_code == 403

    # Expired URL -> 403
    expired_url = storage.generate_presigned_url(key, expires_in=-5)
    assert client.get(expired_url).status_code == 403
    assert time.time() > 0
