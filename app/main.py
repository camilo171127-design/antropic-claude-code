from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import client_service
from app.config import settings
from app.database import AsyncSessionLocal, init_db
from app.routers import clients as clients_router
from app.routers import dian as dian_router
from app.routers import siigo as siigo_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create DB tables and optionally seed a default client."""
    await init_db()

    # Seed a "default" client from env vars if they exist (backward compat)
    if settings.siigo_username and settings.siigo_access_key:
        async with AsyncSessionLocal() as db:
            existing = await client_service.get_client(db, "default")
            if not existing:
                await client_service.create_client(
                    db,
                    name="default",
                    siigo_username=settings.siigo_username,
                    siigo_access_key=settings.siigo_access_key,
                )

    yield


app = FastAPI(
    title="Agente Multi-Funcional — Siigo + DIAN",
    description=(
        "Agente extensible multi-cliente que:\n"
        "- Extrae datos de facturas con Claude Vision y las crea en Siigo\n"
        "- Descarga documentos de la DIAN (RUT, IVA, Renta) con Claude Computer Use\n"
        "- Almacena credenciales cifradas por cliente"
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(clients_router.router, prefix="/clients")
app.include_router(siigo_router.router, prefix="/siigo")
app.include_router(dian_router.router, prefix="/dian")


@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.0.0"}
