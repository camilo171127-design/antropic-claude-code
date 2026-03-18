import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.invoice_extractor import extract_invoice_data
from app.models import (
    ExtractedInvoiceData,
    InvoiceConfirmation,
    SiigoInvoiceResponse,
)
from app.siigo_client import SiigoClient

app = FastAPI(
    title="Siigo Invoice Agent",
    description="Agente que extrae datos de imagenes de facturas y las crea en Siigo",
    version="1.0.0",
)

# In-memory store for pending extractions (awaiting confirmation)
pending_extractions: dict[str, ExtractedInvoiceData] = {}
siigo = SiigoClient()

ALLOWED_MEDIA_TYPES = {
    "image/jpeg": "image/jpeg",
    "image/png": "image/png",
    "image/webp": "image/webp",
    "image/gif": "image/gif",
}


@app.post("/extract", response_model=dict)
async def extract_invoice(file: UploadFile = File(...)):
    """Upload an invoice image to extract its data using Claude Vision.

    Returns the extracted data and an extraction_id to use for confirmation.
    """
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
    pending_extractions[extraction_id] = extracted

    return {
        "extraction_id": extraction_id,
        "extracted_data": extracted.model_dump(),
        "message": "Datos extraidos correctamente. Revisa los datos y confirma "
        "enviando un POST a /confirm con el extraction_id.",
    }


@app.post("/confirm", response_model=SiigoInvoiceResponse)
async def confirm_and_create(confirmation: InvoiceConfirmation):
    """Confirm extracted data and create the invoice in Siigo.

    You can modify the extracted data before confirming by sending
    the corrected data in confirmed_data.
    """
    if confirmation.extraction_id not in pending_extractions:
        raise HTTPException(
            status_code=404,
            detail="extraction_id no encontrado. Primero sube la imagen a /extract.",
        )

    data = confirmation.confirmed_data

    # Build Siigo invoice payload
    siigo_payload = _build_siigo_payload(data, confirmation.document_id)

    try:
        result = await siigo.create_invoice(siigo_payload)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Error al crear la factura en Siigo: {str(e)}",
        )

    # Clean up pending extraction
    pending_extractions.pop(confirmation.extraction_id, None)

    return SiigoInvoiceResponse(
        id=result.get("id"),
        number=result.get("number"),
        name=result.get("name"),
        date=result.get("date"),
        success=True,
        message="Factura creada exitosamente en Siigo",
    )


@app.get("/pending/{extraction_id}")
async def get_pending(extraction_id: str):
    """Retrieve pending extracted data for review."""
    if extraction_id not in pending_extractions:
        raise HTTPException(status_code=404, detail="extraction_id no encontrado")
    return pending_extractions[extraction_id].model_dump()


@app.get("/siigo/document-types")
async def document_types():
    """List Siigo document types for invoices (FV)."""
    try:
        return await siigo.get_document_types()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/siigo/payment-types")
async def payment_types():
    """List Siigo payment types."""
    try:
        return await siigo.get_payment_types()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/siigo/customers")
async def customers(identification: str | None = None):
    """Search Siigo customers."""
    try:
        return await siigo.get_customers(identification)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/siigo/products")
async def products(code: str | None = None):
    """Search Siigo products."""
    try:
        return await siigo.get_products(code)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}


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
