import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Client, User
from app.schemas import BulkImportResult, ClientCreate, ClientOut, ClientUpdate
from app.security import generate_magic_token, get_current_user
from app.services.gst_validator import normalize_gstin

router = APIRouter(prefix="/api/clients", tags=["clients"])


def _get_firm_client_or_404(db: Session, firm_id: str, client_id: str) -> Client:
    client = (
        db.query(Client)
        .filter(Client.id == client_id, Client.firm_id == firm_id)
        .first()
    )
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


@router.get("", response_model=list[ClientOut])
def list_clients(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Client)
        .filter(Client.firm_id == current_user.firm_id)
        .order_by(Client.business_name.asc())
        .all()
    )


@router.post("", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client = Client(
        firm_id=current_user.firm_id,
        business_name=payload.business_name.strip(),
        gstin=normalize_gstin(payload.gstin) or None,
        contact_name=payload.contact_name.strip() if payload.contact_name else None,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        filing_cycle=payload.filing_cycle,
        magic_token=generate_magic_token(),
        chase_enabled=payload.chase_enabled,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_firm_client_or_404(db, current_user.firm_id, client_id)


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: str,
    payload: ClientUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client = _get_firm_client_or_404(db, current_user.firm_id, client_id)
    updates = payload.model_dump(exclude_unset=True)
    if "business_name" in updates and updates["business_name"] is not None:
        client.business_name = updates["business_name"].strip()
    if "gstin" in updates:
        client.gstin = normalize_gstin(updates["gstin"]) or None
    if "contact_name" in updates:
        client.contact_name = updates["contact_name"].strip() if updates["contact_name"] else None
    if "contact_phone" in updates:
        client.contact_phone = updates["contact_phone"].strip() if updates["contact_phone"] else None
    if "filing_cycle" in updates and updates["filing_cycle"] is not None:
        client.filing_cycle = updates["filing_cycle"]
    if "chase_enabled" in updates and updates["chase_enabled"] is not None:
        client.chase_enabled = updates["chase_enabled"]

    db.commit()
    db.refresh(client)
    return client


@router.post("/{client_id}/rotate-magic-link", response_model=ClientOut)
def rotate_magic_link(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client = _get_firm_client_or_404(db, current_user.firm_id, client_id)
    client.magic_token = generate_magic_token()
    db.commit()
    db.refresh(client)
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client = _get_firm_client_or_404(db, current_user.firm_id, client_id)
    db.delete(client)
    db.commit()


@router.post("/import-csv", response_model=BulkImportResult, status_code=status.HTTP_201_CREATED)
async def import_clients_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="CSV file must be 5 MB or smaller",
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded",
        )

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "business_name" not in [f.strip().lower() for f in reader.fieldnames]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must include a 'business_name' header column",
        )

    created: list[Client] = []
    errors: list[str] = []
    skipped = 0

    for row_num, raw_row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        business_name = row.get("business_name", "")[:200]
        if not business_name:
            skipped += 1
            errors.append(f"Row {row_num}: missing business_name")
            continue

        raw_gstin = normalize_gstin(row.get("gstin")) or None
        if raw_gstin and len(raw_gstin) > 15:
            skipped += 1
            errors.append(f"Row {row_num}: GSTIN exceeds 15 characters ({raw_gstin})")
            continue

        contact_name = (row.get("contact_name") or "")[:150] or None
        contact_phone = (row.get("contact_phone") or "")[:20] or None

        filing_cycle = row.get("filing_cycle", "monthly").lower()
        if filing_cycle not in {"monthly", "quarterly"}:
            filing_cycle = "monthly"

        client = Client(
            firm_id=current_user.firm_id,
            business_name=business_name,
            gstin=raw_gstin,
            contact_name=contact_name,
            contact_phone=contact_phone,
            filing_cycle=filing_cycle,
            magic_token=generate_magic_token(),
            chase_enabled=True,
        )
        db.add(client)
        created.append(client)

    db.commit()
    for c in created:
        db.refresh(c)

    return BulkImportResult(
        created_count=len(created),
        skipped_count=skipped,
        errors=errors,
        clients=[ClientOut.model_validate(c) for c in created],
    )
