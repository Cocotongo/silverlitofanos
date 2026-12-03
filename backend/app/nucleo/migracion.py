"""Pone la base de datos al dia al arrancar la app.

- Corre las migraciones de Alembic (backend/migraciones) hasta la ultima.
- Si la base es PostgreSQL y esta vacia, pero existe la base SQLite de antes
  (<SILVER_DATOS>/pedidos.db), copia sus datos primero. Asi el servidor pasa de SQLite
  a PostgreSQL sin pasos a mano; la base vieja se deja renombrada como respaldo.
"""
import logging
import shutil
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Engine

from .db import SQLITE, crear_engine, es_sqlite

BACKEND = Path(__file__).resolve().parents[2]
BASE = "0001"  # la migracion que deja la base como estaba antes de Alembic

log = logging.getLogger("silver.migracion")


def _alembic(conexion) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migraciones"))
    cfg.attributes["connection"] = conexion
    return cfg


def subir(engine: Engine, hasta: str = "head") -> None:
    with engine.begin() as con:
        command.upgrade(_alembic(con), hasta)


def iniciar(engine: Engine) -> None:
    if not es_sqlite(engine) and SQLITE.is_file() and _vacia(engine):
        importar_sqlite(engine, SQLITE)
    subir(engine)


def _vacia(engine: Engine) -> bool:
    with engine.connect() as con:
        return not sa.inspect(con).get_table_names()


def importar_sqlite(destino: Engine, archivo: Path) -> None:
    """Copia todas las tablas de una base SQLite (de la version anterior) a una base vacia."""
    respaldo = archivo.with_name(f"{archivo.stem}.respaldo-{datetime.now():%Y%m%d-%H%M%S}{archivo.suffix}")
    shutil.copy2(archivo, respaldo)
    log.warning("Copiando %s a PostgreSQL (respaldo en %s)", archivo, respaldo)
    origen = crear_engine(f"sqlite:///{archivo}")
    subir(origen, BASE)  # la deja con las mismas tablas que crea la base en PostgreSQL
    subir(destino, BASE)
    leer, escribir = sa.MetaData(), sa.MetaData()
    leer.reflect(origen)
    escribir.reflect(destino)
    with origen.connect() as o, destino.begin() as d:
        for nombre, tabla in escribir.tables.items():
            if nombre == "alembic_version" or nombre not in leer.tables:
                continue
            filas = [dict(f) for f in o.execute(sa.select(leer.tables[nombre])).mappings()]
            if filas:
                d.execute(tabla.insert(), filas)
            if "id" in tabla.c:
                d.execute(sa.text(f"SELECT setval(pg_get_serial_sequence('{nombre}', 'id'), "
                                  f"COALESCE((SELECT MAX(id) FROM {nombre}), 0) + 1, false)"))
    origen.dispose()
    archivo.rename(archivo.with_name(f"{archivo.name}.migrado-a-postgres"))
