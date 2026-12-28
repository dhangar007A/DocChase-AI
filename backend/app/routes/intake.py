from urllib.parse import unquote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Client, Document, Firm
from app.schemas import MagicLinkInfoOut, MagicUploadFileResult, MagicUploadResponse
from app.services import storage
from app.services.pipeline import process_document

router = APIRouter(tags=["intake"])

MAX_FILES_PER_BATCH = 20


@router.get("/api/intake/magic/{magic_token}", response_model=MagicLinkInfoOut)
def get_magic_link_info(magic_token: str, db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.magic_token == magic_token).first()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or expired upload link")
    firm = db.query(Firm).filter(Firm.id == client.firm_id).first()
    return MagicLinkInfoOut(
        firm_name=firm.firm_name if firm else "DocChase AI Firm",
        client_name=client.business_name,
        client_gstin=client.gstin,
        filing_cycle=client.filing_cycle,
    )


@router.post("/api/intake/magic/{magic_token}", response_model=MagicUploadResponse, status_code=status.HTTP_201_CREATED)
async def magic_upload(
    magic_token: str,
    filing_month: str = Form(...),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    client = db.query(Client).filter(Client.magic_token == magic_token).first()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or expired upload link")

    filing_month = filing_month.strip()
    if not storage.is_valid_filing_month(filing_month):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="filing_month must be in YYYY-MM format",
        )

    if len(files) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided")
    if len(files) > MAX_FILES_PER_BATCH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {MAX_FILES_PER_BATCH} files allowed per batch",
        )

    results: list[MagicUploadFileResult] = []
    accepted = 0
    duplicates = 0
    rejected = 0

    for upload in files:
        filename = (upload.filename or "invoice").strip()[:255]
        raw_bytes = await upload.read()

        try:
            mime_type, ext = storage.validate_upload_bytes(raw_bytes)
        except ValueError as exc:
            rejected += 1
            results.append(
                MagicUploadFileResult(
                    filename=filename,
                    status="UNSUPPORTED_FILE",
                    detail=str(exc),
                )
            )
            continue

        storage_key = storage.build_storage_key(client.firm_id, client.id, filing_month, ext)
        storage.upload_bytes(storage_key, raw_bytes, mime_type)

        doc = Document(
            firm_id=client.firm_id,
            client_id=client.id,
            filing_month=filing_month,
            storage_key=storage_key,
            original_filename=filename,
            mime_type=mime_type,
            source="web",
            status="QUEUED",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        doc, invoice, is_duplicate = process_document(db, doc, raw_bytes=raw_bytes)
        if is_duplicate:
            dup_detail = doc.error_message
            dup_storage_key = doc.storage_key
            db.delete(doc)
            db.commit()
            try:
                storage.delete_object(dup_storage_key)
            except Exception:
                pass
            duplicates += 1
            results.append(
                MagicUploadFileResult(
                    filename=filename,
                    document_id=None,
                    status="DUPLICATE_SKIPPED",
                    detail=dup_detail,
                )
            )
            continue

        accepted += 1
        results.append(
            MagicUploadFileResult(
                filename=filename,
                document_id=doc.id,
                invoice_id=invoice.id if invoice else None,
                status=doc.status,
                validation_flags=invoice.validation_flags if invoice else [],
                detail=doc.error_message,
            )
        )

    return MagicUploadResponse(
        filing_month=filing_month,
        client_name=client.business_name,
        accepted_count=accepted,
        duplicate_count=duplicates,
        rejected_count=rejected,
        results=results,
    )


@router.get("/api/files/local", include_in_schema=False)
def serve_local_signed_file(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
):
    decoded_key = unquote(key)
    if not storage.verify_local_signature(decoded_key, exp, sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or expired file signature",
        )
    try:
        data = storage.download_bytes(decoded_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    mime_type = storage.detect_mime_from_magic_bytes(data) or "application/octet-stream"
    return Response(
        content=data,
        media_type=mime_type,
        headers={"Content-Disposition": "inline"},
    )
