"""Perfil LED: pinza para el cable (aletas en zigzag junto a la salida).

Revision: 0007
Anterior: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NUEVAS = {"pinza_cable": 2.8, "pinza_alto": 6.0}


def upgrade() -> None:
    existentes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("perfil_led")}
    for k, v in NUEVAS.items():
        if k not in existentes:
            op.add_column("perfil_led", sa.Column(k, sa.Float(), nullable=False, server_default=str(v)))


def downgrade() -> None:
    for k in NUEVAS:
        op.drop_column("perfil_led", k)
