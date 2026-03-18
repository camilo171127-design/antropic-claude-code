from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import client_service
from app.client_schemas import ClientCreate, ClientOut, ClientUpdate
from app.database import get_db

router = APIRouter(tags=["clients"])


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(body: ClientCreate, db: AsyncSession = Depends(get_db)):
    """Register a new client with their Siigo and/or DIAN credentials."""
    existing = await client_service.get_client(db, body.name)
    if existing:
        raise HTTPException(status_code=409, detail=f"El cliente '{body.name}' ya existe")
    return await client_service.create_client(
        db,
        name=body.name,
        siigo_username=body.siigo_username,
        siigo_access_key=body.siigo_access_key,
        dian_cedula=body.dian_cedula,
        dian_password=body.dian_password,
    )


@router.get("", response_model=list[ClientOut])
async def list_clients(db: AsyncSession = Depends(get_db)):
    """List all registered clients (credentials are never returned)."""
    return await client_service.list_clients(db)


@router.get("/{name}", response_model=ClientOut)
async def get_client(name: str, db: AsyncSession = Depends(get_db)):
    """Get a single client by name."""
    client = await client_service.get_client(db, name)
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return client


@router.put("/{name}", response_model=ClientOut)
async def update_client(
    name: str, body: ClientUpdate, db: AsyncSession = Depends(get_db)
):
    """Update a client's credentials. Only non-null fields are changed."""
    updated = await client_service.update_client(
        db,
        name,
        siigo_username=body.siigo_username,
        siigo_access_key=body.siigo_access_key,
        dian_cedula=body.dian_cedula,
        dian_password=body.dian_password,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return updated


@router.delete("/{name}", status_code=204)
async def delete_client(name: str, db: AsyncSession = Depends(get_db)):
    """Remove a client and all their stored credentials."""
    deleted = await client_service.delete_client(db, name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
