"""Tablas de ventas: clientes, ordenes (cotizacion -> orden de venta) y pagos."""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import field_validator
from sqlalchemy import String
from sqlmodel import Field, SQLModel


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class EstadoOrden(str, Enum):
    cotizacion = "cotizacion"  # se esta armando o ya se mando al cliente
    aceptada = "aceptada"  # el cliente dijo que si: es orden de venta
    entregada = "entregada"
    cancelada = "cancelada"


class ClienteDatos(SQLModel):
    nombre: str = Field(min_length=1, max_length=120)
    telefono: str = Field(default="", max_length=40)
    canal: str = Field(default="WhatsApp", max_length=40)
    negocio: str = Field(default="", max_length=120)
    notas: str = ""

    @field_validator("nombre")
    @classmethod
    def _sin_espacios(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("El nombre no puede ir vacío")
        return v


class Cliente(ClienteDatos, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    creado: datetime = Field(default_factory=_ahora)


class ClienteCambios(SQLModel):
    nombre: Optional[str] = Field(default=None, min_length=1, max_length=120)
    telefono: Optional[str] = Field(default=None, max_length=40)
    canal: Optional[str] = Field(default=None, max_length=40)
    negocio: Optional[str] = Field(default=None, max_length=120)
    notas: Optional[str] = None


class Orden(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    cliente_id: int = Field(foreign_key="cliente.id", index=True)
    # texto y no ENUM de PostgreSQL: agregar un estado despues no necesita ALTER TYPE
    estado: EstadoOrden = Field(default=EstadoOrden.cotizacion, index=True, sa_type=String(20))
    vigencia: Optional[date] = None  # hasta cuando vale la cotizacion
    fecha_compromiso: Optional[date] = None  # entrega prometida al cliente
    notas: str = ""
    creado: datetime = Field(default_factory=_ahora)
    aceptada_en: Optional[datetime] = None
    entregada_en: Optional[datetime] = None


class Pago(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    orden_id: int = Field(foreign_key="orden.id", index=True)
    monto: float
    metodo: str = "Efectivo"
    fecha: date = Field(default_factory=date.today)
    referencia: str = ""
    creado: datetime = Field(default_factory=_ahora)
