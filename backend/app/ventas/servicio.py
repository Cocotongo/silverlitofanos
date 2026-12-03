"""Casos de uso de ventas: leer ordenes con sus partidas y pagos, y aplicar las reglas de dominio."""
from collections import defaultdict
from datetime import date, datetime
from typing import Any, Iterable, Optional

from fastapi import HTTPException
from pydantic import BaseModel
from sqlmodel import Session, col, select

from ..lineas import LINEAS
from ..nucleo.modelos import Fase, Partida
from . import dominio
from .modelos import Cliente, EstadoOrden, Orden, Pago


def rechazar(motivo: Optional[str]) -> None:
    """409 con el motivo, si lo hay (la accion choca con el estado de la orden)."""
    if motivo:
        raise HTTPException(409, motivo)


def obtener_orden(s: Session, orden_id: int) -> Orden:
    o = s.get(Orden, orden_id)
    if not o:
        raise HTTPException(404, "Orden no encontrada")
    return o


def obtener_cliente(s: Session, cliente_id: int) -> Cliente:
    c = s.get(Cliente, cliente_id)
    if not c:
        raise HTTPException(404, "Cliente no encontrado")
    return c


def fase(p: Partida) -> Fase:
    l = LINEAS.get(p.linea)
    paso = l.paso(p.estado) if l else None
    return paso.fase if paso else Fase.nuevo


def paso_de_fase(linea_id: str, f: Fase) -> Optional[str]:
    l = LINEAS.get(linea_id)
    return next((p.id for p in l.flujo if p.fase == f), None) if l else None


def cuenta(partidas: Iterable[Partida], pagos: Iterable[Pago]) -> dominio.Cuenta:
    return dominio.cuenta((p.importe for p in partidas if fase(p) != Fase.cancelado), (x.monto for x in pagos))


def _agrupar(s: Session, modelo, ids: list[int]) -> dict[int, list]:
    grupos: dict[int, list] = defaultdict(list)
    if ids:
        for fila in s.exec(select(modelo).where(col(modelo.orden_id).in_(ids)).order_by(modelo.id)):
            grupos[fila.orden_id].append(fila)
    return grupos


def partidas_de(s: Session, orden_id: int) -> list[Partida]:
    return _agrupar(s, Partida, [orden_id])[orden_id]


def pagos_de(s: Session, orden_id: int) -> list[Pago]:
    return _agrupar(s, Pago, [orden_id])[orden_id]


def cuenta_de_orden(s: Session, orden_id: int) -> dominio.Cuenta:
    return cuenta(partidas_de(s, orden_id), pagos_de(s, orden_id))


# ---------- lo que devuelve la API ----------

class PartidaResumen(BaseModel):
    id: int
    linea: str
    linea_nombre: str
    producto: str
    producto_nombre: str
    cantidad: int
    precio: float
    importe: float
    estado: str
    estado_nombre: str
    fase: Fase
    generado: bool


class OrdenLeer(BaseModel):
    id: int
    folio: str
    estado: EstadoOrden
    cliente: Cliente
    vigencia: Optional[date]
    fecha_compromiso: Optional[date]
    notas: str
    creado: datetime
    aceptada_en: Optional[datetime]
    entregada_en: Optional[datetime]
    total: float
    pagado: float
    saldo: float
    anticipo_minimo: float
    anticipo_requerido: float
    anticipo_cubierto: bool
    bloqueo_produccion: Optional[str]  # por que aun no puede entrar a taller (None = puede)
    partidas: list[PartidaResumen]
    pagos: list[Pago]


def resumen_partida(p: Partida) -> PartidaResumen:
    l = LINEAS.get(p.linea)
    prod = l.producto(p.producto) if l else None
    paso = l.paso(p.estado) if l else None
    return PartidaResumen(id=p.id, linea=p.linea, linea_nombre=l.nombre if l else p.linea, producto=p.producto,
                          producto_nombre=prod["nombre"] if prod else p.producto, cantidad=p.cantidad,
                          precio=p.precio, importe=p.importe, estado=p.estado,
                          estado_nombre=paso.nombre if paso else p.estado, fase=fase(p), generado=p.generado)


def leer_ordenes(s: Session, ordenes: list[Orden]) -> list[OrdenLeer]:
    ids = [o.id for o in ordenes]
    partidas, pagos = _agrupar(s, Partida, ids), _agrupar(s, Pago, ids)
    clientes = {c.id: c for c in s.exec(select(Cliente).where(col(Cliente.id).in_({o.cliente_id for o in ordenes})))}
    salida = []
    for o in ordenes:
        c = cuenta(partidas[o.id], pagos[o.id])
        salida.append(OrdenLeer(
            **o.model_dump(include={"id", "vigencia", "fecha_compromiso", "notas", "creado", "aceptada_en",
                                    "entregada_en"}, warnings=False), estado=EstadoOrden(o.estado),
            folio=dominio.folio(o.id, o.estado), cliente=clientes[o.cliente_id], total=c.total, pagado=c.pagado,
            saldo=c.saldo, anticipo_minimo=c.anticipo_minimo, anticipo_requerido=c.anticipo_requerido,
            anticipo_cubierto=c.anticipo_cubierto, bloqueo_produccion=dominio.motivo_no_producir(o.estado, c),
            partidas=[resumen_partida(p) for p in partidas[o.id]], pagos=pagos[o.id]))
    return salida


def leer_orden(s: Session, o: Orden) -> OrdenLeer:
    return leer_ordenes(s, [o])[0]


def datos_de_orden_para_partida(s: Session, p: Partida) -> dict[str, Any]:
    """Lo que la pantalla de una partida necesita saber de su orden (folio, cliente, candado)."""
    o = obtener_orden(s, p.orden_id)
    cli = obtener_cliente(s, o.cliente_id)
    c = cuenta_de_orden(s, o.id)
    return {"folio": dominio.folio(o.id, o.estado), "orden_estado": EstadoOrden(o.estado).value, "cliente": cli.nombre,
            "telefono": cli.telefono, "fase": fase(p), "bloqueo_produccion": dominio.motivo_no_producir(o.estado, c)}
