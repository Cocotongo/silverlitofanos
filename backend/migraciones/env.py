"""Entorno de Alembic: usa la misma base y los mismos modelos que la app."""
from alembic import context
from sqlmodel import SQLModel

import app.lineas  # noqa: F401  (registra las tablas de todas las lineas)
import app.nucleo.modelos  # noqa: F401
import app.ventas.modelos  # noqa: F401
import app.diseno.modelos  # noqa: F401
import app.produccion.modelos  # noqa: F401
import app.acceso.modelos  # noqa: F401
from app.nucleo.db import engine

target_metadata = SQLModel.metadata


def _correr(conexion):
    context.configure(connection=conexion, target_metadata=target_metadata,
                      render_as_batch=conexion.dialect.name == "sqlite", compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


conexion = context.config.attributes.get("connection")
if conexion is None:
    with engine.begin() as c:
        _correr(c)
else:
    _correr(conexion)
