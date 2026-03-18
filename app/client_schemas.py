from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ClientCreate(BaseModel):
    name: str
    siigo_username: str | None = None
    siigo_access_key: str | None = None  # plaintext in request, encrypted before storage
    dian_cedula: str | None = None
    dian_password: str | None = None  # plaintext in request, encrypted before storage


class ClientUpdate(BaseModel):
    siigo_username: str | None = None
    siigo_access_key: str | None = None
    dian_cedula: str | None = None
    dian_password: str | None = None


class ClientOut(BaseModel):
    """Response schema — never exposes passwords or encrypted fields."""

    id: int
    name: str
    siigo_username: str | None = None
    dian_cedula: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
