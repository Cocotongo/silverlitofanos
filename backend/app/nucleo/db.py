"""Base de datos y carpetas de archivos.

SILVER_DB_URL elige la base:
  - sin definir: SQLite en <SILVER_DATOS>/pedidos.db (desarrollo y pruebas)
  - postgresql+psycopg://usuario:clave@host/base (servidor; lo pone docker-compose.yml)
"""
import os
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlmodel import Session, create_engine

DATOS = Path(os.environ.get("SILVER_DATOS", Path(__file__).resolve().parents[2] / "datos"))
ARCHIVOS = DATOS / "pedidos"
ARCHIVOS.mkdir(parents=True, exist_ok=True)
SQLITE = DATOS / "pedidos.db"

DB_URL = os.environ.get("SILVER_DB_URL") or f"sqlite:///{SQLITE}"


def crear_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


engine = crear_engine(DB_URL)


def es_sqlite(e: Engine) -> bool:
    return e.dialect.name == "sqlite"


def sesion():
    with Session(engine) as s:
        yield s
