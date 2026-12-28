import io
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.main import create_app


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


def _register_firm(client: TestClient, firm_name: str, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "firm_name": firm_name,
            "full_name": f"CA {firm_name}",
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_review_queue_verify_delete_and_exports(client: TestClient):
    hdr_a = _register_firm(client, "Alpha CA", "alpha@ca.in")
    hdr_b = _register_firm(client, "Beta CA", "beta@ca.in")

    cli = client.post(
        "/api/clients",
        headers=hdr_a,
        json={"business_name": "Kaveri Foods Pvt Ltd", "gstin": "27AABCU9603R1ZM"},
    ).json()

    # Upload 2 bills via magic link: 1 clean interstate, 1 mismatch intra-state
    up = client.post(
        f"/api/intake/magic/{cli['magic_token']}",
        data={"filing_month": "2026-11"},
        files=[
            ("files", ("interstate_bill.pdf", _make_pdf_bytes(), "application/pdf")),
            ("files", ("mismatch_bill.pdf", _make_pdf_bytes(), "application/pdf")),
        ],
    )
    assert up.status_code == 201

    # Dashboard summary check
    dash = client.get("/api/dashboard/summary?month=2026-11", headers=hdr_a)
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_clients"] == 1
    assert d["clients_with_uploads"] == 1
    assert d["clients_uploaded_pct"] == 100.0
    assert d["pending_review_count"] == 2
    assert d["verified_count"] == 0
    assert d["clients"][0]["flagged_count"] == 1

    # Firm B sees empty queue and cannot access Firm A's exports
    assert client.get("/api/review-queue?month=2026-11", headers=hdr_b).json()["total"] == 0
    assert client.get(f"/api/clients/{cli['id']}/export?month=2026-11&format=xlsx", headers=hdr_b).status_code == 404

    # Firm A lists review queue with presigned URLs
    queue = client.get("/api/review-queue?month=2026-11", headers=hdr_a).json()
    assert queue["total"] == 2
    flagged_item = next(i for i in queue["items"] if i["document_status"] == "FLAGGED")
    assert flagged_item["presigned_url"].startswith("/api/files/local?")
    # Presigned URL actually serves the uploaded PDF
    assert client.get(flagged_item["presigned_url"]).status_code == 200

    # Cross-firm verify & delete blocked
    assert (
        client.patch(
            f"/api/invoices/{flagged_item['id']}/verify",
            headers=hdr_b,
            json={"grand_total": "11800.00"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/invoices/{flagged_item['id']}", headers=hdr_b).status_code == 404

    # Verify the flagged invoice WITHOUT fixing grand_total -> still retains mismatch flag
    # Now export Excel BEFORE verifying the second one to check amber highlighting
    xlsx_before = client.get(
        f"/api/clients/{cli['id']}/export?month=2026-11&format=xlsx",
        headers=hdr_a,
    )
    assert xlsx_before.status_code == 200
    assert "DocChase_Kaveri_Foods_Pvt_Ltd_2026-11.xlsx" in xlsx_before.headers["content-disposition"]

    wb = load_workbook(io.BytesIO(xlsx_before.content), data_only=False)
    assert wb.sheetnames == ["GSTR_Invoices", "Summary"]
    ws = wb["GSTR_Invoices"]
    assert ws.freeze_panes == "A2"
    # Row 4 is totals row (header=1, 2 data rows=2,3, totals=4)
    assert ws["F4"].value == "=SUM(F2:F3)"
    assert ws["G4"].value == "=SUM(G2:G3)"
    assert ws["H4"].value == "=SUM(H2:H3)"
    assert ws["I4"].value == "=SUM(I2:I3)"
    assert ws["J4"].value == "=SUM(J2:J3)"
    # Verify amber fill on flagged unverified row
    fills = {ws.cell(row=r, column=1).fill.start_color.rgb for r in (2, 3)}
    assert any(rgb and rgb.endswith("FEF3C7") for rgb in fills)

    summary = wb["Summary"]
    assert summary["B12"].value == "=GSTR_Invoices!F4"
    assert summary["B16"].value == "=GSTR_Invoices!J4"

    # Now fix the flagged invoice and verify it -> flags become [] and status becomes VERIFIED
    verify_resp = client.patch(
        f"/api/invoices/{flagged_item['id']}/verify",
        headers=hdr_a,
        json={
            "supplier_name": flagged_item["supplier_name"],
            "supplier_gstin": flagged_item["supplier_gstin"],
            "invoice_no": flagged_item["invoice_no"],
            "invoice_date": flagged_item["invoice_date"],
            "hsn_sac": flagged_item["hsn_sac"],
            "taxable_value": "10000.00",
            "cgst": "900.00",
            "sgst": "900.00",
            "igst": "0.00",
            "grand_total": "11800.00",
        },
    )
    assert verify_resp.status_code == 200
    v = verify_resp.json()
    assert v["is_verified"] is True
    assert v["document_status"] == "VERIFIED"
    assert v["validation_flags"] == []

    # Export Tally Prime XML (verified_only=true)
    xml_resp = client.get(
        f"/api/clients/{cli['id']}/export?month=2026-11&format=tally_xml&verified_only=true",
        headers=hdr_a,
    )
    assert xml_resp.status_code == 200
    root = ET.fromstring(xml_resp.content)
    assert root.tag == "ENVELOPE"
    vouchers = root.findall(".//VOUCHER")
    assert len(vouchers) == 1
    entries = vouchers[0].findall("ALLLEDGERENTRIES.LIST")
    # Party credit + Purchase debit + Input CGST debit + Input SGST debit = 4 entries
    assert len(entries) == 4
    total_signed = sum(float(e.find("AMOUNT").text) for e in entries)
    assert abs(total_signed) < 0.01  # strictly balanced voucher

    # Delete invoice removes it from queue
    del_resp = client.delete(f"/api/invoices/{flagged_item['id']}", headers=hdr_a)
    assert del_resp.status_code == 204
    assert client.get("/api/review-queue?month=2026-11", headers=hdr_a).json()["total"] == 1


def test_empty_excel_export_has_no_circular_ref_and_tally_round_off(client: TestClient):
    hdr = _register_firm(client, "EdgeCase CA", "edge@ca.in")
    cli = client.post(
        "/api/clients",
        headers=hdr,
        json={"business_name": "Zero Bills Co", "gstin": "27AABCU9603R1ZM"},
    ).json()

    # Empty month Excel export must NOT emit =SUM(F2:F2) circular reference
    empty_xlsx = client.get(
        f"/api/clients/{cli['id']}/export?month=2026-10&format=xlsx",
        headers=hdr,
    )
    assert empty_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(empty_xlsx.content), data_only=False)
    ws = wb["GSTR_Invoices"]
    for col in ("F", "G", "H", "I", "J"):
        assert ws[f"{col}2"].value == 0.0

    # Tally XML with a ₹50 mismatch must auto-balance via Round Off ledger
    client.post(
        f"/api/intake/magic/{cli['magic_token']}",
        data={"filing_month": "2026-11"},
        files=[("files", ("mismatch_bill.pdf", _make_pdf_bytes(), "application/pdf"))],
    )
    xml_resp = client.get(
        f"/api/clients/{cli['id']}/export?month=2026-11&format=tally_xml",
        headers=hdr,
    )
    assert xml_resp.status_code == 200
    root = ET.fromstring(xml_resp.content)
    entries = root.findall(".//VOUCHER/ALLLEDGERENTRIES.LIST")
    ledger_names = [e.find("LEDGERNAME").text for e in entries]
    assert "Round Off" in ledger_names
    total_signed = sum(float(e.find("AMOUNT").text) for e in entries)
    assert abs(total_signed) < 0.01
