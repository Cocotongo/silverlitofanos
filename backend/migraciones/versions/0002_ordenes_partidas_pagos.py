"""Ordenes con partidas, clientes y pagos.

Cada pedido anterior se convierte en una orden (mismo numero) con una partida (mismo id,
misma carpeta de archivos). El cliente se toma del pedido (se juntan los que tienen el mismo
telefono, o el mismo nombre si no hay telefono) y el anticipo queda como un pago.

Revision: 0002
Anterior: 0001
"""
import re
from datetime import date, datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _ahora():
    return sa.Column("creado", sa.DateTime(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "cliente",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("telefono", sa.String(40), nullable=False, server_default=""),
        sa.Column("canal", sa.String(40), nullable=False, server_default="WhatsApp"),
        sa.Column("negocio", sa.String(120), nullable=False, server_default=""),
        sa.Column("notas", sa.String(), nullable=False, server_default=""),
        _ahora(),
    )
    op.create_table(
        "orden",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("cliente.id"), nullable=False, index=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="cotizacion", index=True),
        sa.Column("vigencia", sa.Date(), nullable=True),
        sa.Column("fecha_compromiso", sa.Date(), nullable=True),
        sa.Column("notas", sa.String(), nullable=False, server_default=""),
        _ahora(),
        sa.Column("aceptada_en", sa.DateTime(), nullable=True),
        sa.Column("entregada_en", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "pago",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("orden_id", sa.Integer(), sa.ForeignKey("orden.id"), nullable=False, index=True),
        sa.Column("monto", sa.Float(), nullable=False),
        sa.Column("metodo", sa.String(), nullable=False, server_default="Efectivo"),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("referencia", sa.String(), nullable=False, server_default=""),
        _ahora(),
    )
    op.create_table(
        "partida",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("orden_id", sa.Integer(), sa.ForeignKey("orden.id"), nullable=False, index=True),
        sa.Column("linea", sa.String(), nullable=False),
        sa.Column("producto", sa.String(), nullable=False, server_default=""),
        sa.Column("cantidad", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("precio", sa.Float(), nullable=False, server_default="0"),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("notas", sa.String(), nullable=False, server_default=""),
        _ahora(),
        sa.Column("carpeta", sa.String(), nullable=False),
        sa.Column("archivo", sa.String(), nullable=False, server_default=""),
        sa.Column("archivos", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("generado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("resumen", sa.JSON(), nullable=False),
    )
    _pasar_pedidos(op.get_bind())
    op.drop_table("pedido")


def _clave(nombre: str, telefono: str) -> str:
    digitos = re.sub(r"\D", "", telefono or "")
    return f"tel:{digitos[-10:]}" if len(digitos) >= 7 else f"nombre:{(nombre or '').strip().lower()}"


def _estado_orden(estado_pedido: str) -> str:
    return {"cancelado": "cancelada", "entregado": "entregada"}.get(estado_pedido, "aceptada")


def _pasar_pedidos(con) -> None:
    meta = sa.MetaData()
    meta.reflect(con, only=["pedido", "cliente", "orden", "pago", "partida"])
    pedido, cliente, orden, pago, partida = (meta.tables[t] for t in ("pedido", "cliente", "orden", "pago", "partida"))
    clientes: dict[str, int] = {}
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    for f in con.execute(sa.select(pedido).order_by(pedido.c.id)).mappings():
        clave = _clave(f["cliente"], f["telefono"])
        if clave not in clientes:
            clientes[clave] = con.execute(cliente.insert().values(
                nombre=(f["cliente"] or "Sin nombre").strip()[:120] or "Sin nombre", telefono=(f["telefono"] or "")[:40],
                canal=(f["canal"] or "WhatsApp")[:40], negocio="", notas="", creado=f["creado"] or ahora,
            ).returning(cliente.c.id)).scalar_one()
        estado = _estado_orden(f["estado"])
        con.execute(orden.insert().values(
            id=f["id"], cliente_id=clientes[clave], estado=estado, vigencia=None,
            fecha_compromiso=f["fecha_entrega"], notas="", creado=f["creado"] or ahora,
            aceptada_en=f["creado"] or ahora, entregada_en=ahora if estado == "entregada" else None))
        con.execute(partida.insert().values(
            id=f["id"], orden_id=f["id"], linea=f["linea"], producto=f["producto"], cantidad=1, precio=f["precio"],
            estado=f["estado"], notas=f["notas"] or "", creado=f["creado"] or ahora, carpeta=f["carpeta"],
            archivo=f["archivo"] or "", archivos=f["archivos"] or [], config=f["config"] or {},
            generado=bool(f["generado"]), resumen=f["resumen"] or {}))
        if f["anticipo"]:
            fecha = f["creado"].date() if isinstance(f["creado"], datetime) else date.today()
            con.execute(pago.insert().values(orden_id=f["id"], monto=f["anticipo"], metodo="Anticipo",
                                             fecha=fecha, referencia="pasado del pedido anterior",
                                             creado=f["creado"] or ahora))
    if con.dialect.name == "postgresql":
        for t in ("cliente", "orden", "pago", "partida"):
            con.execute(sa.text(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                                f"COALESCE((SELECT MAX(id) FROM {t}), 0) + 1, false)"))


def downgrade() -> None:
    raise NotImplementedError("No se regresa de ordenes a pedidos sueltos; restaura un respaldo.")
