from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import client_service
from app.database import get_db
from app.dian_agent import DianTaskResult, run_dian_task

router = APIRouter(tags=["dian"])


class DianTaskRequest(BaseModel):
    client_name: str
    task_type: Literal["rut", "iva", "renta", "otro"]
    periodo: str | None = None  # e.g. "2024" or "2024-01"
    descripcion: str | None = None  # free text for task_type "otro"


class DianTaskResponse(BaseModel):
    success: bool
    message: str
    file_name: str | None = None
    file_base64: str | None = None
    steps_taken: int = 0


@router.post("/task", response_model=DianTaskResponse)
async def dian_task(body: DianTaskRequest, db: AsyncSession = Depends(get_db)):
    """Execute a DIAN document download task using Claude Computer Use.

    The agent will:
    1. Open a browser and navigate to the DIAN portal (MUISCA).
    2. Log in with the client's stored cedula and password.
    3. Navigate to the requested document section.
    4. Download the document (RUT, IVA declaration, Renta declaration, etc.).
    5. Return the file as base64-encoded content.
    """
    creds = await client_service.get_dian_credentials(db, body.client_name)
    if not creds:
        raise HTTPException(
            status_code=404,
            detail=f"Cliente '{body.client_name}' no encontrado o sin credenciales DIAN configuradas",
        )

    cedula, password = creds

    try:
        result: DianTaskResult = await run_dian_task(
            cedula=cedula,
            password=password,
            task_type=body.task_type,
            periodo=body.periodo,
            descripcion=body.descripcion,
        )
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Error ejecutando tarea DIAN: {str(e)}",
        )

    return DianTaskResponse(
        success=result.success,
        message=result.message,
        file_name=result.file_name,
        file_base64=result.file_base64,
        steps_taken=result.steps_taken,
    )
