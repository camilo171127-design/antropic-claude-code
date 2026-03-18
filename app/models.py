from pydantic import BaseModel


class CustomerInfo(BaseModel):
    identification: str
    name: str
    branch_office: int = 0


class InvoiceItem(BaseModel):
    code: str
    description: str
    quantity: int
    price: float
    tax_id: int | None = None


class PaymentInfo(BaseModel):
    id: int
    value: float
    due_date: str


class ExtractedInvoiceData(BaseModel):
    """Data extracted from the invoice image by Claude Vision."""
    date: str
    customer: CustomerInfo
    seller: int | None = None
    observations: str | None = None
    items: list[InvoiceItem]
    payments: list[PaymentInfo]
    currency_code: str = "COP"
    raw_text: str | None = None


class InvoiceConfirmation(BaseModel):
    """User-confirmed invoice data ready to send to Siigo."""
    extraction_id: str
    client_name: str
    confirmed_data: ExtractedInvoiceData
    document_id: int | None = None


class SiigoInvoiceResponse(BaseModel):
    id: str | None = None
    number: int | None = None
    name: str | None = None
    date: str | None = None
    success: bool
    message: str
