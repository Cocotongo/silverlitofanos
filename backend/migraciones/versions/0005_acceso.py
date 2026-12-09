"""Acceso: usuarios y sesiones por dispositivo.

Sin usuarios SilVer sigue abierto; las cuentas se crean con `python -m app.acceso crear`.

Revision: 0005
Anterior: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usuario",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("usuario", sa.String(40), nullable=False),
        sa.Column("nombre", sa.String(80), nullable=False, server_default=""),
        sa.Column("clave", sa.String(200), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("creado", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_usuario_usuario", "usuario", ["usuario"], unique=True)
    op.create_table(
        "sesion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("creado", sa.DateTime(), nullable=False),
        sa.Column("expira", sa.DateTime(), nullable=False),
        sa.Column("dispositivo", sa.String(200), nullable=False, server_default=""),
    )
    op.create_index("ix_sesion_token_hash", "sesion", ["token_hash"], unique=True)
    op.create_index("ix_sesion_usuario_id", "sesion", ["usuario_id"])


def downgrade() -> None:
    op.drop_table("sesion")
    op.drop_table("usuario")
