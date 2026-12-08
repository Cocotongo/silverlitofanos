"""Taller: impresoras, estaciones y las tareas de cada partida en produccion."""
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import String
from sqlmodel import Field, SQLModel

# estaciones del taller, en el orden en que suelen ir (cada linea elige las suyas en Linea.estaciones)
ESTACIONES: dict[str, str] = {
    "impresion": "Impresión 3D",
    "postproceso": "Postproceso / ensamble",
    "electrico": "Ensamble eléctrico",
    "calidad": "Control de calidad",
    "empaque": "Empaque",
}


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class EstadoTarea(str, Enum):
    pendiente = "pendiente"  # espera a que termine la estacion anterior o a que alguien la tome
    en_curso = "en_curso"
    pausada = "pausada"
    hecha = "hecha"


class ImpresoraDatos(SQLModel):
    nombre: str = Field(min_length=1, max_length=80)
    cama_x: float = Field(default=220, gt=0)  # mm
    cama_y: float = Field(default=220, gt=0)
    cama_z: float = Field(default=240, gt=0)
    multicolor: bool = False  # cambia filamento sola (AMS)
    gramos_hora: float = Field(default=12, gt=0)  # para estimar horas a partir de los gramos
    activa: bool = True


class Impresora(ImpresoraDatos, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class ImpresoraCambios(SQLModel):
    nombre: Optional[str] = Field(default=None, min_length=1, max_length=80)
    cama_x: Optional[float] = Field(default=None, gt=0)
    cama_y: Optional[float] = Field(default=None, gt=0)
    cama_z: Optional[float] = Field(default=None, gt=0)
    multicolor: Optional[bool] = None
    gramos_hora: Optional[float] = Field(default=None, gt=0)
    activa: Optional[bool] = None


class Tarea(SQLModel, table=True):
    """Lo que una estacion le hace a una partida. Se crean todas al mandar la partida a produccion."""
    id: Optional[int] = Field(default=None, primary_key=True)
    partida_id: int = Field(foreign_key="partida.id", index=True)
    estacion: str = Field(sa_type=String(20), index=True)
    secuencia: int  # 1, 2, 3... en la ruta de la partida
    estado: EstadoTarea = Field(default=EstadoTarea.pendiente, sa_type=String(20), index=True)
    impresora_id: Optional[int] = Field(default=None, foreign_key="impresora.id")  # solo en impresion
    minutos_estimados: Optional[int] = None
    minutos_reales: int = 0  # suma de los tramos en curso (se descuentan las pausas)
    gramos_reales: Optional[float] = None
    intentos: int = 1  # sube cuando una impresion falla y se repite
    problema: str = ""  # ultimo problema reportado
    notas: str = ""
    creado: datetime = Field(default_factory=ahora)
    inicio: Optional[datetime] = None  # inicio del tramo en curso
    fin: Optional[datetime] = None
