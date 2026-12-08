"""Rutas del taller: tablero por estacion, cola por impresora, impresoras y acciones sobre tareas."""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Field, Session, SQLModel, col, select

from ..diseno import servicio as diseno
from ..lineas import LINEAS
from ..nucleo.db import sesion
from ..nucleo.modelos import FASES_TALLER, Fase, Partida
from ..nucleo.partidas import obtener
from ..ventas import dominio, servicio as ventas
from ..ventas.modelos import Cliente, EstadoOrden, Orden
from . import servicio
from .modelos import (ESTACIONES, EstadoTarea, Impresora, ImpresoraCambios, ImpresoraDatos, Tarea)

router = APIRouter(prefix="/api", tags=["taller"])


class TareaLeer(BaseModel):
    id: int
    estacion: str
    estacion_nombre: str
    secuencia: int
    estado: EstadoTarea
    impresora_id: Optional[int]
    impresora: Optional[str]
    minutos_estimados: Optional[int]
    minutos_reales: int
    gramos_reales: Optional[float]
    intentos: int
    problema: str
    notas: str
    inicio: Optional[datetime]
    fin: Optional[datetime]


class Tarjeta(BaseModel):
    """Una partida en el tablero del taller (sin precios)."""
    partida_id: int
    orden_id: int
    folio: str
    cliente: str
    linea: str
    linea_nombre: str
    producto: str
    cantidad: int
    notas: str
    fecha_compromiso: Optional[date]
    columna: str  # "por_iniciar" o el id de la estacion actual
    bloqueo: Optional[str]  # por que no puede iniciar (solo en por_iniciar)
    miniatura: Optional[str]
    gramos: float
    tarea: Optional[TareaLeer]
    ruta: list[TareaLeer]


class Tablero(BaseModel):
    estaciones: list[dict]
    tarjetas: list[Tarjeta]


class ColaImpresora(BaseModel):
    impresora: Optional[Impresora]  # None = tareas sin impresora asignada
    minutos: int
    tareas: list[Tarjeta]


class TareaCambios(SQLModel):
    impresora_id: Optional[int] = None
    notas: Optional[str] = Field(default=None, max_length=500)


class Terminar(SQLModel):
    gramos: Optional[float] = Field(default=None, ge=0)


class Motivo(SQLModel):
    motivo: str = Field(default="", max_length=300)


def _leer_tarea(t: Tarea, impresoras: dict[int, Impresora]) -> TareaLeer:
    imp = impresoras.get(t.impresora_id) if t.impresora_id else None
    return TareaLeer(**t.model_dump(warnings=False, exclude={"estado", "partida_id", "creado"}),
                     estado=EstadoTarea(t.estado), estacion_nombre=ESTACIONES.get(t.estacion, t.estacion),
                     impresora=imp.nombre if imp else None)


def _miniatura(p: Partida) -> Optional[str]:
    if p.version_aprobada:
        return f"/api/partidas/{p.id}/versiones/{p.version_aprobada}/previa"
    if p.generado:
        return f"/api/partidas/{p.id}/previa"
    l = LINEAS.get(p.linea)
    if l and l.archivo and l.archivo.acepta == "image/*":
        return f"/api/partidas/{p.id}/archivo"
    return None


def _tarjeta(s: Session, p: Partida, o: Orden, c: Cliente, impresoras: dict[int, Impresora]) -> Tarjeta:
    l = LINEAS.get(p.linea)
    prod = l.producto(p.producto) if l else None
    tareas = servicio.tareas_de(s, p.id) if servicio.fase_taller(p) else []
    a = servicio.actual(tareas)
    bloqueo = None
    if not tareas:
        bloqueo = dominio.motivo_no_producir(o.estado, ventas.cuenta_de_orden(s, o.id)) or diseno.motivo_sin_diseno(p)
    return Tarjeta(partida_id=p.id, orden_id=o.id, folio=dominio.folio(o.id, o.estado), cliente=c.nombre,
                   linea=p.linea, linea_nombre=l.nombre if l else p.linea,
                   producto=prod["nombre"] if prod else p.producto, cantidad=p.cantidad, notas=p.notas,
                   fecha_compromiso=o.fecha_compromiso, columna=a.estacion if a else "por_iniciar",
                   bloqueo=bloqueo, miniatura=_miniatura(p), gramos=round(servicio.gramos(p), 1),
                   tarea=_leer_tarea(a, impresoras) if a else None,
                   ruta=[_leer_tarea(t, impresoras) for t in tareas])


def _impresoras(s: Session) -> dict[int, Impresora]:
    return {i.id: i for i in s.exec(select(Impresora))}


def _en_taller(s: Session):
    """Partidas de ordenes aceptadas que estan por iniciar o en produccion, con su orden y cliente."""
    filas = s.exec(select(Partida, Orden, Cliente).join(Orden, Orden.id == Partida.orden_id)
                   .join(Cliente, Cliente.id == Orden.cliente_id)
                   .where(Orden.estado == EstadoOrden.aceptada.value).order_by(col(Partida.id)))
    for p, o, c in filas:
        f = ventas.fase(p)
        sin_diseno = not diseno.requiere_aprobacion(p) and f == Fase.nuevo
        if f in (Fase.aprobado, Fase.produccion) or sin_diseno:
            yield p, o, c


def _orden_urgencia(t: Tarjeta):
    return (t.fecha_compromiso or date.max, t.partida_id)


@router.get("/taller/tablero", response_model=Tablero)
def tablero(s: Session = Depends(sesion)):
    impresoras = _impresoras(s)
    tarjetas = []
    for p, o, c in _en_taller(s):
        if ventas.fase(p) == Fase.produccion:
            servicio.asegurar_tareas(s, p)  # partidas que pasaron a produccion antes del tablero
        tarjetas.append(_tarjeta(s, p, o, c, impresoras))
    s.commit()
    estaciones = [{"id": "por_iniciar", "nombre": "Por iniciar"}] + [{"id": k, "nombre": v} for k, v in ESTACIONES.items()]
    return Tablero(estaciones=estaciones, tarjetas=sorted(tarjetas, key=_orden_urgencia))


@router.get("/taller/cola", response_model=list[ColaImpresora])
def cola(s: Session = Depends(sesion)):
    impresoras = _impresoras(s)
    grupos: dict[Optional[int], list[Tarjeta]] = {i: [] for i in impresoras if impresoras[i].activa}
    for p, o, c in _en_taller(s):
        if ventas.fase(p) != Fase.produccion:
            continue
        servicio.asegurar_tareas(s, p)
        t = _tarjeta(s, p, o, c, impresoras)
        if t.tarea and t.tarea.estacion == "impresion":
            grupos.setdefault(t.tarea.impresora_id, []).append(t)
    s.commit()
    salida = []
    for imp_id, tarjetas in grupos.items():
        tarjetas.sort(key=lambda t: (t.tarea.estado != EstadoTarea.en_curso, *_orden_urgencia(t)))
        minutos = sum(max((t.tarea.minutos_estimados or 0) - t.tarea.minutos_reales, 0) for t in tarjetas)
        salida.append(ColaImpresora(impresora=impresoras.get(imp_id) if imp_id else None, minutos=minutos,
                                    tareas=tarjetas))
    return sorted(salida, key=lambda c: (c.impresora is None, c.impresora.id if c.impresora else 0))


@router.post("/partidas/{partida_id}/producir", response_model=Tarjeta)
def producir(partida_id: int, s: Session = Depends(sesion)):
    """Manda la partida al taller: revisa los candados, la pasa a produccion y crea su ruta."""
    p = obtener(s, partida_id)
    o = ventas.obtener_orden(s, p.orden_id)
    if servicio.fase_taller(p):
        raise HTTPException(409, "Esta partida ya está en el taller.")
    ventas.rechazar(dominio.motivo_no_producir(o.estado, ventas.cuenta_de_orden(s, o.id)))
    ventas.rechazar(diseno.motivo_sin_diseno(p))
    paso = ventas.paso_de_fase(p.linea, Fase.produccion)
    if not paso:
        raise HTTPException(409, "Esta línea no tiene paso de producción.")
    p.estado = paso
    s.add(p)
    servicio.asegurar_tareas(s, p)
    s.commit()
    return _tarjeta(s, p, o, s.get(Cliente, o.cliente_id), _impresoras(s))


def _tarea(s: Session, tarea_id: int) -> tuple[Tarea, Partida]:
    t = s.get(Tarea, tarea_id)
    if not t:
        raise HTTPException(404, "Tarea no encontrada")
    p = obtener(s, t.partida_id)
    if ventas.fase(p) != Fase.produccion and EstadoTarea(t.estado) != EstadoTarea.hecha:
        raise HTTPException(409, "La partida ya no está en producción.")
    return t, p


def _responder(s: Session, p: Partida) -> Tarjeta:
    s.commit()
    s.refresh(p)
    o = s.get(Orden, p.orden_id)
    return _tarjeta(s, p, o, s.get(Cliente, o.cliente_id), _impresoras(s))


@router.post("/tareas/{tarea_id}/iniciar", response_model=Tarjeta)
def iniciar(tarea_id: int, s: Session = Depends(sesion)):
    t, p = _tarea(s, tarea_id)
    servicio.iniciar(s, t, p)
    return _responder(s, p)


@router.post("/tareas/{tarea_id}/pausar", response_model=Tarjeta)
def pausar(tarea_id: int, datos: Motivo = Motivo(), s: Session = Depends(sesion)):
    t, p = _tarea(s, tarea_id)
    servicio.pausar(s, t, datos.motivo)
    return _responder(s, p)


@router.post("/tareas/{tarea_id}/terminar", response_model=Tarjeta)
def terminar(tarea_id: int, datos: Terminar = Terminar(), s: Session = Depends(sesion)):
    t, p = _tarea(s, tarea_id)
    servicio.terminar(s, t, p, datos.gramos)
    return _responder(s, p)


@router.post("/tareas/{tarea_id}/fallo", response_model=Tarjeta)
def fallo(tarea_id: int, datos: Motivo = Motivo(), s: Session = Depends(sesion)):
    t, p = _tarea(s, tarea_id)
    servicio.fallo_impresion(s, t, datos.motivo)
    return _responder(s, p)


@router.patch("/tareas/{tarea_id}", response_model=Tarjeta)
def cambiar_tarea(tarea_id: int, cambios: TareaCambios, s: Session = Depends(sesion)):
    t, p = _tarea(s, tarea_id)
    datos = cambios.model_dump(exclude_unset=True)
    if "impresora_id" in datos:
        if t.estacion != "impresion":
            raise HTTPException(409, "Solo la impresión va en una impresora.")
        if EstadoTarea(t.estado) == EstadoTarea.en_curso:
            raise HTTPException(409, "No se cambia de impresora a media impresión; páusala primero.")
        imp = s.get(Impresora, datos["impresora_id"]) if datos["impresora_id"] else None
        if datos["impresora_id"] and not imp:
            raise HTTPException(404, "Impresora no encontrada")
        t.impresora_id = imp.id if imp else None
        t.minutos_estimados = servicio.estimar_minutos(p, imp)
    if datos.get("notas") is not None:
        t.notas = datos["notas"].strip()
    s.add(t)
    return _responder(s, p)


# ---------- impresoras ----------

@router.get("/impresoras", response_model=list[Impresora])
def impresoras(s: Session = Depends(sesion)):
    return s.exec(select(Impresora).order_by(Impresora.id)).all()


@router.post("/impresoras", response_model=Impresora, status_code=201)
def crear_impresora(datos: ImpresoraDatos, s: Session = Depends(sesion)):
    i = Impresora.model_validate(datos)
    s.add(i)
    s.commit()
    s.refresh(i)
    return i


@router.patch("/impresoras/{impresora_id}", response_model=Impresora)
def cambiar_impresora(impresora_id: int, cambios: ImpresoraCambios, s: Session = Depends(sesion)):
    i = s.get(Impresora, impresora_id)
    if not i:
        raise HTTPException(404, "Impresora no encontrada")
    for k, v in cambios.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(i, k, v)
    s.add(i)
    s.commit()
    s.refresh(i)
    return i
