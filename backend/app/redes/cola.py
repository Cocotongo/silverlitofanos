"""Historial y cola de publicaciones en Facebook e Instagram (<SILVER_DATOS>/redes/publicaciones.json).

Portado de CutterIA (services/social_queue.py). Cada publicación guarda sus fotos (ya en JPEG) en
<SILVER_DATOS>/redes/publicaciones/<id>/ y el estado de cada red:
  pendiente  -> programada en Silver (Instagram e historias): la manda el trabajador a su hora
  programada -> programada en Meta (Facebook): sale aunque el servidor esté apagado
  publicando -> se está mandando (si se queda así, algo se cortó: se puede reintentar)
  publicada, error, cancelada
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import meta as ms

QUEUE_FILENAME = "publicaciones.json"
IMAGES_DIRNAME = "publicaciones"
REDES = ("facebook", "instagram", "facebook_historia", "instagram_historia")
HISTORIAS = ("facebook_historia", "instagram_historia")
_lock = threading.RLock()


def _path(catalog_dir: Path) -> Path:
    return Path(catalog_dir) / QUEUE_FILENAME


def load_posts(catalog_dir: Path) -> list[dict]:
    try:
        data = json.loads(_path(catalog_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_posts(catalog_dir: Path, posts: list[dict]) -> None:
    path = _path(catalog_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _update(catalog_dir: Path, key: str, red: str, /, **fields) -> dict | None:
    with _lock:
        posts = load_posts(catalog_dir)
        post = next((p for p in posts if p["id"] == key), None)
        if post:
            post["redes"][red].update(fields)
            save_posts(catalog_dir, posts)
        return post


def _now() -> datetime:
    return datetime.now(timezone.utc)


def images_of(catalog_dir: Path, post: dict, red: str | None = None) -> list[bytes]:
    """Fotos de la publicación; si esa red tiene las suyas (una imagen por formato), esas."""
    folder = Path(catalog_dir) / IMAGES_DIRNAME / post["id"]
    names = (post["redes"].get(red) or {}).get("imagenes") if red else None
    return [(folder / name).read_bytes() for name in (names if names is not None else post.get("imagenes", []))]


def video_of(catalog_dir: Path, post: dict, red: str) -> bytes | None:
    name = (post["redes"].get(red) or {}).get("video")
    return (Path(catalog_dir) / IMAGES_DIRNAME / post["id"] / name).read_bytes() if name else None


def create_post(catalog_dir: Path, textos: dict[str, str], images: list[bytes], when: datetime | None,
                images_by_red: dict[str, list[bytes]] | None = None,
                videos_by_red: dict[str, tuple[bytes, str]] | None = None, comentario: str = "",
                origen: dict | None = None) -> dict:
    """Guarda la publicación (fotos ya preparadas) con sus redes en «por mandar». textos: {red: texto}.
    images_by_red: fotos propias de una red (p. ej. la cuadrada para Instagram y la vertical para Facebook); las
    historias van como redes «facebook_historia» / «instagram_historia» con su imagen 9:16."""
    with _lock:
        posts = load_posts(catalog_dir)
        post_id = _now().strftime("%Y%m%d-%H%M%S")
        while any(p["id"] == post_id for p in posts):
            post_id += "b"
        folder = Path(catalog_dir) / IMAGES_DIRNAME / post_id
        folder.mkdir(parents=True, exist_ok=True)
        names = []
        for i, image in enumerate(images, 1):
            name = f"{i:02d}.jpg"
            (folder / name).write_bytes(image)
            names.append(name)
        redes = {red: {"texto": texto, "estado": "por mandar"} for red, texto in textos.items()}
        for red, imgs in (images_by_red or {}).items():
            redes.setdefault(red, {"texto": "", "estado": "por mandar"})["imagenes"] = []
            for i, image in enumerate(imgs, 1):
                name = f"{red}_{i:02d}.jpg"
                (folder / name).write_bytes(image)
                redes[red]["imagenes"].append(name)
        saved_videos: dict[int, str] = {}
        for red, (video, ext) in (videos_by_red or {}).items():
            name = saved_videos.get(id(video))
            if not name:                       # el mismo video para varias redes se guarda una vez
                name = f"video_{len(saved_videos) + 1}.{ext}"
                (folder / name).write_bytes(video)
                saved_videos[id(video)] = name
            redes.setdefault(red, {"texto": "", "estado": "por mandar"})["video"] = name
        if comentario.strip() and "facebook" in redes:
            redes["facebook"].update(comentario=comentario.strip(), comentario_estado="pendiente")
        post = {
            "id": post_id, "creada": _now().isoformat(timespec="seconds"),
            "cuando": when.astimezone(timezone.utc).isoformat(timespec="seconds") if when else None,
            "imagenes": names,
            "redes": redes,
        }
        if origen:                             # p. ej. {"partida_id": 12, "folio": "OV-0012"}
            post["origen"] = origen
        posts.append(post)
        save_posts(catalog_dir, posts)
        return post


def send(catalog_dir: Path, post: dict, red: str, client: ms.MetaClient, now: datetime | None = None) -> dict:
    """Manda una red de la publicación: Facebook se publica o se programa en Meta; Instagram y las historias (la
    API no deja programarlas) se publican si ya es hora (o no tienen hora) y si no, quedan pendientes en Silver.
    Devuelve el estado guardado de esa red."""
    now = now or _now()
    when = datetime.fromisoformat(post["cuando"]) if post.get("cuando") else None
    info = post["redes"][red]
    if red != "facebook" and when and when > now:
        return _update(catalog_dir, post["id"], red, estado="pendiente", error="")["redes"][red]
    _update(catalog_dir, post["id"], red, estado="publicando", error="")
    try:
        images = images_of(catalog_dir, post, red)
        video = video_of(catalog_dir, post, red)
        if video is not None:
            scheduled = when if red == "facebook" and when and when > now else None
            if red == "facebook":
                result = client.publish_facebook_reel(info["texto"], video, scheduled)
            elif red == "instagram":
                result = client.publish_instagram_reel(info["texto"], video)
            elif red == "facebook_historia":
                result = client.publish_facebook_video_story(video)
            else:
                result = client.publish_instagram_video_story(video)
            estado = "programada" if scheduled else "publicada"
        elif red in HISTORIAS:
            if not images:
                raise ms.MetaError("Falta la imagen de la historia.")
            publish = client.publish_facebook_story if red == "facebook_historia" else client.publish_instagram_story
            result = publish(images[0])
            estado = "publicada"
        elif red == "facebook":
            scheduled = when if when and when > now else None
            result = client.publish_facebook(info["texto"], images, scheduled)
            estado = "programada" if scheduled else "publicada"
        else:
            result = client.publish_instagram(info["texto"], images)
            estado = "publicada"
    except (ms.MetaError, OSError) as exc:
        return _update(catalog_dir, post["id"], red, estado="error", error=str(exc))["redes"][red]
    saved = _update(catalog_dir, post["id"], red, estado=estado, post_id=result["id"], url=result["url"],
                    publicada=now.isoformat(timespec="seconds") if estado == "publicada" else "")
    if red == "facebook" and estado == "publicada" and info.get("comentario_estado") == "pendiente":
        saved = comment(catalog_dir, saved, client)
    return saved["redes"][red]


COMMENT_TRIES = 15   # uno por minuto: le da tiempo a Meta de terminar un reel


def comment(catalog_dir: Path, post: dict, client: ms.MetaClient) -> dict:
    """Pone el comentario con liga en la publicación de Facebook ya publicada. Si Meta todavía no la deja comentar
    (un reel que se sigue procesando), queda pendiente y el trabajador lo reintenta."""
    info = post["redes"]["facebook"]
    intentos = info.get("comentario_intentos", 0) + 1
    try:
        comment_id = client.comment(info["post_id"], info["comentario"])
    except (ms.MetaError, KeyError) as exc:
        estado = "error" if intentos >= COMMENT_TRIES else "pendiente"
        error = str(exc)
        if "pages_manage_engagement" in error or "(#200)" in error or "permission" in error.lower():
            estado = "error"   # sin el permiso no sirve reintentar
            error = ("Falta el permiso pages_manage_engagement en el token de Meta. Vuelve a conectar con Meta "
                     "agregando ese permiso (README, «Conectar Facebook e Instagram»)")
        return _update(catalog_dir, post["id"], "facebook", comentario_estado=estado, comentario_intentos=intentos,
                       comentario_error=error) or post
    return _update(catalog_dir, post["id"], "facebook", comentario_estado="puesto", comentario_id=comment_id,
                   comentario_intentos=intentos, comentario_error="") or post


def comments_due(catalog_dir: Path, now: datetime | None = None) -> list[dict]:
    """Publicaciones de Facebook que ya salieron y a las que les falta su comentario."""
    now = now or _now()
    return [p for p in load_posts(catalog_dir)
            if (fb := p["redes"].get("facebook")) and fb.get("comentario_estado") == "pendiente" and fb.get("post_id")
            and effective_state(fb, p, now) == "publicada"]


def cancel(catalog_dir: Path, post_id: str, red: str, client: ms.MetaClient | None) -> None:
    """Cancela lo que todavía no sale. En Facebook borra el post programado en Meta."""
    post = next((p for p in load_posts(catalog_dir) if p["id"] == post_id), None)
    if not post:
        return
    info = post["redes"][red]
    if info.get("estado") == "programada" and info.get("post_id"):
        if client is None:
            raise ms.MetaError("Conecta con Meta para cancelar la publicación programada en Facebook.")
        client.delete(info["post_id"])
    _update(catalog_dir, post_id, red, estado="cancelada")


def delete_post(catalog_dir: Path, post_id: str) -> None:
    """Quita la publicación del historial (no la borra de las redes) y sus fotos guardadas."""
    with _lock:
        save_posts(catalog_dir, [p for p in load_posts(catalog_dir) if p["id"] != post_id])
    shutil.rmtree(Path(catalog_dir) / IMAGES_DIRNAME / post_id, ignore_errors=True)


def effective_state(info: dict, post: dict, now: datetime | None = None) -> str:
    """Lo que se le muestra a la persona: una programada en Facebook cuya hora ya pasó ya salió."""
    if info.get("estado") == "programada" and post.get("cuando"):
        if datetime.fromisoformat(post["cuando"]) <= (now or _now()):
            return "publicada"
    return info.get("estado", "")


def due(catalog_dir: Path, now: datetime | None = None) -> list[tuple[dict, str]]:
    now = now or _now()
    return [(p, red) for p in load_posts(catalog_dir) for red, info in p["redes"].items()
            if info.get("estado") == "pendiente" and p.get("cuando")
            and datetime.fromisoformat(p["cuando"]) <= now]


def publish_due(catalog_dir: Path, client: ms.MetaClient, now: datetime | None = None) -> int:
    """Publica lo pendiente cuya hora ya llegó. Devuelve cuántas salieron."""
    sent = 0
    for post, red in due(catalog_dir, now):
        sent += send(catalog_dir, post, red, client, now)["estado"] == "publicada"
    return sent


# ------------------------------------------------------------------ trabajador en segundo plano

_worker: threading.Thread | None = None


def start_worker(catalog_dir: Path, every: float = 60.0) -> None:
    """Un hilo por proceso que cada minuto revisa la cola: publica lo que ya toca (Instagram e historias
    programadas) y pone los comentarios con liga pendientes. Corre mientras el backend esté prendido."""
    global _worker
    with _lock:
        if _worker and _worker.is_alive():
            return

        def loop():
            while True:
                try:
                    config = ms.load_meta_config()
                    if config and due(catalog_dir):
                        publish_due(catalog_dir, ms.MetaClient(config))
                    if config:
                        for post in comments_due(catalog_dir):
                            comment(catalog_dir, post, ms.MetaClient(config))
                except Exception:  # noqa: BLE001 - el hilo no se puede caer; el error queda en la publicación
                    pass
                time.sleep(every)

        _worker = threading.Thread(target=loop, name="silver-redes", daemon=True)
        _worker.start()
