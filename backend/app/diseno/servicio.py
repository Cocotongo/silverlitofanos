"""Reglas de versiones de diseño: congelar lo generado, aprobarlo y el candado de produccion."""
import os
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, col, select

from ..lineas import LINEAS
from ..nucleo.db import ARCHIVOS
from ..nucleo.modelos import FASES_TALLER, Fase, Partida
from . import vista3d
from .modelos import EstadoVersion, VersionDiseno

PREVIA = "previa.png"

# Cuánto sirve la liga pública: unos días después de que el cliente (o el taller) responde,
# y más tiempo mientras nadie responde. Después da 410.
DIAS_TRAS_RESPUESTA = int(os.environ.get("SILVER_LIGA_DIAS_RESPUESTA", "7"))
DIAS_SIN_RESPUESTA = int(os.environ.get("SILVER_LIGA_DIAS_SIN_RESPUESTA", "30"))


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # SQLite regresa fechas sin zona


def liga_vencida(v: VersionDiseno, ahora: Optional[datetime] = None) -> bool:
    ahora = ahora or datetime.now(timezone.utc)
    if v.respondida_en:
        return ahora > _utc(v.respondida_en) + timedelta(days=DIAS_TRAS_RESPUESTA)
    return ahora > _utc(v.creado) + timedelta(days=DIAS_SIN_RESPUESTA)


def carpeta_version(p: Partida, numero: int) -> Path:
    return ARCHIVOS / p.carpeta / "versiones" / f"v{numero}"


def versiones(s: Session, partida_id: int) -> list[VersionDiseno]:
    return list(s.exec(select(VersionDiseno).where(VersionDiseno.partida_id == partida_id)
                       .order_by(col(VersionDiseno.numero))))


def fase_de(p: Partida) -> Fase:
    l = LINEAS.get(p.linea)
    paso = l.paso(p.estado) if l else None
    return paso.fase if paso else Fase.nuevo


def _mover_a(p: Partida, f: Fase) -> None:
    l = LINEAS.get(p.linea)
    paso = next((x for x in l.flujo if x.fase == f), None) if l else None
    if paso:
        p.estado = paso.id


def requiere_aprobacion(p: Partida) -> bool:
    """Las lineas con paso de diseño (litofanos, cubos, letreros) necesitan el visto bueno del cliente."""
    l = LINEAS.get(p.linea)
    return bool(l) and any(x.fase == Fase.diseno for x in l.flujo)


def motivo_sin_diseno(p: Partida) -> Optional[str]:
    if requiere_aprobacion(p) and p.version_aprobada is None:
        return "Falta que el cliente apruebe el diseño: genera y envía una versión desde el producto."
    return None


def crear(s: Session, p: Partida) -> VersionDiseno:
    """Congela lo generado (vista previa + archivo de produccion) como la version siguiente y la deja enviada."""
    if not p.generado:
        raise HTTPException(409, "Primero genera los archivos para tener qué mandarle al cliente.")
    if fase_de(p) in FASES_TALLER:
        raise HTTPException(409, "Este producto ya está en producción.")
    l = LINEAS[p.linea]
    origen = ARCHIVOS / p.carpeta
    if not (origen / PREVIA).is_file():
        raise HTTPException(409, "No hay vista previa; vuelve a generar los archivos.")
    anteriores = versiones(s, p.id)
    numero = (anteriores[-1].numero if anteriores else 0) + 1
    destino = carpeta_version(p, numero)
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origen / PREVIA, destino / PREVIA)
    archivo = l.descarga if (origen / l.descarga).is_file() else ""
    if archivo:
        shutil.copy2(origen / archivo, destino / archivo)
        with zipfile.ZipFile(destino / archivo) as z:
            nombres = z.namelist()
        # copia ligera del modelo y fotos de angulos para la liga del cliente (si falla, la version sale igual)
        vista3d.intentar(destino / archivo, l.piezas_vista(p, origen, nombres), destino)
    for v in anteriores:
        if v.estado == EstadoVersion.enviada:
            v.estado = EstadoVersion.reemplazada
            s.add(v)
    v = VersionDiseno(partida_id=p.id, numero=numero, config=p.config, resumen=p.resumen, archivo=archivo)
    if fase_de(p) == Fase.nuevo:
        _mover_a(p, Fase.diseno)
    s.add(v)
    s.add(p)
    return v


def aprobar(s: Session, p: Partida, v: VersionDiseno, por: str) -> None:
    if v.estado != EstadoVersion.enviada:
        raise HTTPException(409, f"La versión v{v.numero} ya no espera respuesta ({v.estado}).")
    if fase_de(p) in FASES_TALLER:
        raise HTTPException(409, "Este producto ya está en producción.")
    for otra in versiones(s, p.id):
        if otra.id != v.id and otra.estado == EstadoVersion.aprobada:
            otra.estado = EstadoVersion.reemplazada
            s.add(otra)
    v.estado, v.respondida_por, v.respondida_en = EstadoVersion.aprobada, por, datetime.now(timezone.utc)
    p.version_aprobada = v.numero
    if fase_de(p) in (Fase.nuevo, Fase.diseno):
        _mover_a(p, Fase.aprobado)
    s.add(v)
    s.add(p)


def pedir_cambios(s: Session, v: VersionDiseno, comentario: str) -> None:
    if v.estado != EstadoVersion.enviada:
        raise HTTPException(409, f"La versión v{v.numero} ya no espera respuesta ({v.estado}).")
    v.estado, v.comentario = EstadoVersion.cambios, comentario.strip()
    v.respondida_por, v.respondida_en = "cliente", datetime.now(timezone.utc)
    s.add(v)


def al_cambiar_diseno(s: Session, p: Partida) -> None:
    """La configuracion cambio: la aprobacion ya no vale (y en produccion no se permite)."""
    if p.version_aprobada is None:
        return
    if fase_de(p) in FASES_TALLER:
        raise HTTPException(409, f"Ya está en producción con la versión aprobada v{p.version_aprobada}; "
                                 "no se cambia el diseño.")
    for v in versiones(s, p.id):
        if v.estado == EstadoVersion.aprobada:
            v.estado = EstadoVersion.reemplazada
            s.add(v)
    p.version_aprobada = None
    if fase_de(p) == Fase.aprobado:
        _mover_a(p, Fase.diseno)
