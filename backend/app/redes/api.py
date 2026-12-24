"""Rutas de Redes: publicar o programar en Facebook e Instagram, textos con IA y el asistente para contestar clientes.

Todo vive en <SILVER_DATOS>/redes/ (conexión con Meta, historial de publicaciones con sus fotos y los datos del
asistente). Va detrás del candado de sesión como el resto de la API; el sitio público (Funnel) no lo deja pasar.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session

from ..lineas import LINEAS
from ..nucleo.db import DATOS, sesion
from ..nucleo.partidas import carpeta, obtener
from ..diseno import servicio as diseno
from ..diseno import vista3d
from . import cola, ia
from . import meta as ms

CARPETA = DATOS / "redes"
CARPETA.mkdir(parents=True, exist_ok=True)
FEED = ("facebook", "instagram")
FOTO_TIPOS = (".png", ".jpg", ".jpeg", ".webp")

router = APIRouter(prefix="/api/redes", tags=["redes"])


def _cliente() -> ms.MetaClient:
    config = ms.load_meta_config()
    if not config:
        raise HTTPException(409, "Todavía no está conectado con Meta: conéctalo en Redes › Conectar con Meta.")
    return ms.MetaClient(config)


def _ext(nombre: str) -> str:
    return Path(nombre or "").suffix.lower()


def _es_video(nombre: str) -> bool:
    return _ext(nombre).lstrip(".") in ms.VIDEO_TYPES


# ---------------------------------------------------------------- conexión
_cuenta_cache: dict = {}
_candidatas: dict = {}   # páginas que devolvió el último «Conectar» (con su token), por 15 minutos
_lock = threading.Lock()


class Estado(BaseModel):
    conectado: bool
    pagina: str = ""
    instagram: str = ""
    con_instagram: bool = False
    error: str = ""
    ia: bool = False


@router.get("/estado", response_model=Estado)
def estado():
    config = ms.load_meta_config()
    if not config:
        return Estado(conectado=False, ia=ia.disponible())
    clave = (config.page_id, config.page_token[-8:])
    cache = _cuenta_cache.get(clave)
    if not cache or time.time() - cache[0] > 3600:
        try:
            cache = (time.time(), ms.MetaClient(config).check(), "")
        except ms.MetaError as exc:
            cache = (time.time(), {}, str(exc))
        _cuenta_cache.clear()
        _cuenta_cache[clave] = cache
    _, cuenta, error = cache
    return Estado(conectado=True, pagina=cuenta.get("pagina", ""), instagram=cuenta.get("instagram", ""),
                  con_instagram=bool(config.ig_user_id), error=error, ia=ia.disponible())


class Conectar(BaseModel):
    app_id: str
    app_secret: str
    token: str


class Pagina(BaseModel):
    id: str
    nombre: str
    instagram: str


@router.post("/conectar", response_model=list[Pagina])
def conectar(datos: Conectar):
    """Cambia el token del Explorador por el de cada página que administra la cuenta. Los tokens se quedan en el
    servidor; la pantalla elige la página con /conectar/guardar."""
    try:
        paginas = ms.connect(datos.app_id, datos.app_secret, datos.token)
    except ms.MetaError as exc:
        raise HTTPException(400, str(exc))
    with _lock:
        _candidatas.clear()
        _candidatas.update({p["id"]: (time.time(), p) for p in paginas})
    orden = sorted(paginas, key=lambda p: "silver" not in p["nombre"].lower())
    return [Pagina(id=p["id"], nombre=p["nombre"], instagram=p["instagram"]) for p in orden]


class Guardar(BaseModel):
    page_id: str


@router.post("/conectar/guardar", response_model=Estado)
def guardar_conexion(datos: Guardar):
    with _lock:
        guardada = _candidatas.get(datos.page_id)
        if not guardada or time.time() - guardada[0] > 900:
            raise HTTPException(409, "Vuelve a presionar «Conectar»: pasó mucho tiempo.")
        p = guardada[1]
        _candidatas.clear()
    ms.save_meta_config(p["id"], p["token"], p["ig_user_id"])
    _cuenta_cache.clear()
    return estado()


@router.delete("/conexion", status_code=204)
def desconectar():
    ms.forget_meta_config()
    _cuenta_cache.clear()


# ---------------------------------------------------------------- revisar textos
class Revisar(BaseModel):
    texto: str
    redes: list[str] = list(FEED)


class Revision(BaseModel):
    problemas: list[str]
    tiene_ligas: bool
    sin_ligas: str


@router.post("/revisar", response_model=Revision)
def revisar(datos: Revisar):
    problemas: list[str] = []
    for red in datos.redes or ["facebook"]:
        for p in ms.text_problems(datos.texto, red):
            if p not in problemas:
                problemas.append(p)
    return Revision(problemas=problemas, tiene_ligas=bool(ms.find_links(datos.texto)),
                    sin_ligas=ms.strip_links(datos.texto))


# ---------------------------------------------------------------- fotos de una partida
class FotoPartida(BaseModel):
    nombre: str      # ruta dentro de la carpeta de la partida
    etiqueta: str


def _fotos_partida(s: Session, partida_id: int) -> list[FotoPartida]:
    p = obtener(s, partida_id)
    fotos = []
    if (carpeta(p) / "previa.png").is_file():
        fotos.append(FotoPartida(nombre="previa.png", etiqueta="Vista previa"))
    numeros = [v.numero for v in diseno.versiones(s, partida_id)]
    numero = p.version_aprobada if p.version_aprobada in numeros else (numeros[-1] if numeros else None)
    if numero:
        base = diseno.carpeta_version(p, numero)
        for n, (nombre, _, _) in enumerate(vista3d.ANGULOS, 1):
            if (base / f"angulo{n}.png").is_file():
                fotos.append(FotoPartida(nombre=f"versiones/v{numero}/angulo{n}.png",
                                         etiqueta=f"v{numero} · {nombre.replace('_', ' ')}"))
    return fotos


@router.get("/partidas/{partida_id}/fotos", response_model=list[FotoPartida])
def fotos_partida(partida_id: int, s: Session = Depends(sesion)):
    """Imágenes que se pueden publicar de un producto: su vista previa y las fotos de ángulos de la versión
    aprobada (o la última enviada)."""
    return _fotos_partida(s, partida_id)


@router.get("/partidas/{partida_id}/fotos/{nombre:path}")
def foto_partida(partida_id: int, nombre: str, s: Session = Depends(sesion)):
    if nombre not in {f.nombre for f in _fotos_partida(s, partida_id)}:
        raise HTTPException(404, "Foto no encontrada")
    return FileResponse(carpeta(obtener(s, partida_id)) / nombre)


# ---------------------------------------------------------------- publicaciones
def _con_estado(post: dict) -> dict:
    """La publicación como la ve la pantalla: el estado efectivo de cada red (una programada cuya hora pasó ya
    salió) y los nombres de sus fotos para las miniaturas."""
    out = json.loads(json.dumps(post))
    for info in out["redes"].values():
        info["estado"] = cola.effective_state(info, post)
    return out


@router.get("/publicaciones")
def publicaciones():
    return [_con_estado(p) for p in reversed(cola.load_posts(CARPETA)[-50:])]


@router.get("/publicaciones/{post_id}/imagen/{nombre}")
def imagen(post_id: str, nombre: str):
    if "/" in nombre or "\\" in nombre or nombre.startswith(".") or "/" in post_id or post_id.startswith("."):
        raise HTTPException(404, "Imagen no encontrada")
    ruta = CARPETA / cola.IMAGES_DIRNAME / post_id / nombre
    if not ruta.is_file():
        raise HTTPException(404, "Imagen no encontrada")
    return FileResponse(ruta)


def _leer(archivos: Optional[list[UploadFile]]) -> list[UploadFile]:
    return [a for a in archivos or [] if a and a.filename]


@router.post("/publicaciones", status_code=201)
async def crear_publicacion(
    redes: str = Form("facebook,instagram"),
    texto_facebook: str = Form(""),
    texto_instagram: str = Form(""),
    cuando: str = Form(""),
    comentario: str = Form(""),
    historias: str = Form(""),
    partida_id: Optional[int] = Form(None),
    fotos_partida: str = Form(""),
    archivos: Optional[list[UploadFile]] = File(None),
    cuadrada: Optional[UploadFile] = File(None),
    vertical: Optional[UploadFile] = File(None),
    historia: Optional[UploadFile] = File(None),
    s: Session = Depends(sesion),
):
    """Crea la publicación y la manda: Facebook se publica o se programa en Meta; Instagram y las historias se
    publican ya o quedan pendientes para el trabajador. Fotos: `archivos` (hasta 10, carrusel, o un video que sale
    como reel), las de un producto (`partida_id` + `fotos_partida`, separadas por coma) o una `cuadrada` (va a
    Instagram) y una `vertical` (va a Facebook). La `historia` es una foto o video 9:16 sin texto."""
    client = _cliente()
    config = client.config
    feed = [r for r in redes.split(",") if r in FEED]
    if "instagram" in feed and not config.ig_user_id:
        raise HTTPException(409, "Instagram no está ligado a la página: vuelve a conectar con Meta.")
    hist = [r for r in historias.split(",") if r in cola.HISTORIAS]
    if "instagram_historia" in hist and not config.ig_user_id:
        raise HTTPException(409, "Instagram no está ligado a la página: vuelve a conectar con Meta.")
    if historia is None or not historia.filename:
        hist = []
    if not feed and not hist:
        raise HTTPException(422, "Elige al menos una red (o sube la historia).")

    textos = {r: (texto_facebook if r == "facebook" else texto_instagram or texto_facebook) for r in feed}
    problemas = [p for r, t in textos.items() for p in ms.text_problems(t, r)]
    if problemas:
        raise HTTPException(422, problemas[0])

    when = None
    if cuando.strip():
        try:
            when = datetime.fromisoformat(cuando.strip().replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(422, "Fecha de programación inválida.")
        if when.tzinfo is None:
            raise HTTPException(422, "La fecha de programación necesita zona horaria.")
        if motivo := ms.check_schedule(when):
            raise HTTPException(422, motivo)

    subidas = _leer(archivos)
    videos = [a for a in subidas if _es_video(a.filename)]
    fotos = [a for a in subidas if a not in videos]
    if any(_ext(a.filename) not in FOTO_TIPOS for a in fotos):
        raise HTTPException(422, "Sube fotos PNG, JPG o WEBP, o un video MP4/MOV.")
    nombres_partida = [n for n in fotos_partida.split(",") if n]
    origen = None
    rutas_partida: list[Path] = []
    if partida_id is not None:
        p = obtener(s, partida_id)
        validas = {f.nombre for f in _fotos_partida(s, partida_id)}
        if any(n not in validas for n in nombres_partida):
            raise HTTPException(422, "Una de las fotos del producto ya no existe.")
        rutas_partida = [carpeta(p) / n for n in nombres_partida]
        from ..ventas.servicio import datos_de_orden_para_partida
        origen = {"partida_id": partida_id, "folio": datos_de_orden_para_partida(s, p)["folio"]}

    if videos and (len(videos) > 1 or fotos or rutas_partida):
        raise HTTPException(422, "Con video se sube uno solo, sin fotos.")
    if len(fotos) + len(rutas_partida) > ms.MAX_IMAGES:
        raise HTTPException(422, f"Máximo {ms.MAX_IMAGES} fotos por publicación.")
    por_formato = {k: v for k, v in (("cuadrada", cuadrada), ("vertical", vertical)) if v and v.filename}
    if por_formato and (fotos or videos or rutas_partida):
        raise HTTPException(422, "Usa una cuadrada y una vertical, o fotos normales, no las dos cosas.")
    hay_medio = bool(fotos or videos or rutas_partida or por_formato)
    if "instagram" in feed and not hay_medio:
        raise HTTPException(422, "Instagram necesita una foto o un video.")
    if feed and not hay_medio and not any(t.strip() for t in textos.values()):
        raise HTTPException(422, "Escribe un texto o agrega fotos.")

    images_by_red: dict[str, list[bytes]] = {}
    videos_by_red: dict[str, tuple[bytes, str]] = {}
    try:
        images = [ms.prepare_image(r.read_bytes()) for r in rutas_partida]
        images += [ms.prepare_image(await a.read()) for a in fotos]
        if videos:
            v = (await videos[0].read(), _ext(videos[0].filename).lstrip("."))
            videos_by_red = {r: v for r in feed}
        elif por_formato:
            datos = {k: await v.read() for k, v in por_formato.items()}
            elegida = {"instagram": datos.get("cuadrada") or datos.get("vertical"),
                       "facebook": datos.get("vertical") or datos.get("cuadrada")}
            images_by_red = {r: [ms.prepare_image(elegida[r])] for r in feed}
        if hist:
            contenido = await historia.read()
            if _es_video(historia.filename):
                hv = (contenido, _ext(historia.filename).lstrip("."))
                videos_by_red.update({r: hv for r in hist})
            else:
                images_by_red.update({r: [ms.prepare_image(contenido, "story")] for r in hist})
    except Exception as exc:  # noqa: BLE001 - foto dañada o formato raro
        raise HTTPException(422, f"No se pudo leer una de las fotos: {exc}")

    comentario = comentario.strip()
    if comentario and "facebook" in textos:
        textos["facebook"] = ms.with_comment_hint(textos["facebook"])
    post = cola.create_post(CARPETA, textos, images, when, images_by_red, videos_by_red,
                            comentario if "facebook" in textos else "", origen)
    for red in feed + hist:
        cola.send(CARPETA, post, red, client)
    guardado = next(p for p in cola.load_posts(CARPETA) if p["id"] == post["id"])
    return _con_estado(guardado)


def _post(post_id: str) -> dict:
    post = next((p for p in cola.load_posts(CARPETA) if p["id"] == post_id), None)
    if not post:
        raise HTTPException(404, "Publicación no encontrada")
    return post


@router.post("/publicaciones/{post_id}/{red}/cancelar")
def cancelar(post_id: str, red: str):
    post = _post(post_id)
    if red not in post["redes"]:
        raise HTTPException(404, "Esa red no está en la publicación")
    if cola.effective_state(post["redes"][red], post) not in ("pendiente", "programada", "por mandar"):
        raise HTTPException(409, "Ya salió: bórrala desde Facebook o Instagram.")
    config = ms.load_meta_config()
    try:
        cola.cancel(CARPETA, post_id, red, ms.MetaClient(config) if config else None)
    except ms.MetaError as exc:
        raise HTTPException(400, str(exc))
    return _con_estado(_post(post_id))


@router.post("/publicaciones/{post_id}/{red}/reintentar")
def reintentar(post_id: str, red: str):
    post = _post(post_id)
    if red not in post["redes"]:
        raise HTTPException(404, "Esa red no está en la publicación")
    if post["redes"][red].get("estado") not in ("error", "publicando"):
        raise HTTPException(409, "Solo se reintenta una publicación con error.")
    cola.send(CARPETA, post, red, _cliente())
    return _con_estado(_post(post_id))


@router.delete("/publicaciones/{post_id}", status_code=204)
def quitar(post_id: str):
    post = _post(post_id)
    if any(cola.effective_state(i, post) in ("pendiente", "programada", "publicando") for i in post["redes"].values()):
        raise HTTPException(409, "Cancela primero lo que sigue programado.")
    cola.delete_post(CARPETA, post_id)


# ---------------------------------------------------------------- textos con IA
def _lineas_con_precios() -> list[dict]:
    return [{"id": l.id, "nombre": l.nombre,
             "productos": [{"nombre": p["nombre"], "precio": float(p.get("precio") or 0)} for p in l.productos]}
            for l in LINEAS.values()]


async def _fotos(subidas: Optional[list[UploadFile]]) -> list[bytes]:
    return [await a.read() for a in _leer(subidas)[:ia.MAX_FOTOS]]


@router.post("/textos")
async def textos(idea: str = Form(""), linea: str = Form(""), indicaciones: str = Form(""),
                 fotos: Optional[list[UploadFile]] = File(None)):
    """{'facebook', 'instagram'} redactados por Claude; sin ANTHROPIC_API_KEY, {'pedido'} para pegar en Claude."""
    l = next((x for x in _lineas_con_precios() if x["id"] == linea), None)
    nombre, productos = (l["nombre"], l["productos"]) if l else ("", None)
    datos = await _fotos(fotos)
    if not ia.disponible():
        return {"pedido": ia.pedido_post_para_chat(idea, nombre, productos, indicaciones, len(datos))}
    try:
        return ia.redactar_post(idea, nombre, productos, indicaciones, datos)
    except ia.IAError as exc:
        raise HTTPException(502, str(exc))


class DatosAsistente(BaseModel):
    datos: str


@router.get("/asistente", response_model=DatosAsistente)
def ver_datos():
    return DatosAsistente(datos=ia.load_datos(CARPETA))


@router.put("/asistente", response_model=DatosAsistente)
def guardar_datos(d: DatosAsistente):
    if not d.datos.strip():
        raise HTTPException(422, "Escribe los datos del taller.")
    ia.save_datos(CARPETA, d.datos)
    return DatosAsistente(datos=ia.load_datos(CARPETA))


@router.post("/asistente/responder")
async def responder(conversacion: str = Form(""), indicaciones: str = Form(""),
                    fotos: Optional[list[UploadFile]] = File(None)):
    """Respuesta para el cliente redactada por Claude; sin ANTHROPIC_API_KEY, {'pedido'} para pegar en Claude."""
    contexto = ia.armar_contexto(ia.load_datos(CARPETA), _lineas_con_precios())
    datos = await _fotos(fotos)
    if not ia.disponible():
        return {"pedido": ia.pedido_respuesta_para_chat(contexto, conversacion, indicaciones, len(datos))}
    try:
        return ia.responder(contexto, conversacion, datos, indicaciones)
    except ia.IAError as exc:
        raise HTTPException(502 if conversacion.strip() or datos else 422, str(exc))


def iniciar_trabajador() -> None:
    cola.start_worker(CARPETA)

