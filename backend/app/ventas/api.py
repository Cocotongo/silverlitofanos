"""Rutas de ventas: clientes, ordenes (cotizacion -> orden de venta -> entrega) y pagos."""
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import model_validator
from sqlmodel import Field, Session, SQLModel, col, or_, select

from ..nucleo.db import sesion
from ..nucleo.modelos import Fase
from ..nucleo.partidas import borrar_partida
from ..produccion import servicio as taller
from . import dominio, servicio
from .modelos import Cliente, ClienteCambios, ClienteDatos, EstadoOrden, Orden, Pago
from .servicio import OrdenLeer, leer_orden, obtener_orden, rechazar

router = APIRouter(prefix="/api", tags=["ventas"])

VIGENCIA_DIAS = 15


# ---------- clientes ----------

@router.get("/clientes", response_model=list[Cliente])
def buscar_clientes(q: str = "", limite: int = Query(20, ge=1, le=200), s: Session = Depends(sesion)):
    consulta = select(Cliente).order_by(Cliente.nombre).limit(limite)
    if q.strip():
        patron = f"%{q.strip()}%"
        digitos = re.sub(r"\D", "", q)
        condiciones = [col(Cliente.nombre).ilike(patron), col(Cliente.negocio).ilike(patron)]
        if len(digitos) >= 3:
            condiciones.append(col(Cliente.telefono).contains(digitos))
        consulta = consulta.where(or_(*condiciones))
    return s.exec(consulta).all()


@router.post("/clientes", response_model=Cliente, status_code=201)
def crear_cliente(datos: ClienteDatos, s: Session = Depends(sesion)):
    c = Cliente.model_validate(datos)
    s.add(c)
    s.commit()
    s.refresh(c)
    return c


@router.patch("/clientes/{cliente_id}", response_model=Cliente)
def actualizar_cliente(cliente_id: int, cambios: ClienteCambios, s: Session = Depends(sesion)):
    c = servicio.obtener_cliente(s, cliente_id)
    for k, v in cambios.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(c, k, v.strip() if isinstance(v, str) else v)
    s.add(c)
    s.commit()
    s.refresh(c)
    return c


# ---------- ordenes ----------

class OrdenNueva(SQLModel):
    cliente_id: Optional[int] = None
    cliente: Optional[ClienteDatos] = None  # cliente nuevo, si no se eligio uno existente
    vigencia: Optional[date] = None
    fecha_compromiso: Optional[date] = None
    notas: str = ""

    @model_validator(mode="after")
    def _un_cliente(self):
        if (self.cliente_id is None) == (self.cliente is None):
            raise ValueError("Indica cliente_id (existente) o cliente (nuevo), uno de los dos")
        return self


class OrdenCambios(SQLModel):
    cliente_id: Optional[int] = None
    vigencia: Optional[date] = None
    fecha_compromiso: Optional[date] = None
    notas: Optional[str] = None


class PagoNuevo(SQLModel):
    monto: float = Field(gt=0)
    metodo: str = Field(default="Efectivo", max_length=40)
    fecha: Optional[date] = None
    referencia: str = Field(default="", max_length=120)


@router.get("/ordenes", response_model=list[OrdenLeer])
def listar_ordenes(estado: Optional[EstadoOrden] = None, cliente_id: Optional[int] = None, q: str = "",
                   s: Session = Depends(sesion)):
    consulta = select(Orden).order_by(col(Orden.creado).desc())
    if estado:
        consulta = consulta.where(Orden.estado == estado)
    if cliente_id:
        consulta = consulta.where(Orden.cliente_id == cliente_id)
    texto = q.strip()
    if texto:
        numero = re.sub(r"^(cot|ov)-?", "", texto, flags=re.I)
        condiciones = [col(Cliente.nombre).ilike(f"%{texto}%"), col(Cliente.telefono).contains(texto)]
        if numero.isdigit():
            condiciones.append(Orden.id == int(numero))
        consulta = consulta.join(Cliente, Cliente.id == Orden.cliente_id).where(or_(*condiciones))
    return servicio.leer_ordenes(s, list(s.exec(consulta)))


@router.post("/ordenes", response_model=OrdenLeer, status_code=201)
def crear_orden(datos: OrdenNueva, s: Session = Depends(sesion)):
    if datos.cliente_id is not None:
        cliente = servicio.obtener_cliente(s, datos.cliente_id)
    else:
        cliente = Cliente.model_validate(datos.cliente)
        s.add(cliente)
        s.flush()
    o = Orden(cliente_id=cliente.id, notas=datos.notas, fecha_compromiso=datos.fecha_compromiso,
              vigencia=datos.vigencia or date.today() + timedelta(days=VIGENCIA_DIAS))
    s.add(o)
    s.commit()
    s.refresh(o)
    return leer_orden(s, o)


@router.get("/ordenes/{orden_id}", response_model=OrdenLeer)
def ver_orden(orden_id: int, s: Session = Depends(sesion)):
    return leer_orden(s, obtener_orden(s, orden_id))


@router.patch("/ordenes/{orden_id}", response_model=OrdenLeer)
def actualizar_orden(orden_id: int, cambios: OrdenCambios, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    datos = cambios.model_dump(exclude_unset=True)
    if datos.get("cliente_id") is not None:
        rechazar(dominio.motivo_no_editar(o.estado))
        servicio.obtener_cliente(s, datos["cliente_id"])
    for k, v in datos.items():
        if k in ("vigencia", "fecha_compromiso") or v is not None:
            setattr(o, k, v)
    s.add(o)
    s.commit()
    s.refresh(o)
    return leer_orden(s, o)


@router.delete("/ordenes/{orden_id}", status_code=204)
def borrar_orden(orden_id: int, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    if o.estado not in (EstadoOrden.cotizacion, EstadoOrden.cancelada):
        raise HTTPException(409, "Solo se borran cotizaciones u órdenes canceladas; una orden aceptada se cancela.")
    for p in servicio.partidas_de(s, o.id):
        borrar_partida(s, p)
    for pago in servicio.pagos_de(s, o.id):
        s.delete(pago)
    s.delete(o)
    s.commit()


def _mover_partidas(s: Session, o: Orden, f: Fase, saltar: tuple[Fase, ...] = ()) -> None:
    for p in servicio.partidas_de(s, o.id):
        if servicio.fase(p) in saltar:
            continue
        paso = servicio.paso_de_fase(p.linea, f)
        if paso:
            p.estado = paso
            s.add(p)


@router.post("/ordenes/{orden_id}/aceptar", response_model=OrdenLeer)
def aceptar(orden_id: int, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    activas = sum(1 for p in servicio.partidas_de(s, o.id) if servicio.fase(p) != Fase.cancelado)
    rechazar(dominio.motivo_no_aceptar(o.estado, activas))
    o.estado, o.aceptada_en = EstadoOrden.aceptada, datetime.now(timezone.utc)
    s.add(o)
    s.commit()
    s.refresh(o)
    return leer_orden(s, o)


@router.post("/ordenes/{orden_id}/entregar", response_model=OrdenLeer)
def entregar(orden_id: int, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    partidas = servicio.partidas_de(s, o.id)
    rechazar(dominio.motivo_no_entregar(o.estado, servicio.cuenta(partidas, servicio.pagos_de(s, o.id)),
                                        [servicio.fase(p) for p in partidas]))
    _mover_partidas(s, o, Fase.entregado, saltar=(Fase.cancelado,))
    o.estado, o.entregada_en = EstadoOrden.entregada, datetime.now(timezone.utc)
    s.add(o)
    s.commit()
    s.refresh(o)
    return leer_orden(s, o)


@router.post("/ordenes/{orden_id}/cancelar", response_model=OrdenLeer)
def cancelar(orden_id: int, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    rechazar(dominio.motivo_no_cancelar(o.estado))
    for p in servicio.partidas_de(s, o.id):
        taller.quitar_abiertas(s, p)
    _mover_partidas(s, o, Fase.cancelado)
    o.estado = EstadoOrden.cancelada
    s.add(o)
    s.commit()
    s.refresh(o)
    return leer_orden(s, o)


# ---------- pagos ----------

@router.post("/ordenes/{orden_id}/pagos", response_model=OrdenLeer, status_code=201)
def registrar_pago(orden_id: int, datos: PagoNuevo, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    if o.estado == EstadoOrden.cancelada:
        raise HTTPException(409, "La orden está cancelada.")
    c = servicio.cuenta_de_orden(s, o.id)
    if datos.monto > c.saldo + dominio.CENTAVO:
        raise HTTPException(409, f"El pago (${datos.monto:,.2f}) es mayor que el saldo (${c.saldo:,.2f}).")
    s.add(Pago(orden_id=o.id, monto=round(datos.monto, 2), metodo=datos.metodo.strip() or "Efectivo",
               fecha=datos.fecha or date.today(), referencia=datos.referencia.strip()))
    s.commit()
    return leer_orden(s, o)


@router.delete("/ordenes/{orden_id}/pagos/{pago_id}", response_model=OrdenLeer)
def borrar_pago(orden_id: int, pago_id: int, s: Session = Depends(sesion)):
    o = obtener_orden(s, orden_id)
    pago = s.get(Pago, pago_id)
    if not pago or pago.orden_id != o.id:
        raise HTTPException(404, "Pago no encontrado")
    if o.estado == EstadoOrden.entregada:
        raise HTTPException(409, "La orden ya se entregó; no se pueden quitar pagos.")
    s.delete(pago)
    s.commit()
    return leer_orden(s, o)
