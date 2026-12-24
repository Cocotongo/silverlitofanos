"""API de SilVer: ERP de taller para varias lineas de producto (litofanos, letreros LED, lunas...).

Ejecutar:  uvicorn app.main:app --reload   (desde la carpeta backend)

- app/ventas/: clientes, ordenes (cotizacion -> orden de venta -> entrega) y pagos.
- app/diseno/: versiones de diseño que se mandan al cliente y su aprobacion (liga publica).
- app/produccion/: taller (impresoras, estaciones, tareas, tablero y cola de impresion).
- app/acceso/: cuentas (usuario + contraseña) y sesiones; `python -m app.acceso` las administra.
- app/nucleo/: partidas (cada producto de una orden), sus archivos y la base de datos.
- app/lineas/: un modulo por linea de producto (que datos pide, que genera, sus pasos).
- app/redes/: publicar y programar en Facebook e Instagram, textos con IA y asistente para clientes.
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .acceso import api as acceso
from .diseno import api as diseno
from .lineas import LINEAS
from .produccion import api as taller
from .redes import api as redes
from .nucleo import partidas
from .nucleo.db import engine
from .nucleo.migracion import iniciar
from .ventas import api as ventas
from .version import router as version_router

iniciar(engine)  # migraciones de Alembic (y paso de SQLite a PostgreSQL la primera vez)

app = FastAPI(title="SilVer")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:4200"], allow_methods=["*"],
                   allow_headers=["*"])
app.middleware("http")(acceso.candado)  # sin sesión, la API responde 401 (si ya hay cuentas)
app.include_router(acceso.router)
app.include_router(ventas.router)
app.include_router(partidas.router)
app.include_router(diseno.router)
app.include_router(taller.router)
app.include_router(redes.router)
app.include_router(version_router)
for l in LINEAS.values():
    if l.router:
        app.include_router(l.router)

if os.environ.get("SILVER_REDES_TRABAJADOR", "1") != "0":
    redes.iniciar_trabajador()  # publica a su hora lo programado en Instagram e historias
