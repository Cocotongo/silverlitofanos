"""Modelos comunes a todas las lineas de producto: la partida (un producto de una orden) y sus fases.

La orden de venta (cliente, folio, pagos, fecha compromiso) vive en app/ventas.
"""
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class Fase(str, Enum):
    """Fases generales por las que pasa cualquier partida, sin importar la linea.

    Cada linea define sus propios pasos (estados) y dice a que fase pertenece cada uno,
    asi se puede ver un tablero unico de todo lo pendiente.
    """
    nuevo = "nuevo"
    diseno = "diseno"
    aprobado = "aprobado"
    produccion = "produccion"
    listo = "listo"
    entregado = "entregado"
    cancelado = "cancelado"


# fases que ya son trabajo de taller: para entrar a ellas la orden debe estar aceptada y con anticipo
FASES_TALLER = {Fase.produccion, Fase.listo, Fase.entregado}


class Partida(SQLModel, table=True):
    """Un producto de una orden: su linea, su configuracion, sus archivos y su paso de produccion."""
    id: Optional[int] = Field(default=None, primary_key=True)
    orden_id: int = Field(foreign_key="orden.id", index=True)
    linea: str = "litofano"
    producto: str = ""
    cantidad: int = Field(default=1, ge=1)
    precio: float = 0  # precio unitario
    estado: str = "nuevo"  # uno de los pasos del flujo de su linea
    notas: str = ""
    creado: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    carpeta: str = Field(default_factory=lambda: uuid.uuid4().hex)
    archivo: str = ""  # nombre del archivo que mando el cliente (foto, logo, dxf...)
    # todos los archivos del cliente, en orden, cuando la linea pide varios (p. ej. las 4 fotos del cubo)
    archivos: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False, server_default="[]"))
    # datos propios de la linea (p. ej. forma, material y encuadre del litofano)
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    generado: bool = False  # ya se generaron los archivos de produccion
    # numero de la version de diseño que aprobo el cliente (app/diseno); 0 = aprobada antes de que
    # existieran las versiones; None = sin aprobar
    version_aprobada: Optional[int] = None
    resumen: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))

    @property
    def importe(self) -> float:
        return round(self.precio * self.cantidad, 2)


class PartidaCambios(SQLModel):
    cantidad: Optional[int] = Field(default=None, ge=1)
    precio: Optional[float] = Field(default=None, ge=0)
    estado: Optional[str] = None
    notas: Optional[str] = None
    config: Optional[dict[str, Any]] = None  # cambios parciales; se validan con la linea
