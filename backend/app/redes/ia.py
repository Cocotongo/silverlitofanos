"""Textos con Claude para las redes de Silver (portado de CutterIA: services/marketing_ia.py y asistente_ventas.py).

- redactar_post: escribe el texto de una publicación (Facebook + Instagram) a partir de la idea, la línea de
  producto y, si las hay, las fotos de la pieza.
- responder: redacta la respuesta a un cliente que escribió por WhatsApp, Messenger o Instagram, con los productos
  y precios reales de Silver y los datos del taller (que se editan desde la pantalla). Avisa cuando conviene que
  conteste una persona. No manda nada: la respuesta se copia y se pega en el chat.

Necesita ANTHROPIC_API_KEY en el entorno del backend (en el servidor, en el .env junto a docker-compose.yml).
El modelo se cambia con SILVER_IA_MODELO. Sin key, la pantalla muestra un pedido para pegarlo en Claude.
"""
from __future__ import annotations

import base64
import io
import json
import os
from datetime import date
from pathlib import Path

MODELO_DEFAULT = "claude-opus-5-6"
MAX_LADO_FOTO = 1568          # px: Claude reduce las fotos más grandes de todos modos
MAX_FOTOS = 4

MARCA = """Silver 3D Print es un taller familiar de impresión 3D en Monterrey (San Nicolás de los Garza), México. \
Hace piezas personalizadas: lámparas litofano con fotos (cubo, luna), letreros iluminados con nombre o logo, \
llaveros y clickers, exhibidores para negocios, regalos para aniversarios, bodas, XV años y piezas a la medida. \
Eslogan: «Lo hacemos único.» (para lámparas también «Tus recuerdos, en luz.»). Antes de fabricar manda una vista \
previa al cliente; pide 50 % de anticipo para iniciar. Redes: Facebook «Silver 3D Print» e Instagram @silverprints3d. \
La marca se escribe «Silver» (v minúscula); nunca uses nombres personales de los dueños, solo «taller familiar»."""

TONO = """Escribes en español de México, de tú, con tono cálido, creativo y confiable: frases cortas, sin \
tecnicismos de impresión 3D (nada de PLA, capas, infill o STL con el cliente final) y uno o dos emojis como ✨💡. \
No inventes precios, descuentos, tiempos de entrega ni materiales que no se te den."""


class IAError(RuntimeError):
    """La IA no pudo redactar; el mensaje se muestra tal cual en la pantalla."""


def disponible() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def modelo() -> str:
    return os.environ.get("SILVER_IA_MODELO", "").strip() or MODELO_DEFAULT


def preparar_foto(data: bytes) -> tuple[bytes, str]:
    """(bytes, media_type) de la foto, en JPEG y a lo más MAX_LADO_FOTO px por lado."""
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    except Exception as exc:                                       # archivo que no es imagen
        raise IAError("Una de las fotos no se pudo abrir.") from exc
    img.thumbnail((MAX_LADO_FOTO, MAX_LADO_FOTO))
    if img.mode != "RGB":
        img = img.convert("RGBA")
        fondo = Image.new("RGB", img.size, "white")
        fondo.paste(img, mask=img.getchannel("A"))
        img = fondo
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue(), "image/jpeg"


def _bloques_foto(fotos: list[bytes]) -> list[dict]:
    bloques = []
    for data in fotos[:MAX_FOTOS]:
        jpeg, media_type = preparar_foto(data)
        bloques.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                     "data": base64.standard_b64encode(jpeg).decode("ascii")}})
    return bloques


def _llamar(system: list[dict], contenido: list[dict], esquema: dict, effort: str, client=None) -> dict:
    """Una llamada a Claude con salida JSON según el esquema. Lanza IAError con un mensaje para la pantalla."""
    if client is None:
        if not disponible():
            raise IAError("Falta ANTHROPIC_API_KEY en el entorno del backend.")
        import anthropic
        client = anthropic.Anthropic(timeout=120.0)
    import anthropic

    try:
        resp = client.beta.messages.create(
            model=modelo(),
            max_tokens=16000,
            system=system,
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": esquema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": contenido}],
        )
    except anthropic.AuthenticationError as exc:
        raise IAError("La ANTHROPIC_API_KEY no es válida.") from exc
    except anthropic.RateLimitError as exc:
        raise IAError("Se alcanzó el límite de la cuenta de Anthropic; intenta en unos minutos.") from exc
    except anthropic.APIStatusError as exc:
        raise IAError(f"Anthropic respondió con error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise IAError("No hubo conexión con Anthropic.") from exc

    if resp.stop_reason == "refusal":
        raise IAError("La IA no quiso redactar este texto; escríbelo tú.")
    if resp.stop_reason == "max_tokens":
        raise IAError("La respuesta salió cortada; vuelve a intentar.")
    if resp.stop_reason == "schema_enforcement_failed":
        raise IAError("La respuesta de la IA no vino en el formato esperado; vuelve a intentar.")
    texto = "".join(b.text for b in resp.content if b.type == "text")
    try:
        data = json.loads(texto)
    except ValueError as exc:
        raise IAError("La respuesta de la IA no vino en el formato esperado; vuelve a intentar.") from exc
    if not isinstance(data, dict):
        raise IAError("La respuesta de la IA no vino en el formato esperado; vuelve a intentar.")
    return data


# ---------------------------------------------------------------- texto de una publicación
SISTEMA_POST = f"""Eres quien escribe las publicaciones de Facebook e Instagram de Silver.

{MARCA}

{TONO}"""

ESQUEMA_POST = {
    "type": "object",
    "properties": {
        "facebook": {"type": "string", "description": "Texto de la publicación de Facebook"},
        "instagram": {"type": "string", "description": "Texto de la publicación de Instagram"},
    },
    "required": ["facebook", "instagram"],
    "additionalProperties": False,
}


def armar_pedido_post(idea: str, linea: str = "", productos: list[dict] | None = None, indicaciones: str = "",
                      n_fotos: int = 0) -> str:
    """Lo que recibe Claude: la idea, la línea de producto (con sus productos y precios) y qué se pide de cada red.
    Las ligas no se piden: en el texto de redes no van (les bajan el alcance)."""
    texto = [f"Idea de la publicación: {idea.strip() or '(sin idea: preséntala a partir de las fotos)'}"]
    if linea:
        texto.append(f"Línea de producto: {linea}")
    if productos:
        texto += ["Productos de esa línea (precio de lista en pesos, solo menciónalo si la idea lo pide):",
                  *(f"- {p['nombre']}: ${p['precio']:,.0f}" if p.get("precio") else f"- {p['nombre']}"
                    for p in productos)]
    if n_fotos:
        texto.append(f"Van {n_fotos} foto(s) de la pieza, arriba: descríbela con lo que se ve, sin inventar.")
    texto += [
        "",
        "Escribe dos textos:",
        "1. facebook: gancho en el primer renglón, 2 a 4 renglones cortos contando qué es y para qué ocasión sirve, "
        "una invitación a cotizar por Messenger o WhatsApp y de 3 a 5 hashtags al final (incluye #Monterrey). "
        "Máximo 1,000 caracteres.",
        "2. instagram: gancho en el primer renglón, 2 o 3 renglones cortos, invitación a mandar DM, y de 8 a 12 "
        "hashtags al final (mezcla de impresión 3D, regalos personalizados y Monterrey). Máximo 900 caracteres.",
        "En ninguno pongas ligas, URLs ni dominios.",
    ]
    if indicaciones.strip():
        texto += ["", f"Indicaciones extra del taller: {indicaciones.strip()}"]
    return "\n".join(texto)


def pedido_post_para_chat(idea: str, linea: str = "", productos: list[dict] | None = None, indicaciones: str = "",
                          n_fotos: int = 0) -> str:
    """Pedido completo para pegar en un chat de Claude (sin API)."""
    return (SISTEMA_POST + "\n\n" + armar_pedido_post(idea, linea, productos, indicaciones, n_fotos)
            .replace("arriba:", "adjuntas a este mensaje:")
            + "\n\nDevuélveme los dos textos listos para copiar, cada uno con su título (Facebook / Instagram).")


def redactar_post(idea: str, linea: str = "", productos: list[dict] | None = None, indicaciones: str = "",
                  fotos: list[bytes] | None = None, client=None) -> dict[str, str]:
    """{'facebook': ..., 'instagram': ...} redactados por Claude."""
    fotos = list(fotos or [])[:MAX_FOTOS]
    if not idea.strip() and not fotos:
        raise IAError("Escribe la idea de la publicación o sube una foto.")
    contenido = _bloques_foto(fotos) + [{"type": "text", "text": armar_pedido_post(
        idea, linea, productos, indicaciones, len(fotos))}]
    data = _llamar([{"type": "text", "text": SISTEMA_POST}], contenido, ESQUEMA_POST, "low", client)
    try:
        return {"facebook": str(data["facebook"]).strip(), "instagram": str(data["instagram"]).strip()}
    except KeyError as exc:
        raise IAError("La respuesta de la IA no vino en el formato esperado; vuelve a intentar.") from exc


# ---------------------------------------------------------------- responder clientes
DATOS_FILENAME = "asistente.json"

DATOS_DEFAULT = """\
Taller: Silver 3D Print, taller familiar de impresión 3D en San Nicolás de los Garza, N.L. (área de Monterrey).
Contacto: Facebook «Silver 3D Print» · Instagram @silverprints3d · WhatsApp +52 81 8366 1978

Cómo trabajamos:
- El cliente nos manda su idea, foto o logo; diseñamos y le mandamos una vista previa para que la apruebe.
- Para iniciar pedimos 50 % de anticipo; el resto al entregar.
- Personalizados (diseño a la medida): se cotizan según tamaño y complejidad; una persona confirma el precio.

Entregas:
- (Escribe aquí si entregas en persona, por paquetería y cuánto cuesta.)

Tiempos de elaboración:
- (Escribe aquí cuántos días tardan normalmente y si hay servicio urgente.)

Promociones vigentes:
- (Ninguna por ahora.)
"""

SISTEMA_ASISTENTE = f"""Eres quien contesta los mensajes de clientes de Silver. Escribes la respuesta que alguien \
del taller va a copiar y mandar por WhatsApp, Messenger o Instagram.

{MARCA}

Reglas:
- {TONO}
- Como en un chat: 1 a 4 renglones cortos, sin títulos ni viñetas largas.
- Solo usa los datos de «Base de conocimiento». Si algo no está ahí, dilo con naturalidad («déjame confirmarlo y te \
digo») y marca pasar_a_humano.
- Precios: los de la lista de productos. Si el cliente no dijo qué producto o tamaño, pregunta o da el rango de esa \
línea. Un diseño fuera de la lista se cotiza aparte: no des precio, marca pasar_a_humano.
- Fotos: si el cliente manda una foto, logo o dibujo, descríbela en una frase en la nota interna y di qué producto \
de la lista le queda (p. ej. una foto familiar va bien en litofano; un logo en letrero o exhibidor).
- Termina invitando al siguiente paso (elegir producto, mandar su foto o logo, confirmar fecha, apartar con el \
anticipo).
- Marca pasar_a_humano cuando sea mayoreo o pedido para un negocio grande, una queja, un problema con un pedido, un \
diseño a la medida, una fecha muy próxima o algo que no puedes contestar con los datos."""

ESQUEMA_ASISTENTE = {
    "type": "object",
    "properties": {
        "respuesta": {"type": "string", "description": "Mensaje listo para mandar al cliente"},
        "productos": {"type": "array", "items": {"type": "string"},
                      "description": "Nombres exactos de los productos de la lista que se mencionan"},
        "pasar_a_humano": {"type": "boolean"},
        "motivo": {"type": "string", "description": "Por qué conviene que conteste una persona ('' si no)"},
        "nota": {"type": "string", "description": "Nota interna corta: qué pidió el cliente, qué se ve en la foto, "
                                                  "qué falta confirmar"},
    },
    "required": ["respuesta", "productos", "pasar_a_humano", "motivo", "nota"],
    "additionalProperties": False,
}


def datos_path(carpeta: Path) -> Path:
    return Path(carpeta) / DATOS_FILENAME


def load_datos(carpeta: Path) -> str:
    try:
        data = json.loads(datos_path(carpeta).read_text(encoding="utf-8"))
        texto = data.get("datos") if isinstance(data, dict) else None
    except (OSError, ValueError):
        texto = None
    return texto if isinstance(texto, str) and texto.strip() else DATOS_DEFAULT


def save_datos(carpeta: Path, texto: str) -> None:
    path = datos_path(carpeta)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"datos": texto.strip() + "\n"}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def armar_contexto(datos: str, lineas: list[dict]) -> str:
    """La base de conocimiento (va en el system, cacheada). lineas: [{'nombre', 'productos': [{nombre, precio}]}]."""
    texto = ["# Base de conocimiento", "", "## Datos del taller", datos.strip(), "",
             "## Productos y precios de lista (pesos mexicanos)"]
    for l in lineas:
        if not l.get("productos"):
            continue
        texto.append(f"### {l['nombre']}")
        texto += [f"- {p['nombre']}: ${p['precio']:,.0f}" if p.get("precio") else f"- {p['nombre']}: se cotiza"
                  for p in l["productos"]]
    return "\n".join(texto)


def armar_mensaje(conversacion: str, indicaciones: str = "", hoy: date | None = None, n_fotos: int = 0) -> str:
    hoy = hoy or date.today()
    texto = [f"Fecha de hoy: {hoy.isoformat()}", "", "Conversación con el cliente (el último mensaje es el que hay "
             "que contestar):", conversacion.strip() or "(sin texto)"]
    if n_fotos:
        texto += ["", f"El cliente mandó {n_fotos} foto(s), adjunta(s) arriba."]
    if indicaciones.strip():
        texto += ["", f"Indicaciones del taller para esta respuesta: {indicaciones.strip()}"]
    return "\n".join(texto)


def pedido_respuesta_para_chat(contexto: str, conversacion: str, indicaciones: str = "", n_fotos: int = 0) -> str:
    """Pedido completo para pegar en Claude (sin API); las fotos se adjuntan a mano."""
    return (SISTEMA_ASISTENTE + "\n\n" + contexto + "\n\n"
            + armar_mensaje(conversacion, indicaciones, n_fotos=n_fotos).replace(
                "adjunta(s) arriba", "adjunta(s) a este mensaje")
            + "\n\nDame la respuesta lista para copiar y, aparte, si conviene que conteste una persona y por qué.")


def responder(contexto: str, conversacion: str, fotos: list[bytes] | None = None, indicaciones: str = "",
              hoy: date | None = None, client=None) -> dict:
    """{'respuesta', 'productos', 'pasar_a_humano', 'motivo', 'nota'} redactados por Claude."""
    fotos = list(fotos or [])[:MAX_FOTOS]
    if not conversacion.strip() and not fotos:
        raise IAError("Pega el mensaje del cliente o sube su foto.")
    contenido = _bloques_foto(fotos) + [{"type": "text", "text": armar_mensaje(
        conversacion, indicaciones, hoy, len(fotos))}]
    system = [{"type": "text", "text": SISTEMA_ASISTENTE},
              {"type": "text", "text": contexto, "cache_control": {"type": "ephemeral"}}]
    data = _llamar(system, contenido, ESQUEMA_ASISTENTE, "medium", client)
    try:
        return {"respuesta": str(data["respuesta"]).strip(),
                "productos": [str(x) for x in data.get("productos") or []],
                "pasar_a_humano": bool(data["pasar_a_humano"]),
                "motivo": str(data.get("motivo") or "").strip(),
                "nota": str(data.get("nota") or "").strip()}
    except (KeyError, TypeError) as exc:
        raise IAError("La respuesta de la IA no vino en el formato esperado; vuelve a intentar.") from exc
