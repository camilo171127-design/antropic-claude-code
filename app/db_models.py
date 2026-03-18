from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)

    # Siigo credentials (optional per client)
    siigo_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    siigo_access_key_enc: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # DIAN credentials (optional per client)
    dian_cedula: Mapped[str | None] = mapped_column(String(50), nullable=True)
    dian_password_enc: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
