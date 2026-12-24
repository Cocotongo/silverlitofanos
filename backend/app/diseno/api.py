"""Rutas de versiones de diseño: las del taller y la liga publica que abre el cliente."""
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlmodel import Field, Session, SQLModel, select

from ..lineas import LINEAS, linea
from ..nucleo.db import sesion
from ..nucleo.partidas import PartidaLeer, leer, obtener
from ..ventas import dominio
from ..ventas.modelos import Cliente, Orden
from . import servicio, vista3d
from .modelos import EstadoVersion, VersionDiseno

router = APIRouter(prefix="/api", tags=["diseño"])


class Publicacion(BaseModel):
    url_publica: Optional[str]


@router.get("/diseno/publicacion", response_model=Publicacion)
def publicacion():
    """Dirección con la que el cliente abre la liga (SILVER_URL_PUBLICA, p. ej. el Funnel de Tailscale).

    Sin definir, el taller usa la dirección con la que abrió SilVer.
    """
    url = os.environ.get("SILVER_URL_PUBLICA", "").strip().rstrip("/")
    return Publicacion(url_publica=url or None)


class VersionLeer(BaseModel):
    id: int
    partida_id: int
    numero: int
    estado: EstadoVersion
    token: str
    archivo: str
    comentario: str
    respondida_por: str
    creado: datetime
    respondida_en: Optional[datetime]
    config: dict
    resumen: dict


class Respuesta(SQLModel):
    comentario: str = Field(default="", max_length=1000)


def _version(s: Session, partida_id: int, numero: int) -> VersionDiseno:
    v = s.exec(select(VersionDiseno).where(VersionDiseno.partida_id == partida_id,
                                           VersionDiseno.numero == numero)).first()
    if not v:
        raise HTTPException(404, "Versión no encontrada")
    return v


def _leer(v: VersionDiseno) -> VersionLeer:
    return VersionLeer(**v.model_dump(warnings=False) | {"estado": EstadoVersion(v.estado)})


def _servir(ruta, descarga: Optional[str] = None):
    if not ruta.is_file():
        raise HTTPException(404, "Archivo no disponible")
    return FileResponse(ruta, filename=descarga)


# ---------- taller ----------

@router.get("/partidas/{partida_id}/versiones", response_model=list[VersionLeer])
def listar(partida_id: int, s: Session = Depends(sesion)):
    obtener(s, partida_id)
    return [_leer(v) for v in servicio.versiones(s, partida_id)]


@router.post("/partidas/{partida_id}/versiones", response_model=VersionLeer, status_code=201)
def enviar(partida_id: int, s: Session = Depends(sesion)):
    """Congela lo generado como la siguiente version y la deja esperando respuesta del cliente."""
    v = servicio.crear(s, obtener(s, partida_id))
    s.commit()
    s.refresh(v)
    return _leer(v)


@router.post("/partidas/{partida_id}/versiones/{numero}/aprobar", response_model=PartidaLeer)
def aprobar_en_taller(partida_id: int, numero: int, s: Session = Depends(sesion)):
    """El cliente la aprobó por WhatsApp o en persona."""
    p = obtener(s, partida_id)
    servicio.aprobar(s, p, _version(s, partida_id, numero), por="taller")
    s.commit()
    s.refresh(p)
    return leer(s, p)


@router.get("/partidas/{partida_id}/versiones/{numero}/previa")
def previa_version(partida_id: int, numero: int, s: Session = Depends(sesion)):
    p = obtener(s, partida_id)
    _version(s, partida_id, numero)
    return _servir(servicio.carpeta_version(p, numero) / servicio.PREVIA)


@router.get("/partidas/{partida_id}/versiones/{numero}/descarga")
def descarga_version(partida_id: int, numero: int, s: Session = Depends(sesion)):
    """Archivo de produccion tal como se le mostro al cliente (la version aprobada es la que se imprime)."""
    p = obtener(s, partida_id)
    v = _version(s, partida_id, numero)
    if not v.archivo:
        raise HTTPException(404, "Archivo no disponible")
    o = s.get(Orden, p.orden_id)
    c = s.get(Cliente, o.cliente_id)
    nombre = linea(p.linea).nombre_descarga(p, dominio.folio(o.id, o.estado), c.nombre)
    nombre = Path(nombre)
    return _servir(servicio.carpeta_version(p, numero) / v.archivo, f"{nombre.stem}_v{numero}{nombre.suffix}")


# ---------- liga publica para el cliente ----------

class Publico(BaseModel):
    """Solo lo necesario para que el cliente reconozca su pedido; sin precios ni telefono."""
    cliente: str
    folio: str
    producto: str
    numero: int
    estado: EstadoVersion
    comentario: str
    respondida_en: Optional[datetime]
    ultima: bool  # es la version mas nueva que se le mando
    modelo_3d: bool = False  # hay copia ligera del modelo para girarlo
    angulos: list[str] = []  # fotos de angulos disponibles, en orden (frente, tres_cuartos, lado, arriba)


def _por_token(s: Session, token: str) -> VersionDiseno:
    v = s.exec(select(VersionDiseno).where(VersionDiseno.token == token)).first()
    if not v:
        raise HTTPException(404, "Esta liga no existe o ya no es válida.")
    if servicio.liga_vencida(v):
        raise HTTPException(410, "Esta liga ya venció. Si necesitas ver tu diseño, pídenos una nueva.")
    return v


def _publico(s: Session, v: VersionDiseno) -> Publico:
    p = obtener(s, v.partida_id)
    o = s.get(Orden, p.orden_id)
    c = s.get(Cliente, o.cliente_id)
    l = LINEAS.get(p.linea)
    prod = l.producto(p.producto) if l else None
    ultima = servicio.versiones(s, p.id)[-1].id == v.id
    carpeta = servicio.carpeta_version(p, v.numero)
    return Publico(modelo_3d=(carpeta / vista3d.MODELO).is_file(), angulos=vista3d.angulos_de(carpeta),
                   cliente=c.nombre.split()[0] if c.nombre.split() else c.nombre, folio=dominio.folio(o.id, o.estado),
                   producto=prod["nombre"] if prod else p.producto, numero=v.numero,
                   estado=EstadoVersion(v.estado), comentario=v.comentario, respondida_en=v.respondida_en,
                   ultima=ultima)


@router.get("/publico/diseno/{token}", response_model=Publico)
def ver_publico(token: str, s: Session = Depends(sesion)):
    return _publico(s, _por_token(s, token))


@router.get("/publico/diseno/{token}/previa")
def previa_publica(token: str, s: Session = Depends(sesion)):
    v = _por_token(s, token)
    return _servir(servicio.carpeta_version(obtener(s, v.partida_id), v.numero) / servicio.PREVIA)


@router.get("/publico/diseno/{token}/modelo")
def modelo_publico(token: str, s: Session = Depends(sesion)):
    """Copia ligera (simplificada y en formato propio) para la vista 3D; nunca el STL de produccion."""
    v = _por_token(s, token)
    ruta = servicio.carpeta_version(obtener(s, v.partida_id), v.numero) / vista3d.MODELO
    if not ruta.is_file():
        raise HTTPException(404, "Esta versión no tiene vista 3D")
    return Response(ruta.read_bytes(), media_type="application/octet-stream",
                    headers={"Content-Encoding": "gzip", "Cache-Control": "private, max-age=86400"})


@router.get("/publico/diseno/{token}/angulo/{n}")
def angulo_publico(token: str, n: int, s: Session = Depends(sesion)):
    v = _por_token(s, token)
    if not 1 <= n <= len(vista3d.ANGULOS):
        raise HTTPException(404, "Ángulo no encontrado")
    return _servir(servicio.carpeta_version(obtener(s, v.partida_id), v.numero) / f"angulo{n}.png")


@router.post("/publico/diseno/{token}/aprobar", response_model=Publico)
def aprobar_publico(token: str, s: Session = Depends(sesion)):
    v = _por_token(s, token)
    servicio.aprobar(s, obtener(s, v.partida_id), v, por="cliente")
    s.commit()
    s.refresh(v)
    return _publico(s, v)


@router.post("/publico/diseno/{token}/cambios", response_model=Publico)
def cambios_publico(token: str, datos: Respuesta, s: Session = Depends(sesion)):
    if not datos.comentario.strip():
        raise HTTPException(422, "Cuéntanos qué cambio quieres.")
    v = _por_token(s, token)
    servicio.pedir_cambios(s, v, datos.comentario)
    s.commit()
    s.refresh(v)
    return _publico(s, v)
