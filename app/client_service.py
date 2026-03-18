from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import decrypt, encrypt
from app.db_models import Client


async def create_client(
    db: AsyncSession,
    name: str,
    siigo_username: str | None = None,
    siigo_access_key: str | None = None,
    dian_cedula: str | None = None,
    dian_password: str | None = None,
) -> Client:
    client = Client(
        name=name,
        siigo_username=siigo_username,
        siigo_access_key_enc=encrypt(siigo_access_key) if siigo_access_key else None,
        dian_cedula=dian_cedula,
        dian_password_enc=encrypt(dian_password) if dian_password else None,
    )
    db.add(client)
    await db.commit()
    await db.refresh(client)
    return client


async def list_clients(db: AsyncSession) -> list[Client]:
    result = await db.execute(select(Client).order_by(Client.name))
    return list(result.scalars().all())


async def get_client(db: AsyncSession, name: str) -> Client | None:
    result = await db.execute(select(Client).where(Client.name == name))
    return result.scalar_one_or_none()


async def update_client(
    db: AsyncSession,
    name: str,
    siigo_username: str | None = None,
    siigo_access_key: str | None = None,
    dian_cedula: str | None = None,
    dian_password: str | None = None,
) -> Client | None:
    client = await get_client(db, name)
    if not client:
        return None

    if siigo_username is not None:
        client.siigo_username = siigo_username
    if siigo_access_key is not None:
        client.siigo_access_key_enc = encrypt(siigo_access_key)
    if dian_cedula is not None:
        client.dian_cedula = dian_cedula
    if dian_password is not None:
        client.dian_password_enc = encrypt(dian_password)

    client.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(client)
    return client


async def delete_client(db: AsyncSession, name: str) -> bool:
    client = await get_client(db, name)
    if not client:
        return False
    await db.delete(client)
    await db.commit()
    return True


async def get_siigo_credentials(db: AsyncSession, name: str) -> tuple[str, str] | None:
    """Return (username, access_key) decrypted, or None if client not found."""
    client = await get_client(db, name)
    if not client or not client.siigo_username or not client.siigo_access_key_enc:
        return None
    return client.siigo_username, decrypt(client.siigo_access_key_enc)


async def get_dian_credentials(db: AsyncSession, name: str) -> tuple[str, str] | None:
    """Return (cedula, password) decrypted, or None if client not found."""
    client = await get_client(db, name)
    if not client or not client.dian_cedula or not client.dian_password_enc:
        return None
    return client.dian_cedula, decrypt(client.dian_password_enc)
