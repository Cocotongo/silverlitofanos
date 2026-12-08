"""Taller: impresoras y tareas por estacion.

Deja dadas de alta la Ender-3 V3 KE y la Bambu Lab P2S Combo (medidas y gramos por hora editables).
Las tareas de las partidas que ya estaban en produccion se crean solas al abrir el tablero.

Revision: 0004
Anterior: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    impresora = op.create_table(
        "impresora",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(80), nullable=False),
        sa.Column("cama_x", sa.Float(), nullable=False),
        sa.Column("cama_y", sa.Float(), nullable=False),
        sa.Column("cama_z", sa.Float(), nullable=False),
        sa.Column("multicolor", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("gramos_hora", sa.Float(), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "tarea",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("partida_id", sa.Integer(), sa.ForeignKey("partida.id"), nullable=False, index=True),
        sa.Column("estacion", sa.String(20), nullable=False, index=True),
        sa.Column("secuencia", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente", index=True),
        sa.Column("impresora_id", sa.Integer(), sa.ForeignKey("impresora.id"), nullable=True),
        sa.Column("minutos_estimados", sa.Integer(), nullable=True),
        sa.Column("minutos_reales", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gramos_reales", sa.Float(), nullable=True),
        sa.Column("intentos", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("problema", sa.String(), nullable=False, server_default=""),
        sa.Column("notas", sa.String(), nullable=False, server_default=""),
        sa.Column("creado", sa.DateTime(), nullable=False),
        sa.Column("inicio", sa.DateTime(), nullable=True),
        sa.Column("fin", sa.DateTime(), nullable=True),
    )
    op.bulk_insert(impresora, [
        {"nombre": "Ender-3 V3 KE", "cama_x": 220, "cama_y": 220, "cama_z": 240, "multicolor": False,
         "gramos_hora": 12, "activa": True},
        {"nombre": "Bambu Lab P2S Combo", "cama_x": 256, "cama_y": 256, "cama_z": 256, "multicolor": True,
         "gramos_hora": 20, "activa": True},
    ])


def downgrade() -> None:
    op.drop_table("tarea")
    op.drop_table("impresora")
