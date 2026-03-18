import base64
import json

import anthropic

from app.config import settings
from app.models import ExtractedInvoiceData

EXTRACTION_PROMPT = """Analiza esta imagen de una factura de venta y extrae toda la informacion relevante.
Devuelve un JSON con la siguiente estructura exacta:

{
  "date": "YYYY-MM-DD",
  "customer": {
    "identification": "NIT o cedula del cliente",
    "name": "Nombre o razon social del cliente",
    "branch_office": 0
  },
  "seller": null,
  "observations": "Observaciones de la factura si las hay",
  "items": [
    {
      "code": "Codigo del producto/servicio",
      "description": "Descripcion del producto/servicio",
      "quantity": 1,
      "price": 0.0,
      "tax_id": null
    }
  ],
  "payments": [
    {
      "id": 1,
      "value": 0.0,
      "due_date": "YYYY-MM-DD"
    }
  ],
  "currency_code": "COP",
  "raw_text": "Texto completo extraido de la factura"
}

Instrucciones:
- Extrae TODOS los items/productos que aparezcan en la factura.
- El precio debe ser el precio unitario sin impuestos.
- Si hay un NIT, incluyelo como identification. Si no hay NIT, usa la cedula.
- Si no puedes determinar un campo, dejalo como null o con un valor por defecto.
- La fecha debe estar en formato YYYY-MM-DD.
- El valor del pago debe ser el total de la factura.
- En raw_text incluye todo el texto visible en la imagen.
- Responde SOLO con el JSON, sin texto adicional ni markdown."""


async def extract_invoice_data(image_bytes: bytes, media_type: str) -> ExtractedInvoiceData:
    """Use Claude Vision to extract invoice data from an image."""
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    message = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": image_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": EXTRACTION_PROMPT,
                    },
                ],
            }
        ],
    )

    response_text = message.content[0].text

    # Parse JSON, handling possible markdown code blocks
    clean_text = response_text.strip()
    if clean_text.startswith("```"):
        clean_text = clean_text.split("\n", 1)[1]
        clean_text = clean_text.rsplit("```", 1)[0]

    data = json.loads(clean_text)
    return ExtractedInvoiceData(**data)
