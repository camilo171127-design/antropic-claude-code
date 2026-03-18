import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app import client_service
from app.database import get_db
from app.invoice_extractor import extract_invoice_data
from app.models import (
    ExtractedInvoiceData,
    InvoiceConfirmation,
    SiigoInvoiceResponse,
)
from app.siigo_client import SiigoClient

router = APIRouter(tags=["siigo"])

# In-memory store: extraction_id → (client_name, extracted_data)
pending_extractions: dict[str, tuple[str, ExtractedInvoiceData]] = {}

ALLOWED_MEDIA_TYPES = {
    "image/jpeg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
    "image/gif": "image/gif",
}


async def _get_siigo_client(client_name: str, db: AsyncSession) -> SiigoClient:
    """Resolve client credentials from DB and return a SiigoClient."""
    creds = await client_service.get_siigo_credentials(db, client_name)
    if not creds:
        raise HTTPException(
            status_code=404,
            detail=f"Cliente '{client_name}' no encontrado o sin credenciales Siigo configuradas",
        )
    return SiigoClient(username=creds[0], access_key=creds[1])


@router.post("/extract", response_model=dict)
async def extract_invoice(
    client_name: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload an invoice image to extract its data using Claude Vision.

    Requires client_name to validate the client exists before processing.
    """
    # Validate client exists with Siigo credentials
    client = await client_service.get_client(db, client_name)
    if not client:
        raise HTTPException(status_code=404, detail=f"Cliente '{client_name}' no encontrado")

    if file.content_type not in ALLOWED_MEDIA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de archivo no soportado: {file.content_type}. "
            f"Usa: {', '.join(ALLOWED_MEDIA_TYPES.keys())}",
        )

    image_bytes = await file.read()
    if len(image_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="La imagen no debe superar 20MB")

    try:
        extracted = await extract_invoice_data(
            image_bytes, ALLOWED_MEDIA_TYPES[file.content_type]
        )
    except Exception as e:
        raise HTTPException(
            status_code=422,
            detail=f"Error al extraer datos de la imagen: {str(e)}",
        )

    extraction_id = str(uuid.uuid4())
    pending_extractions[extraction_id] = (client_name, extracted)

    return {
        "extraction_id": extraction_id,
        "client_name": client_name,
        "extracted_data": extracted.model_dump(),
        "message": "Datos extraidos correctamente. Revisa los datos y confirma "
        "enviando un POST a /siigo/confirm con el extraction_id y client_name.",
    }


@router.post("/confirm", response_model=SiigoInvoiceResponse)
async def confirm_and_create(
    confirmation: InvoiceConfirmation,
    db: AsyncSession = Depends(get_db),
):
    """Confirm extracted data and create the invoice in Siigo."""
    if confirmation.extraction_id not in pending_extractions:
        raise HTTPException(
            status_code=404,
            detail="extraction_id no encontrado. Primero sube la imagen a /siigo/extract.",
        )

    stored_client_name, _ = pending_extractions[confirmation.extraction_id]

    if confirmation.client_name != stored_client_name:
        raise HTTPException(
            status_code=400,
            detail=f"client_name '{confirmation.client_name}' no coincide con el "
            f"registrado en la extraccion ('{stored_client_name}')",
        )

    data = confirmation.confirmed_data
    siigo = await _get_siigo_client(confirmation.client_name, db)
    siigo_payload = _build_siigo_payload(data, confirmation.document_id)

    try:
        result = await siigo.create_invoice(siigo_payload)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Error al crear la factura en Siigo: {str(e)}",
        )

    pending_extractions.pop(confirmation.extraction_id, None)

    return SiigoInvoiceResponse(
        id=result.get("id"),
        number=result.get("number"),
        name=result.get("name"),
        date=result.get("date"),
        success=True,
        message="Factura creada exitosamente en Siigo",
    )


@router.get("/pending/{extraction_id}")
async def get_pending(extraction_id: str):
    """Retrieve pending extracted data for review."""
    if extraction_id not in pending_extractions:
        raise HTTPException(status_code=404, detail="extraction_id no encontrado")
    client_name, data = pending_extractions[extraction_id]
    return {"client_name": client_name, **data.model_dump()}


@router.get("/document-types")
async def document_types(client_name: str, db: AsyncSession = Depends(get_db)):
    """List Siigo document types for invoices (FV)."""
    siigo = await _get_siigo_client(client_name, db)
    try:
        return await siigo.get_document_types()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/payment-types")
async def payment_types(client_name: str, db: AsyncSession = Depends(get_db)):
    """List Siigo payment types."""
    siigo = await _get_siigo_client(client_name, db)
    try:
        return await siigo.get_payment_types()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/customers")
async def customers(
    client_name: str,
    identification: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Search Siigo customers."""
    siigo = await _get_siigo_client(client_name, db)
    try:
        return await siigo.get_customers(identification)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/products")
async def products(
    client_name: str,
    code: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Search Siigo products."""
    siigo = await _get_siigo_client(client_name, db)
    try:
        return await siigo.get_products(code)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


def _build_siigo_payload(data: ExtractedInvoiceData, document_id: int | None) -> dict:
    """Convert extracted invoice data to Siigo API payload."""
    items = []
    for item in data.items:
        siigo_item = {
            "code": item.code,
            "description": item.description,
            "quantity": item.quantity,
            "price": item.price,
        }
        if item.tax_id is not None:
            siigo_item["taxes"] = [{"id": item.tax_id}]
        items.append(siigo_item)

    payload: dict = {
        "date": data.date,
        "customer": {
            "identification": data.customer.identification,
            "branch_office": data.customer.branch_office,
        },
        "items": items,
        "payments": [p.model_dump() for p in data.payments],
    }

    if document_id is not None:
        payload["document"] = {"id": document_id}

    if data.seller is not None:
        payload["seller"] = data.seller

    if data.observations:
        payload["observations"] = data.observations

    return payload
