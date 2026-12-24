"""Publicar y programar posts en la página de Facebook y la cuenta de Instagram de Silver (Graph API de Meta).

Portado de CutterIA (services/meta_social.py). Solo publica: nada de anuncios ni mensajes. La app de Meta es del
taller y quien la usa es admin de la página, así que no necesita revisión de Meta (modo desarrollo).

Credenciales: las guarda la pantalla «Redes › Conectar con Meta» en <SILVER_DATOS>/redes/meta.json (nunca en el
repositorio). Si existen, las variables de entorno mandan sobre el archivo:
  META_PAGE_ID         -> id de la página de Facebook
  META_PAGE_TOKEN      -> token de la página (sale de un token de usuario de larga duración: no caduca)
  META_IG_USER_ID      -> id de la cuenta de Instagram profesional ligada a la página (opcional)
  META_GRAPH_VERSION   -> opcional, versión de la Graph API (por omisión DEFAULT_VERSION)

Facebook se programa en Meta mismo (sale aunque el servidor esté apagado). La API no deja programar en Instagram:
esas publicaciones las guarda Silver y las publica a su hora (app/redes/cola.py, trabajador en segundo plano).
"""

from __future__ import annotations

import io
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

GRAPH_URL = "https://graph.facebook.com"
RUPLOAD_URL = "https://rupload.facebook.com"
VIDEO_TYPES = ("mp4", "mov")
DEFAULT_VERSION = "v24.0"
MAX_IMAGES = 10                 # carrusel de Instagram; en Facebook se usa el mismo tope
IG_MAX_CAPTION = 2200
IG_MAX_HASHTAGS = 30
IG_MAX_SIDE = 1440
IG_MIN_RATIO = 4 / 5            # Instagram acepta de 4:5 (vertical) a 1.91:1 (horizontal)
IG_MAX_RATIO = 1.91
FB_MIN_SCHEDULE = timedelta(minutes=10)    # Meta pide programar entre 10 minutos y 30 días adelante
FB_MAX_SCHEDULE = timedelta(days=29)
PERMISOS = ("pages_show_list", "pages_read_engagement", "pages_manage_posts", "pages_manage_engagement",
            "business_management",
            "instagram_basic", "instagram_content_publish")


class MetaError(RuntimeError):
    """Error para mostrar tal cual en la página."""


@dataclass(frozen=True)
class MetaConfig:
    page_id: str
    page_token: str
    ig_user_id: str = ""
    version: str = DEFAULT_VERSION


def _archivo() -> Path:
    from ..nucleo.db import DATOS
    return DATOS / "redes" / "meta.json"


def _guardado() -> dict:
    try:
        data = json.loads(_archivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_meta_config() -> MetaConfig | None:
    """La conexión guardada (variables de entorno primero, luego <SILVER_DATOS>/redes/meta.json)."""
    g = _guardado()
    page_id = os.environ.get("META_PAGE_ID", "").strip() or str(g.get("page_id") or "")
    token = os.environ.get("META_PAGE_TOKEN", "").strip() or str(g.get("page_token") or "")
    if not page_id or not token:
        return None
    ig = os.environ.get("META_IG_USER_ID", "").strip() or str(g.get("ig_user_id") or "")
    return MetaConfig(page_id, token, ig, os.environ.get("META_GRAPH_VERSION", "").strip() or DEFAULT_VERSION)


def save_meta_config(page_id: str, page_token: str, ig_user_id: str = "") -> None:
    ruta = _archivo()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps({"page_id": page_id, "page_token": page_token, "ig_user_id": ig_user_id}),
                   encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(ruta)


def forget_meta_config() -> None:
    _archivo().unlink(missing_ok=True)


# ------------------------------------------------------------------ textos

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_LINK = re.compile(
    r"(https?://\S+|www\.\S+|\b[\w-]+(\.[\w-]+)*\.(com|mx|net|org|shop|store|site|online|link|ly|co|me|app)"
    r"(\.mx)?\b(/\S*)?)", re.IGNORECASE)


def find_links(text: str) -> list[str]:
    """Ligas o dominios en el texto (los correos no cuentan). Regla del taller: nada de ligas en el texto de redes
    (Facebook e Instagram les bajan el alcance); invita a escribir por mensaje o WhatsApp."""
    sin_correos = _EMAIL.sub(" ", text or "")
    return [m.group(0).rstrip(".,;:!?)»\"'") for m in _LINK.finditer(sin_correos)]


def strip_links(text: str) -> str:
    """Quita las ligas y deja el texto limpio (sin renglones con solo una raya o espacios dobles)."""
    correos = {}

    def guardar(m):
        correos[f"\0{len(correos)}\0"] = m.group(0)
        return f"\0{len(correos) - 1}\0"

    out = _EMAIL.sub(guardar, text or "")
    out = _LINK.sub("", out)
    for marca, correo in correos.items():
        out = out.replace(marca, correo)
    lines = []
    for line in out.splitlines():
        line = re.sub(r"[ \t]{2,}", " ", line).rstrip()
        line = re.sub(r"\s*[—–-]\s*$", "", line)
        line = re.sub(r"\b(en|aquí|aqui|visita|entra a|pide el tuyo en)\s*:?\s*$", "", line, flags=re.I).rstrip()
        lines.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


COMMENT_HINT = "👇 Liga en el primer comentario"


def with_comment_hint(text: str) -> str:
    """Al texto de Facebook le agrega al final «👇 Liga en el primer comentario» (si no lo trae ya), para que la
    gente busque el comentario con la liga aunque no esté fijado."""
    text = (text or "").rstrip()
    if "primer comentario" in text.lower():
        return text
    return f"{text}\n\n{COMMENT_HINT}" if text else COMMENT_HINT


def text_problems(text: str, red: str) -> list[str]:
    problemas = []
    if links := find_links(text):
        problemas.append("Tiene ligas o dominios (" + ", ".join(dict.fromkeys(links))
                         + "). Invita a escribir por mensaje o WhatsApp, o usa «liga en la bio».")
    if red == "instagram":
        if len(text) > IG_MAX_CAPTION:
            problemas.append(f"Instagram acepta hasta {IG_MAX_CAPTION:,} caracteres (lleva {len(text):,}).")
        if (n := len(re.findall(r"#\w+", text))) > IG_MAX_HASHTAGS:
            problemas.append(f"Instagram acepta hasta {IG_MAX_HASHTAGS} hashtags (lleva {n}).")
    return problemas


# ------------------------------------------------------------------ imágenes

STORY_RATIO = 9 / 16
STORY_SIZE = (1080, 1920)


def image_format(data: bytes) -> str:
    """'cuadrada', 'vertical' (4:5), 'historia' (9:16) u 'horizontal', según la proporción de la imagen."""
    from PIL import Image

    w, h = Image.open(io.BytesIO(data)).size
    ratio = w / h
    if ratio <= 0.66:
        return "historia"
    if ratio < 0.92:
        return "vertical"
    if ratio <= 1.08:
        return "cuadrada"
    return "horizontal"


def prepare_image(data: bytes, kind: str = "feed") -> bytes:
    """JPEG listo para las dos redes: sin transparencia (fondo blanco), proporción que Instagram acepta (se rellena
    con blanco, no se recorta) y lado mayor de 1440 px como máximo. Con kind='story' la proporción es 9:16 y el
    tamaño máximo 1080×1920."""
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        fondo = Image.new("RGB", img.size, "white")
        fondo.paste(img, mask=img.getchannel("A"))
        img = fondo
    else:
        img = img.convert("RGB")
    w, h = img.size
    ratio = w / h
    if kind == "story":
        new_w, new_h = (w, round(w / STORY_RATIO)) if ratio > STORY_RATIO else (round(h * STORY_RATIO), h)
    elif ratio < IG_MIN_RATIO:
        new_w, new_h = round(h * IG_MIN_RATIO), h
    elif ratio > IG_MAX_RATIO:
        new_w, new_h = w, round(w / IG_MAX_RATIO)
    else:
        new_w, new_h = w, h
    if (new_w, new_h) != (w, h):
        lienzo = Image.new("RGB", (new_w, new_h), "white")
        lienzo.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
        img = lienzo
    img.thumbnail(STORY_SIZE if kind == "story" else (IG_MAX_SIDE, IG_MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


# ------------------------------------------------------------------ fechas

def check_schedule(when: datetime, now: datetime | None = None) -> str:
    """'' si la hora sirve para programar; si no, el motivo."""
    now = now or datetime.now(timezone.utc)
    if when - now < FB_MIN_SCHEDULE:
        return "Programa con al menos 10 minutos de anticipación (o publica ahora)."
    if when - now > FB_MAX_SCHEDULE:
        return "Facebook deja programar hasta 29 días adelante."
    return ""


# ------------------------------------------------------------------ cliente

class MetaClient:
    def __init__(self, config: MetaConfig, session: requests.Session | None = None, sleep=time.sleep):
        self.config = config
        self.session = session or requests.Session()
        self.sleep = sleep

    def _rupload(self, url: str, video: bytes) -> dict:
        """Sube el video completo a la URL de carga de Meta (subida «resumable» de un solo pedazo)."""
        headers = {"Authorization": f"OAuth {self.config.page_token}", "offset": "0", "file_size": str(len(video))}
        try:
            resp = self.session.request("POST", url, data=video, headers=headers, timeout=600)
        except requests.RequestException as exc:
            raise MetaError(f"No se pudo subir el video ({exc.__class__.__name__}).") from exc
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400 or "error" in body or body.get("success") is False:
            err = body.get("error") or {}
            raise MetaError(_error_message(err if isinstance(err, dict) else {"message": str(err)}, resp.status_code))
        return body

    def _url(self, path: str) -> str:
        return f"{GRAPH_URL}/{self.config.version}/{path.lstrip('/')}"

    def _call(self, method: str, path: str, *, params=None, data=None, files=None, token: str | None = None) -> dict:
        params = dict(params or {})
        params["access_token"] = token or self.config.page_token
        try:
            resp = self.session.request(method, self._url(path), params=params if method == "GET" else None,
                                        data=None if method == "GET" else {**params, **(data or {})},
                                        files=files, timeout=120)
        except requests.RequestException as exc:
            raise MetaError(f"No hubo conexión con Meta ({exc.__class__.__name__}).") from exc
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400 or "error" in body:
            raise MetaError(_error_message(body.get("error") or {}, resp.status_code))
        return body

    # -- conexión
    def check(self) -> dict:
        """{'pagina': nombre, 'instagram': @usuario o ''}. Lanza MetaError si el token o el id no sirven."""
        page = self._call("GET", self.config.page_id,
                          params={"fields": "name,instagram_business_account{id,username}"})
        ig = page.get("instagram_business_account") or {}
        return {"pagina": page.get("name", ""), "instagram": ig.get("username", ""), "ig_user_id": ig.get("id", "")}

    # -- Facebook
    def _upload_photo(self, image: bytes, *, caption: str = "", published: bool, temporary: bool = False,
                      scheduled: int | None = None) -> dict:
        data = {"published": "true" if published else "false"}
        if caption:
            data["caption"] = caption
        if temporary:
            data["temporary"] = "true"
        if scheduled:
            data["scheduled_publish_time"] = str(scheduled)
        return self._call("POST", f"{self.config.page_id}/photos", data=data,
                          files={"source": ("foto.jpg", image, "image/jpeg")})

    def publish_facebook(self, text: str, images: list[bytes], when: datetime | None = None) -> dict:
        """Publica (o programa, con when) en la página. {'id': id del post, 'url': liga}."""
        if not text.strip() and not images:
            raise MetaError("Escribe un texto o agrega al menos una foto.")
        if len(images) > MAX_IMAGES:
            raise MetaError(f"Máximo {MAX_IMAGES} fotos por publicación.")
        scheduled = int(when.timestamp()) if when else None
        sched = {"published": "false", "scheduled_publish_time": str(scheduled)} if scheduled else {}
        if len(images) == 1:
            body = self._upload_photo(images[0], caption=text, published=not scheduled, scheduled=scheduled)
            post_id = body.get("post_id") or body.get("id")
        else:
            data = {"message": text, **sched}
            for i, image in enumerate(images):
                photo = self._upload_photo(image, published=False, temporary=bool(scheduled))
                data[f"attached_media[{i}]"] = json.dumps({"media_fbid": photo["id"]})
            post_id = self._call("POST", f"{self.config.page_id}/feed", data=data)["id"]
        return {"id": post_id, "url": f"https://www.facebook.com/{post_id}"}

    def delete(self, object_id: str) -> None:
        self._call("DELETE", object_id)

    def comment(self, object_id: str, text: str) -> str:
        """Comenta como la página en su publicación (post, foto o reel). Devuelve el id del comentario. Meta no deja
        fijarlo por la API: eso se hace con un toque en Facebook."""
        return self._call("POST", f"{object_id}/comments", data={"message": text})["id"]

    # -- Instagram
    def _hosted_url(self, image: bytes) -> tuple[str, str]:
        """Instagram solo acepta fotos por URL pública: se suben a la página como foto sin publicar (no se ve en
        la página) y se usa su URL de Meta. Devuelve (url, id de la foto) para borrarla al terminar."""
        photo_id = self._upload_photo(image, published=False)["id"]
        info = self._call("GET", photo_id, params={"fields": "images"})
        best = max(info.get("images") or [{}], key=lambda x: x.get("width", 0))
        if not best.get("source"):
            raise MetaError("Meta no devolvió la URL de la foto para Instagram.")
        return best["source"], photo_id

    def _wait_ready(self, container_id: str, tries: int = 30, pause: float = 2.0, what: str = "las fotos") -> None:
        for _ in range(tries):
            status = self._call("GET", container_id, params={"fields": "status_code,status"})
            code = status.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise MetaError(f"Instagram no aceptó la foto: {status.get('status') or code}.")
            self.sleep(pause)
        raise MetaError(f"Instagram tardó demasiado en procesar {what}; intenta otra vez.")

    # -- video
    def _instagram_video(self, video: bytes, media_type: str, caption: str = "") -> dict:
        ig = self.config.ig_user_id
        if not ig:
            raise MetaError("Falta la cuenta de Instagram: conecta de nuevo en «Conectar con Meta».")
        data = {"media_type": media_type, "upload_type": "resumable"}
        if caption:
            data["caption"] = caption
        container = self._call("POST", f"{ig}/media", data=data)["id"]
        self._rupload(f"{RUPLOAD_URL}/ig-api-upload/{self.config.version}/{container}", video)
        self._wait_ready(container, tries=120, pause=5.0, what="el video")
        media_id = self._call("POST", f"{ig}/media_publish", data={"creation_id": container})["id"]
        return media_id

    def publish_instagram_reel(self, text: str, video: bytes) -> dict:
        """Publica un video como reel de Instagram (también sale en el feed)."""
        media_id = self._instagram_video(video, "REELS", text)
        try:
            url = self._call("GET", media_id, params={"fields": "permalink"}).get("permalink", "")
        except MetaError:
            url = ""
        return {"id": media_id, "url": url or "https://www.instagram.com/"}

    def publish_instagram_video_story(self, video: bytes) -> dict:
        return {"id": self._instagram_video(video, "STORIES"), "url": "https://www.instagram.com/stories/"}

    def publish_facebook_reel(self, text: str, video: bytes, when: datetime | None = None) -> dict:
        """Publica (o programa, con when) un reel en la página de Facebook."""
        page = self.config.page_id
        video_id = self._call("POST", f"{page}/video_reels", data={"upload_phase": "start"})["video_id"]
        self._rupload(f"{RUPLOAD_URL}/video-upload/{self.config.version}/{video_id}", video)
        data = {"upload_phase": "finish", "video_id": video_id, "description": text}
        if when:
            data.update(video_state="SCHEDULED", scheduled_publish_time=str(int(when.timestamp())))
        else:
            data["video_state"] = "PUBLISHED"
        self._call("POST", f"{page}/video_reels", data=data)
        return {"id": video_id, "url": f"https://www.facebook.com/reel/{video_id}"}

    def publish_facebook_video_story(self, video: bytes) -> dict:
        page = self.config.page_id
        start = self._call("POST", f"{page}/video_stories", data={"upload_phase": "start"})
        video_id = start["video_id"]
        self._rupload(start.get("upload_url") or f"{RUPLOAD_URL}/video-upload/{self.config.version}/{video_id}",
                      video)
        body = self._call("POST", f"{page}/video_stories", data={"upload_phase": "finish", "video_id": video_id})
        return {"id": body.get("post_id") or video_id, "url": "https://www.facebook.com/stories/"}

    def publish_instagram_story(self, image: bytes) -> dict:
        """Sube una historia a Instagram (sin texto: las historias no llevan descripción)."""
        ig = self.config.ig_user_id
        if not ig:
            raise MetaError("Falta la cuenta de Instagram: conecta de nuevo en «Conectar con Meta».")
        url, photo_id = self._hosted_url(image)
        try:
            container = self._call("POST", f"{ig}/media", data={"image_url": url, "media_type": "STORIES"})["id"]
            self._wait_ready(container)
            media_id = self._call("POST", f"{ig}/media_publish", data={"creation_id": container})["id"]
        finally:
            try:
                self.delete(photo_id)
            except MetaError:
                pass
        return {"id": media_id, "url": "https://www.instagram.com/stories/"}

    def publish_facebook_story(self, image: bytes) -> dict:
        """Sube una historia de foto a la página de Facebook."""
        photo_id = self._upload_photo(image, published=False)["id"]
        body = self._call("POST", f"{self.config.page_id}/photo_stories", data={"photo_id": photo_id})
        post_id = body.get("post_id") or photo_id
        return {"id": post_id, "url": "https://www.facebook.com/stories/"}

    def publish_instagram(self, text: str, images: list[bytes]) -> dict:
        """Publica ya en Instagram (una foto o carrusel). {'id': id del post, 'url': permalink}."""
        ig = self.config.ig_user_id
        if not ig:
            raise MetaError("Falta la cuenta de Instagram: conecta de nuevo en «Conectar con Meta».")
        if not images:
            raise MetaError("Instagram necesita al menos una foto.")
        if len(images) > MAX_IMAGES:
            raise MetaError(f"Máximo {MAX_IMAGES} fotos por publicación.")
        hosted = [self._hosted_url(image) for image in images]
        try:
            if len(hosted) == 1:
                container = self._call("POST", f"{ig}/media", data={"image_url": hosted[0][0], "caption": text})["id"]
            else:
                children = [self._call("POST", f"{ig}/media", data={"image_url": url, "is_carousel_item": "true"})["id"]
                            for url, _ in hosted]
                for child in children:
                    self._wait_ready(child)
                container = self._call("POST", f"{ig}/media", data={
                    "media_type": "CAROUSEL", "children": ",".join(children), "caption": text})["id"]
            self._wait_ready(container)
            media_id = self._call("POST", f"{ig}/media_publish", data={"creation_id": container})["id"]
        finally:
            for _, photo_id in hosted:           # Instagram ya copió la foto: la de la página sobra
                try:
                    self.delete(photo_id)
                except MetaError:
                    pass
        try:
            url = self._call("GET", media_id, params={"fields": "permalink"}).get("permalink", "")
        except MetaError:
            url = ""
        return {"id": media_id, "url": url or "https://www.instagram.com/"}


def _error_message(error: dict, status: int) -> str:
    code = error.get("code")
    text = error.get("error_user_msg") or error.get("message") or f"error {status}"
    if code == 100 and "(accounts)" in text:
        return ("Ese token es de página o de app, no de usuario. En el Explorador de la Graph API, en «Usuario o "
                "página», elige «Obtener token de acceso de usuario», vuelve a presionar «Generate Access Token» "
                "y pega el token nuevo.")
    if code == 190:
        return "El token de Meta ya no sirve (caducó o se cambió la contraseña). Vuelve a «Conectar con Meta»."
    if code in (10, 200) or (isinstance(code, int) and 200 <= code < 300):
        return f"Al token le falta un permiso ({text}). Vuelve a conectar marcando todos los permisos de la guía."
    if code in (4, 17, 32, 613):
        return "Meta pide esperar un poco (demasiadas llamadas). Intenta en unos minutos."
    if code == 9004 or "media" in text.lower() and "download" in text.lower():
        return "Instagram no pudo descargar la foto; intenta otra vez."
    return f"Meta respondió: {text}"


# ------------------------------------------------------------------ conectar

def connect(app_id: str, app_secret: str, user_token: str, version: str = DEFAULT_VERSION,
            session: requests.Session | None = None) -> list[dict]:
    """Del token corto del Explorador de la Graph API saca el de larga duración y, con él, el token de cada página
    que administras (no caduca). Devuelve [{'id', 'nombre', 'token', 'ig_user_id', 'instagram'}]."""
    session = session or requests.Session()
    base = f"{GRAPH_URL}/{version}"

    def get(path, params):
        try:
            resp = session.get(f"{base}/{path}", params=params, timeout=60)
            body = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise MetaError("No hubo conexión con Meta.") from exc
        if resp.status_code >= 400 or "error" in body:
            raise MetaError(_error_message(body.get("error") or {}, resp.status_code))
        return body

    long_token = get("oauth/access_token", {
        "grant_type": "fb_exchange_token", "client_id": app_id.strip(), "client_secret": app_secret.strip(),
        "fb_exchange_token": user_token.strip()})["access_token"]
    pages = get("me/accounts", {"fields": "id,name,access_token,instagram_business_account{id,username}",
                                "access_token": long_token, "limit": 100}).get("data", [])
    if not pages:
        raise MetaError("Ese token no ve ninguna página. En el Explorador, al darle «Generate Access Token», "
                        "elige la página de Silver y su cuenta de Instagram.")
    return [{"id": p["id"], "nombre": p.get("name", ""), "token": p["access_token"],
             "ig_user_id": (p.get("instagram_business_account") or {}).get("id", ""),
             "instagram": (p.get("instagram_business_account") or {}).get("username", "")} for p in pages]
