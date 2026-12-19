"""Perfil LED: medidas de la peana (base para pararlo) y de la pila recargable.

Revision: 0006
Anterior: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

NUEVAS = {"peana_margen": 10.0, "peana_ranura": 8.0, "peana_pared": 2.4, "peana_hueco": 24.0,
          "peana_holgura": 0.3, "peana_interruptor": 12.0, "pila_wh": 22.0, "tira_w_m": 5.0}


def upgrade() -> None:
    existentes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("perfil_led")}
    for k, v in NUEVAS.items():
        if k not in existentes:
            op.add_column("perfil_led", sa.Column(k, sa.Float(), nullable=False, server_default=str(v)))


def downgrade() -> None:
    for k in NUEVAS:
        op.drop_column("perfil_led", k)
