"""Versiones de diseño: lo que se le manda al cliente, congelado, y su respuesta."""
import secrets
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, Column, String, UniqueConstraint
from sqlmodel import Field, SQLModel


class EstadoVersion(str, Enum):
    enviada = "enviada"  # esperando respuesta del cliente
    aprobada = "aprobada"
    cambios = "cambios"  # el cliente pidio cambios
    reemplazada = "reemplazada"  # hubo una version mas nueva antes de que respondiera, o se cambio el diseño


class VersionDiseno(SQLModel, table=True):
    __tablename__ = "version_diseno"
    __table_args__ = (UniqueConstraint("partida_id", "numero", name="uq_version_partida_numero"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    partida_id: int = Field(foreign_key="partida.id", index=True)
    numero: int  # v1, v2... por partida
    estado: EstadoVersion = Field(default=EstadoVersion.enviada, sa_type=String(20))
    # liga publica de aprobacion; no se puede adivinar
    token: str = Field(default_factory=lambda: secrets.token_urlsafe(18), sa_type=String(40), unique=True,
                       index=True)
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    resumen: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    archivo: str = ""  # archivo de produccion congelado (zip/stl) dentro de versiones/v<n>/
    comentario: str = ""  # lo que pidio el cliente al pedir cambios
    respondida_por: str = ""  # "cliente" (desde la liga) o "taller" (aprobado por WhatsApp/en persona)
    creado: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    respondida_en: Optional[datetime] = None
