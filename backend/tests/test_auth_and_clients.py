import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import create_app


@pytest.fixture()
def client():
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


def _register(client: TestClient, firm_name: str, email: str, password: str = "StrongPass123!"):
    resp = client.post(
        "/api/auth/register",
        json={
            "firm_name": firm_name,
            "full_name": f"CA {firm_name}",
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_check(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_register_login_and_me(client: TestClient):
    reg = _register(client, "Mehta & Associates", "ca@mehta.in")
    token = reg["access_token"]
    assert reg["firm"]["firm_name"] == "Mehta & Associates"
    assert reg["user"]["role"] == "admin"

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "firm_name": "Other Firm",
            "full_name": "Other CA",
            "email": "ca@mehta.in",
            "password": "AnotherPassword1!",
        },
    )
    assert dup.status_code == 409

    # Login succeeds with valid password, fails with wrong password
    bad = client.post("/api/auth/login", json={"email": "ca@mehta.in", "password": "wrong"})
    assert bad.status_code == 401

    good = client.post("/api/auth/login", json={"email": "ca@mehta.in", "password": "StrongPass123!"})
    assert good.status_code == 200
    assert good.json()["access_token"]

    # /me requires auth
    assert client.get("/api/auth/me").status_code == 401
    me = client.get("/api/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "ca@mehta.in"


def test_client_crud_and_multi_tenant_isolation(client: TestClient):
    firm_a = _register(client, "Firm A", "a@firms.in")
    firm_b = _register(client, "Firm B", "b@firms.in")
    hdr_a = _auth_header(firm_a["access_token"])
    hdr_b = _auth_header(firm_b["access_token"])

    # Firm A creates a client
    created = client.post(
        "/api/clients",
        headers=hdr_a,
        json={
            "business_name": "Apex Traders",
            "gstin": "27 aabcu9603r1zm",
            "contact_name": "Ramesh",
            "contact_phone": "+919876543210",
            "filing_cycle": "monthly",
        },
    )
    assert created.status_code == 201, created.text
    c_a = created.json()
    assert c_a["firm_id"] == firm_a["firm"]["id"]
    assert c_a["gstin"] == "27AABCU9603R1ZM"
    assert len(c_a["magic_token"]) >= 32

    # Firm B cannot see, get, update, rotate, or delete Firm A's client
    assert client.get("/api/clients", headers=hdr_b).json() == []
    assert client.get(f"/api/clients/{c_a['id']}", headers=hdr_b).status_code == 404
    assert (
        client.patch(
            f"/api/clients/{c_a['id']}",
            headers=hdr_b,
            json={"business_name": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.post(f"/api/clients/{c_a['id']}/rotate-magic-link", headers=hdr_b).status_code == 404
    assert client.delete(f"/api/clients/{c_a['id']}", headers=hdr_b).status_code == 404

    # Firm A can update, rotate magic link, and delete
    old_token = c_a["magic_token"]
    upd = client.patch(
        f"/api/clients/{c_a['id']}",
        headers=hdr_a,
        json={"business_name": "Apex Traders Pvt Ltd", "chase_enabled": False},
    )
    assert upd.status_code == 200
    assert upd.json()["business_name"] == "Apex Traders Pvt Ltd"
    assert upd.json()["chase_enabled"] is False

    rot = client.post(f"/api/clients/{c_a['id']}/rotate-magic-link", headers=hdr_a)
    assert rot.status_code == 200
    assert rot.json()["magic_token"] != old_token

    assert client.delete(f"/api/clients/{c_a['id']}", headers=hdr_a).status_code == 204
    assert client.get("/api/clients", headers=hdr_a).json() == []


def test_client_csv_bulk_import(client: TestClient):
    firm = _register(client, "Import Firm", "import@firms.in")
    hdr = _auth_header(firm["access_token"])

    csv_data = (
        "business_name,gstin,contact_name,contact_phone,filing_cycle\n"
        "Shree Ganesh Hardware,27aabcu9603r1zm,Suresh,+919800000001,monthly\n"
        ",27aabcu9603r1zm,NoName,+919800000002,monthly\n"
        "Bad GSTIN Corp,INVALIDGSTINTOOLONG123,Bob,+919800000004,monthly\n"
        "Kaveri Textiles,29aaacb1234f1z1,Anita,+919800000003,quarterly\n"
    )
    resp = client.post(
        "/api/clients/import-csv",
        headers=hdr,
        files={"file": ("clients.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["created_count"] == 2
    assert body["skipped_count"] == 2
    assert len(body["errors"]) == 2
    assert len(body["clients"]) == 2
