"""Base: tablas pedido y perfil_led tal como estaban antes de Alembic.

Es idempotente para poder correrla sobre una base creada por las versiones anteriores
(create_all + ajustes a mano): crea lo que falte, agrega las columnas que falten
y convierte los pedidos de la version 1 (solo litofanos) al formato multiproducto.

Revision: 0001
Anterior:
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# columnas del litofano en la version 1 -> valor por defecto si la base era aun mas vieja
CONFIG_LITOFANO_V1 = {"forma": "panel", "material": "petg", "ancho": 150, "diametro": 80, "alto": 100,
                      "encuadre_x": 0.5, "encuadre_y": 0.5, "zoom": 1.0, "mejorar": True}

PERFIL_LED = {
    "ancho_tira": 10.0, "holgura_tira": 1.0, "alto_tunel": 13.0, "profundidad": 50.0, "base": 1.0,
    "fondo_canal": 30.0, "pared": 9.2, "escalon": 1.2, "tapa_pared": 0.9, "tapa_frente": 0.4,
    "tapa_holgura": 0.3, "holgura_union": 0.2, "pieza_max": 210.0, "colgador_diam": 9.0,
    "colgador_largo": 15.0, "cable_ancho": 10.0, "cable_largo": 8.0, "cola_largo": 5.0, "cola_cuello": 4.0,
    "cola_cabeza": 6.0, "cola_holgura": 0.2, "cola_alto": 25.0, "perf_agujero": 2.5, "perf_paso": 5.0,
    "perf_angulo": 45.0, "perf_pared": 1.6, "perf_frente": 1.6, "perf_tapa": 2.0, "perf_costados": 1.0,
    "retro_separacion": 20.0, "retro_poste": 10.0, "retro_perno": 4.0, "retro_cubierta": 1.2,
    "bola_diam": 10.0, "bola_holgura": 0.2, "bola_boca": 8.8, "bola_pared": 2.0, "bola_cuello": 6.0,
    "bola_base": 30.0,
}


def _texto(nombre, **kw):
    return sa.Column(nombre, sa.String(), nullable=False, server_default="", **kw)


def _columnas_pedido():
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        _texto("linea"), _texto("cliente"), _texto("telefono"), _texto("canal"), _texto("producto"),
        sa.Column("precio", sa.Float(), nullable=False, server_default="0"),
        sa.Column("anticipo", sa.Float(), nullable=False, server_default="0"),
        _texto("estado"), _texto("notas"),
        sa.Column("fecha_entrega", sa.Date(), nullable=True),
        sa.Column("creado", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        _texto("carpeta"), _texto("archivo"),
        sa.Column("archivos", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("generado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("resumen", sa.JSON(), nullable=False, server_default="{}"),
    ]


def _columnas_perfil():
    return [sa.Column("id", sa.Integer(), primary_key=True), _texto("nombre"), _texto("proveedor"),
            *[sa.Column(k, sa.Float(), nullable=False, server_default=str(v)) for k, v in PERFIL_LED.items()]]


def _asegurar(tabla, columnas):
    """Crea la tabla si no existe; si existe, le agrega las columnas que le falten."""
    insp = sa.inspect(op.get_bind())
    if tabla not in insp.get_table_names():
        op.create_table(tabla, *columnas)
        return
    existentes = {c["name"] for c in insp.get_columns(tabla)}
    for c in columnas:
        if c.name not in existentes:
            op.add_column(tabla, c)


def upgrade() -> None:
    con = op.get_bind()
    insp = sa.inspect(con)
    v1 = "pedido" in insp.get_table_names() and "config" not in {c["name"] for c in insp.get_columns("pedido")}
    if v1:
        op.rename_table("pedido", "pedido_v1")
    _asegurar("pedido", _columnas_pedido())
    _asegurar("perfil_led", _columnas_perfil())
    if v1:
        _migrar_v1(con)


def _migrar_v1(con):
    columnas = {c["name"] for c in sa.inspect(con).get_columns("pedido_v1")}
    pedido = sa.table("pedido", *[sa.column(c.name) for c in _columnas_pedido()])
    for fila in con.execute(sa.text("SELECT * FROM pedido_v1")).mappings():
        config = {k: fila[k] if k in columnas and fila[k] is not None else v for k, v in CONFIG_LITOFANO_V1.items()}
        config["mejorar"] = bool(config["mejorar"])
        resumen = {"gramos": fila["gramos"], "medidas": fila["medidas"]} if fila["stl_listo"] else {}
        con.execute(pedido.insert().values(
            **{k: fila[k] for k in ("id", "cliente", "telefono", "canal", "producto", "precio", "anticipo",
                                    "estado", "notas", "fecha_entrega", "creado", "carpeta")},
            linea="litofano", archivo=fila["foto_nombre"], archivos=json.dumps([fila["foto_nombre"]]),
            config=json.dumps(config), generado=bool(fila["stl_listo"]), resumen=json.dumps(resumen)))
    op.drop_table("pedido_v1")


def downgrade() -> None:
    op.drop_table("perfil_led")
    op.drop_table("pedido")
