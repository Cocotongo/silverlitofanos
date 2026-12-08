"""Reglas del taller: crear la ruta de tareas, avanzar por estaciones y repartir la impresion."""
from datetime import datetime, timezone
from typing import Iterable, Optional

from fastapi import HTTPException
from sqlmodel import Session, col, select

from ..lineas import LINEAS
from ..nucleo.modelos import Fase, Partida
from .modelos import ESTACIONES, EstadoTarea, Impresora, Tarea, ahora

ABIERTAS = (EstadoTarea.pendiente, EstadoTarea.en_curso, EstadoTarea.pausada)


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def fase_taller(p: Partida) -> bool:
    l = LINEAS.get(p.linea)
    paso = l.paso(p.estado) if l else None
    return bool(paso) and paso.fase in (Fase.produccion, Fase.listo, Fase.entregado)


def tareas_de(s: Session, partida_id: int) -> list[Tarea]:
    return list(s.exec(select(Tarea).where(Tarea.partida_id == partida_id).order_by(col(Tarea.secuencia))))


def actual(tareas: Iterable[Tarea]) -> Optional[Tarea]:
    """La primera tarea que no esta hecha: ahi va la partida."""
    return next((t for t in tareas if EstadoTarea(t.estado) != EstadoTarea.hecha), None)


def gramos(p: Partida) -> float:
    r = p.resumen or {}
    g = sum(float(r.get(k) or 0) for k in ("gramos", "gramos_base_tapa"))
    return g * p.cantidad


def carga_minutos(s: Session, impresora_id: int) -> int:
    filas = s.exec(select(Tarea).where(Tarea.impresora_id == impresora_id, Tarea.estacion == "impresion",
                                       col(Tarea.estado).in_([e.value for e in ABIERTAS])))
    return sum(max((t.minutos_estimados or 0) - t.minutos_reales, 0) for t in filas)


def elegir_impresora(s: Session, p: Partida) -> Optional[Impresora]:
    """La impresora activa con menos trabajo en cola; si la linea pide multicolor, prefiere las de AMS."""
    activas = list(s.exec(select(Impresora).where(Impresora.activa == True).order_by(Impresora.id)))  # noqa: E712
    if not activas:
        return None
    l = LINEAS.get(p.linea)
    if l and l.multicolor and any(i.multicolor for i in activas):
        activas = [i for i in activas if i.multicolor]
    return min(activas, key=lambda i: (carga_minutos(s, i.id), i.id))


def estimar_minutos(p: Partida, imp: Optional[Impresora]) -> Optional[int]:
    g = gramos(p)
    if not g or not imp:
        return None
    return max(1, round(g / imp.gramos_hora * 60))


def asegurar_tareas(s: Session, p: Partida) -> list[Tarea]:
    """Crea la ruta de la partida (una tarea por estacion de su linea) si aun no la tiene."""
    existentes = tareas_de(s, p.id)
    if existentes:
        return existentes
    l = LINEAS.get(p.linea)
    estaciones = l.estaciones if l else ("impresion", "calidad", "empaque")
    nuevas = []
    for i, e in enumerate(estaciones, 1):
        t = Tarea(partida_id=p.id, estacion=e, secuencia=i)
        if e == "impresion":
            imp = elegir_impresora(s, p)
            t.impresora_id = imp.id if imp else None
            t.minutos_estimados = estimar_minutos(p, imp)
        s.add(t)
        s.flush()  # para que la siguiente partida vea esta carga al elegir impresora
        nuevas.append(t)
    return nuevas


def quitar_abiertas(s: Session, p: Partida) -> None:
    """La partida salio del taller (regreso a diseño o se cancelo): se borra lo que no se hizo."""
    for t in tareas_de(s, p.id):
        if EstadoTarea(t.estado) != EstadoTarea.hecha:
            s.delete(t)


def borrar_todas(s: Session, partida_id: int) -> None:
    for t in tareas_de(s, partida_id):
        s.delete(t)


def _paso(p: Partida, estacion: Optional[str]) -> Optional[str]:
    """Paso del flujo de la linea que corresponde a la estacion (impresion = primero de produccion)."""
    l = LINEAS.get(p.linea)
    if not l:
        return None
    if estacion is None:
        return next((x.id for x in l.flujo if x.fase == Fase.listo), None)
    prod = [x.id for x in l.flujo if x.fase == Fase.produccion]
    if not prod:
        return None
    return prod[0] if estacion == "impresion" else prod[-1]


def _acumular(t: Tarea) -> None:
    if EstadoTarea(t.estado) == EstadoTarea.en_curso and t.inicio:
        t.minutos_reales += max(0, round((ahora() - _utc(t.inicio)).total_seconds() / 60))
    t.inicio = None


def _exigir_actual(s: Session, t: Tarea) -> None:
    a = actual(tareas_de(s, t.partida_id))
    if not a or a.id != t.id:
        nombre = ESTACIONES.get(a.estacion, a.estacion) if a else "ninguna"
        raise HTTPException(409, f"Primero se termina la estación anterior ({nombre}).")


def iniciar(s: Session, t: Tarea, p: Partida) -> None:
    estado = EstadoTarea(t.estado)
    if estado == EstadoTarea.hecha:
        raise HTTPException(409, "Esta tarea ya está terminada.")
    if estado == EstadoTarea.en_curso:
        return
    _exigir_actual(s, t)
    if t.estacion == "impresion":
        if not t.impresora_id:
            raise HTTPException(409, "Elige en qué impresora va antes de iniciar.")
        ocupada = s.exec(select(Tarea).where(Tarea.impresora_id == t.impresora_id, Tarea.id != t.id,
                                             Tarea.estado == EstadoTarea.en_curso.value)).first()
        if ocupada:
            imp = s.get(Impresora, t.impresora_id)
            raise HTTPException(409, f"{imp.nombre} ya está imprimiendo otra partida (#{ocupada.partida_id}).")
    t.estado, t.inicio, t.problema = EstadoTarea.en_curso, ahora(), ""
    paso = _paso(p, t.estacion)
    if paso:
        p.estado = paso
    s.add(t)
    s.add(p)


def pausar(s: Session, t: Tarea, problema: str = "") -> None:
    if EstadoTarea(t.estado) == EstadoTarea.hecha:
        raise HTTPException(409, "Esta tarea ya está terminada.")
    _acumular(t)
    t.estado = EstadoTarea.pausada
    if problema.strip():
        t.problema = problema.strip()
    s.add(t)


def terminar(s: Session, t: Tarea, p: Partida, gramos_reales: Optional[float] = None) -> None:
    if EstadoTarea(t.estado) == EstadoTarea.hecha:
        return
    _exigir_actual(s, t)
    _acumular(t)
    t.estado, t.fin, t.problema = EstadoTarea.hecha, ahora(), ""
    if gramos_reales is not None:
        t.gramos_reales = gramos_reales
    s.add(t)
    s.flush()
    siguiente = actual(tareas_de(s, p.id))
    paso = _paso(p, siguiente.estacion if siguiente else None)
    if paso:
        p.estado = paso
    s.add(p)


def fallo_impresion(s: Session, t: Tarea, motivo: str) -> None:
    """La impresion salio mal: se repite (vuelve a la cola) y se anota el motivo."""
    if t.estacion != "impresion":
        raise HTTPException(409, "Solo una impresión se marca como fallida; usa 'Reportar problema'.")
    if EstadoTarea(t.estado) == EstadoTarea.hecha:
        raise HTTPException(409, "Esta tarea ya está terminada.")
    _acumular(t)
    t.estado, t.intentos, t.problema = EstadoTarea.pendiente, t.intentos + 1, motivo.strip() or "Falló la impresión"
    s.add(t)
