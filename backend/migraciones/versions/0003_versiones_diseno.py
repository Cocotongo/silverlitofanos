"""Versiones de diseño y aprobacion del cliente.

Las partidas que ya estaban aprobadas o en produccion quedan con version_aprobada = 0
("aprobada antes de las versiones") para que el candado de diseño no las detenga.

Revision: 0003
Anterior: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

YA_APROBADAS = ("aprobado", "imprimiendo", "armando", "listo", "entregado")


def upgrade() -> None:
    op.create_table(
        "version_diseno",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("partida_id", sa.Integer(), sa.ForeignKey("partida.id"), nullable=False, index=True),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="enviada"),
        sa.Column("token", sa.String(40), nullable=False, unique=True, index=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("resumen", sa.JSON(), nullable=False),
        sa.Column("archivo", sa.String(), nullable=False, server_default=""),
        sa.Column("comentario", sa.String(), nullable=False, server_default=""),
        sa.Column("respondida_por", sa.String(), nullable=False, server_default=""),
        sa.Column("creado", sa.DateTime(), nullable=False),
        sa.Column("respondida_en", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("partida_id", "numero", name="uq_version_partida_numero"),
    )
    with op.batch_alter_table("partida") as b:
        b.add_column(sa.Column("version_aprobada", sa.Integer(), nullable=True))
    partida = sa.table("partida", sa.column("estado"), sa.column("version_aprobada"))
    op.execute(partida.update().where(partida.c.estado.in_(YA_APROBADAS)).values(version_aprobada=0))


def downgrade() -> None:
    with op.batch_alter_table("partida") as b:
        b.drop_column("version_aprobada")
    op.drop_table("version_diseno")
