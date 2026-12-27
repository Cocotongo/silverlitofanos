"""Rutas de las partidas (cada producto de una orden), comunes a todas las lineas de producto."""
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, col, select

from ..diseno import revision, servicio as diseno
from ..produccion import servicio as taller
from ..produccion.modelos import Impresora
from ..lineas import LINEAS, linea
from ..ventas import dominio, servicio
from .db import ARCHIVOS, sesion
from .modelos import FASES_TALLER, Fase, Partida, PartidaCambios

router = APIRouter(prefix="/api", tags=["partidas"])


class PartidaLeer(BaseModel):
    """La partida con lo que la pantalla necesita de su orden."""
    id: int
    orden_id: int
    linea: str
    producto: str
    cantidad: int
    precio: float
    importe: float
    estado: str
    notas: str
    creado: datetime
    archivo: str
    archivos: list[str]
    config: dict[str, Any]
    generado: bool
    version_aprobada: Optional[int] = None
    resumen: dict[str, Any]
    folio: str
    orden_estado: str
    cliente: str
    telefono: str
    fase: Fase
    bloqueo_produccion: Optional[str] = None


def carpeta(p: Partida) -> Path:
    return ARCHIVOS / p.carpeta


def obtener(s: Session, partida_id: int) -> Partida:
    p = s.get(Partida, partida_id)
    if not p:
        raise HTTPException(404, "Partida no encontrada")
    return p


def leer(s: Session, p: Partida) -> PartidaLeer:
    datos = servicio.datos_de_orden_para_partida(s, p)
    datos["bloqueo_produccion"] = datos["bloqueo_produccion"] or diseno.motivo_sin_diseno(p)
    return PartidaLeer(**p.model_dump(), importe=p.importe, **datos)


def validar(fn, *args):
    try:
        return fn(*args)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))


def borrar_archivos(p: Partida) -> None:
    shutil.rmtree(carpeta(p), ignore_errors=True)


def borrar_partida(s: Session, p: Partida) -> None:
    """Quita la partida con sus versiones de diseño y sus archivos (sin hacer commit)."""
    for v in diseno.versiones(s, p.id):
        s.delete(v)
    taller.borrar_todas(s, p.id)
    s.flush()
    borrar_archivos(p)
    s.delete(p)


@router.get("/lineas")
def lineas():
    return [l.describir() for l in LINEAS.values()]


@router.get("/productos")
def productos():
    return [{**p, "linea": l.id} for l in LINEAS.values() for p in l.productos]


@router.get("/partidas", response_model=list[PartidaLeer])
def listar(estado: Optional[str] = None, linea_id: Optional[str] = Query(None, alias="linea"),
           s: Session = Depends(sesion)):
    q = select(Partida).order_by(col(Partida.creado).desc())
    if estado:
        q = q.where(Partida.estado == estado)
    if linea_id:
        q = q.where(Partida.linea == linea_id)
    return [leer(s, p) for p in s.exec(q)]


def revisar_subidos(l, subidos: list[UploadFile]) -> None:
    """Que lleguen los archivos que pide la linea, ni de mas ni de menos, y del tipo correcto."""
    esperados = l.archivo.cantidad if l.archivo else 0
    if l.archivo and l.archivo.requerido and len(subidos) < esperados:
        faltan = esperados - len(subidos)
        raise HTTPException(400, f"Falta el archivo: {l.archivo.etiqueta}" if esperados == 1
                            else f"Faltan {faltan} de {esperados} archivos: {l.archivo.etiqueta}")
    if len(subidos) > max(esperados, 1):
        raise HTTPException(400, f"{l.nombre} lleva {esperados} archivo(s), llegaron {len(subidos)}")
    for a in subidos:
        if not l.acepta_archivo(a.filename or "", a.content_type or ""):
            raise HTTPException(400, f"Archivo no válido para {l.nombre}")


def guardar_subidos(p: Partida, subidos: list[UploadFile]) -> None:
    """Guarda los archivos del cliente como original.ext (o original_1, _2... si son varios)."""
    destino = carpeta(p)
    nombres = []
    for i, a in enumerate(subidos, 1):
        nombre = f"original{'' if len(subidos) == 1 else f'_{i}'}{Path(a.filename or '').suffix.lower()}"
        with open(destino / nombre, "wb") as f:
            shutil.copyfileobj(a.file, f)
        nombres.append(nombre)
    p.archivos = nombres
    p.archivo = nombres[0] if nombres else ""


@router.post("/ordenes/{orden_id}/partidas", response_model=PartidaLeer, status_code=201)
async def crear(orden_id: int, linea_id: str = Form(..., alias="linea"), producto: str = Form(...),
                config: str = Form("{}"), precio: Optional[float] = Form(None, ge=0), cantidad: int = Form(1, ge=1),
                notas: str = Form(""), archivo: Optional[UploadFile] = File(None),
                archivos: Optional[list[UploadFile]] = File(None), s: Session = Depends(sesion)):
    orden = servicio.obtener_orden(s, orden_id)
    servicio.rechazar(dominio.motivo_no_editar(orden.estado))
    l = linea(linea_id)
    prod = l.producto(producto)
    if not prod:
        raise HTTPException(400, "Producto desconocido")
    try:
        extra: dict[str, Any] = json.loads(config)
    except ValueError:
        raise HTTPException(400, "config debe ser JSON")
    subidos = ([archivo] if archivo else []) + list(archivos or [])
    revisar_subidos(l, subidos)
    p = Partida(orden_id=orden.id, linea=l.id, producto=producto, cantidad=cantidad, notas=notas,
                precio=prod["precio"] if precio is None else precio, estado=l.flujo[0].id,
                config=validar(l.config_inicial, prod, extra))
    destino = carpeta(p)
    destino.mkdir(parents=True)
    try:
        guardar_subidos(p, subidos)
        s.add(p)
        s.commit()
    except Exception:
        borrar_archivos(p)
        raise
    s.refresh(p)
    return leer(s, p)


@router.get("/partidas/{partida_id}", response_model=PartidaLeer)
def ver(partida_id: int, s: Session = Depends(sesion)):
    return leer(s, obtener(s, partida_id))


@router.patch("/partidas/{partida_id}", response_model=PartidaLeer)
def actualizar(partida_id: int, cambios: PartidaCambios, s: Session = Depends(sesion)):
    p = obtener(s, partida_id)
    orden = servicio.obtener_orden(s, p.orden_id)
    l = linea(p.linea)
    datos = cambios.model_dump(exclude_unset=True)
    if any(k in datos for k in ("precio", "cantidad", "config")):
        servicio.rechazar(dominio.motivo_no_editar(orden.estado))
    if "estado" in datos:
        paso = l.paso(datos["estado"])
        if not paso:
            raise HTTPException(422, f"Estado no válido para {l.nombre}")
        servicio.rechazar(dominio.motivo_no_cambiar_paso(orden.estado, servicio.cuenta_de_orden(s, orden.id),
                                                          servicio.fase(p), paso.fase))
        if paso.fase in FASES_TALLER and servicio.fase(p) not in FASES_TALLER:
            servicio.rechazar(diseno.motivo_sin_diseno(p))
    if datos.get("config") is not None:
        nueva = validar(l.actualizar_config, p.config, datos["config"])
        if nueva != p.config:
            diseno.al_cambiar_diseno(s, p)  # la version aprobada deja de valer
            p.config, p.generado, p.resumen = nueva, False, {}  # cambiaron los datos: hay que regenerar
            datos.pop("estado", None)
    antes = servicio.fase(p)
    for k, v in datos.items():
        if k != "config" and v is not None:
            setattr(p, k, v)
    despues = servicio.fase(p)
    if despues == Fase.produccion and antes not in FASES_TALLER:
        taller.asegurar_tareas(s, p)
    elif despues not in FASES_TALLER and antes in FASES_TALLER:
        taller.quitar_abiertas(s, p)
    s.add(p)
    s.commit()
    s.refresh(p)
    return leer(s, p)


@router.put("/partidas/{partida_id}/archivos", response_model=PartidaLeer)
async def cambiar_archivos(partida_id: int, archivos: list[UploadFile] = File(...), s: Session = Depends(sesion)):
    """Cambia el archivo del cliente (logo, foto...) de una partida ya creada. Hay que volver a generar."""
    p = obtener(s, partida_id)
    servicio.rechazar(dominio.motivo_no_editar(servicio.obtener_orden(s, p.orden_id).estado))
    l = linea(p.linea)
    if not l.archivo:
        raise HTTPException(400, f"{l.nombre} no lleva archivo del cliente")
    revisar_subidos(l, archivos)
    diseno.al_cambiar_diseno(s, p)  # antes de tocar archivos: en produccion no se permite
    destino = carpeta(p)
    destino.mkdir(parents=True, exist_ok=True)
    for viejo in {*p.archivos, p.archivo} - {""}:
        (destino / viejo).unlink(missing_ok=True)
    guardar_subidos(p, archivos)
    p.generado, p.resumen = False, {}
    s.add(p)
    s.commit()
    s.refresh(p)
    return leer(s, p)


@router.delete("/partidas/{partida_id}", status_code=204)
def borrar(partida_id: int, s: Session = Depends(sesion)):
    p = obtener(s, partida_id)
    servicio.rechazar(dominio.motivo_no_editar(servicio.obtener_orden(s, p.orden_id).estado))
    borrar_partida(s, p)
    s.commit()


@router.post("/partidas/{partida_id}/generar", response_model=PartidaLeer)
async def generar(partida_id: int, s: Session = Depends(sesion)):
    p = obtener(s, partida_id)
    l = linea(p.linea)
    resumen = await run_in_threadpool(l.generar, p, carpeta(p))
    # semaforo de riesgo de impresion de las piezas del ZIP (si falla, queda gris y la generacion sigue)
    if (carpeta(p) / l.descarga).is_file() and l.descarga.endswith(".zip"):
        resumen = {**resumen, "revision": await run_in_threadpool(revision.intentar, carpeta(p) / l.descarga,
                                                                  camas_activas(s), carpeta(p), l, p, resumen)}
    p.resumen = resumen
    p.generado = True
    s.add(p)
    s.commit()
    s.refresh(p)
    return leer(s, p)


def camas_activas(s: Session) -> list[tuple]:
    """(nombre, x, y, z) de las impresoras activas; sin impresoras dadas de alta, la KE."""
    return [(i.nombre, i.cama_x, i.cama_y, i.cama_z) for i in s.exec(select(Impresora).where(Impresora.activa))]


@router.get("/partidas/{partida_id}/revision/{nombre}")
def imagen_revision(partida_id: int, nombre: str, s: Session = Depends(sesion)):
    """Imagen con las zonas de riesgo de una pieza (solo existe si la pieza tiene avisos)."""
    if "/" in nombre or "\\" in nombre or nombre.startswith("."):
        raise HTTPException(404, "Archivo no disponible")
    return servir(obtener(s, partida_id), f"{revision.CARPETA}/{nombre}")


def servir(p: Partida, nombre: str, descarga: Optional[str] = None):
    ruta = carpeta(p) / nombre
    if not nombre or not ruta.is_file():
        raise HTTPException(404, "Archivo no disponible")
    return FileResponse(ruta, filename=descarga)


@router.get("/partidas/{partida_id}/archivo")
def archivo_original(partida_id: int, n: int = Query(1, ge=1), s: Session = Depends(sesion)):
    """Archivo del cliente; n = 1, 2... cuando la partida lleva varios."""
    p = obtener(s, partida_id)
    nombres = p.archivos or [p.archivo]
    return servir(p, nombres[n - 1] if n <= len(nombres) else "")


@router.get("/partidas/{partida_id}/previa")
def previa(partida_id: int, s: Session = Depends(sesion)):
    return servir(obtener(s, partida_id), "previa.png")


@router.get("/partidas/{partida_id}/descarga")
def descarga(partida_id: int, s: Session = Depends(sesion)):
    p = obtener(s, partida_id)
    l = linea(p.linea)
    if not p.generado:
        raise HTTPException(404, "Archivo no disponible")
    d = servicio.datos_de_orden_para_partida(s, p)
    return servir(p, l.descarga, l.nombre_descarga(p, d["folio"], d["cliente"]))
