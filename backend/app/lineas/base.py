"""Contrato que cumple cada linea de producto (litofanos, letreros LED, juguetes...).

Para agregar una linea nueva:
  1. Crea la carpeta app/lineas/<linea>/ con una clase que herede de Linea.
  2. Define su Config (los datos que pide), sus productos, su flujo y como genera los archivos.
  3. Registrala en app/lineas/__init__.py.
El nucleo (ordenes, partidas, cobros, fechas, archivos) no se toca.
Si la linea tiene tablas propias o les cambia columnas: backend/migraciones (Alembic).
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Optional

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel

from ..nucleo.modelos import Fase, Partida


# para piezas_vista: lo que esta acostado con la cara hacia +Z queda de pie, con la cara hacia -Y
DE_PIE = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=float)


@dataclass(frozen=True)
class PiezaVista:
    """Una pieza del ZIP en la vista 3D que ve el cliente."""
    nombre: str                                      # ruta dentro del ZIP
    matriz: Optional[np.ndarray] = None              # 4x4 para armarla; None = tal cual
    color: Optional[tuple[int, int, int]] = None     # None = se adivina por el nombre (blanco, negro...)
    # cambio de filamento: lo que queda arriba de esa Z (en coordenadas de la pieza, antes de la matriz)
    arriba: Optional[tuple[float, tuple[int, int, int]]] = None


@dataclass(frozen=True)
class Colgador:
    """Ojo de cerradura donde el producto cuelga de un tornillo (para revisar que aguante el peso)."""
    nombre: str
    cantidad: int        # cuantos tornillos cargan el peso
    grosor: float        # mm de material bajo la cabeza del tornillo
    ranura: float        # mm de ancho de la ranura por donde pasa el cuerpo del tornillo
    cabeza: float        # mm de diametro de la cabeza que se apoya


@dataclass(frozen=True)
class Uso:
    """Como se usa el producto ya armado, para la revision de resistencia (diseno/revision.py)."""
    apoyo: Optional[str] = None                  # "mesa": se para solo | "pared": cuelga | None: no se revisa
    peso_g: Optional[float] = None               # peso armado (piezas + tira, etc.)
    colgadores: tuple[Colgador, ...] = ()
    supuestos: tuple[str, ...] = ()              # datos que se supusieron, para decirlos


@dataclass(frozen=True)
class Paso:
    id: str
    nombre: str
    fase: Fase


@dataclass(frozen=True)
class Archivo:
    """El archivo que manda el cliente al hacer el pedido."""
    etiqueta: str
    acepta: str  # como el atributo accept de <input type=file>, p. ej. "image/*" o ".dxf,.svg"
    requerido: bool = True
    cantidad: int = 1  # cuantos archivos pide (p. ej. 4 fotos para el cubo)


class Linea:
    id: ClassVar[str]
    nombre: ClassVar[str]
    Config: ClassVar[type[BaseModel]]
    productos: ClassVar[list[dict[str, Any]]]  # {id, nombre, precio, config: {...}}
    flujo: ClassVar[list[Paso]]
    archivo: ClassVar[Optional[Archivo]] = None
    descarga: ClassVar[str] = "produccion.zip"  # archivo que produce generar(), dentro de la carpeta
    router: ClassVar[Optional[APIRouter]] = None  # rutas extra propias de la linea
    # estaciones del taller por las que pasa (ids de app/produccion/modelos.ESTACIONES), en orden
    estaciones: ClassVar[tuple[str, ...]] = ("impresion", "calidad", "empaque")
    multicolor: ClassVar[bool] = False  # sus impresiones cambian de color: se mandan a una impresora con AMS

    def producto(self, producto_id: str) -> Optional[dict[str, Any]]:
        return next((p for p in self.productos if p["id"] == producto_id), None)

    def config_inicial(self, producto: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
        return self.Config(**{**producto.get("config", {}), **extra}).model_dump(mode="json")

    def actualizar_config(self, actual: dict[str, Any], cambios: dict[str, Any]) -> dict[str, Any]:
        return self.Config(**{**actual, **cambios}).model_dump(mode="json")

    def acepta_archivo(self, nombre: str, tipo: str) -> bool:
        return True

    def generar(self, pedido: Partida, carpeta: Path) -> dict[str, Any]:
        """Crea los archivos de produccion en la carpeta de la partida y devuelve un resumen."""
        raise NotImplementedError

    def uso(self, partida: Partida, resumen: dict[str, Any]) -> Uso:
        """Como se usa ya armado (se para en la mesa, cuelga de la pared...). Por defecto no se revisa."""
        return Uso()

    def piezas_vista(self, partida: Partida, carpeta: Path, nombres: list[str]) -> list["PiezaVista"]:
        """Que STL del ZIP ve el cliente en la vista 3D y como se acomodan.

        Deben quedar armadas, con Z hacia arriba y el frente mirando hacia -Y. Por defecto: la carpeta
        montaje/ si existe, si no las piezas sueltas de la raiz, tal cual.
        """
        armadas = [n for n in nombres if n.startswith("montaje/") and n.lower().endswith(".stl")]
        return [PiezaVista(n) for n in armadas or [n for n in nombres if n.lower().endswith(".stl") and "/" not in n]]

    def nombre_descarga(self, partida: Partida, folio: str, cliente: str) -> str:
        return f"{folio}-{partida.id}_{cliente.replace(' ', '_')}{Path(self.descarga).suffix}"

    def paso(self, estado: str) -> Optional[Paso]:
        return next((p for p in self.flujo if p.id == estado), None)

    def describir(self) -> dict[str, Any]:
        return {"id": self.id, "nombre": self.nombre, "productos": self.productos,
                "estaciones": list(self.estaciones),
                "flujo": [{"id": p.id, "nombre": p.nombre, "fase": p.fase.value} for p in self.flujo],
                "archivo": self.archivo and {"etiqueta": self.archivo.etiqueta, "acepta": self.archivo.acepta,
                                             "requerido": self.archivo.requerido,
                                             "cantidad": self.archivo.cantidad}}
