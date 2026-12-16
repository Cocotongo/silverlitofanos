"""Logo del cliente en SVG: se guarda una vez y se usa como si fuera el texto del letrero.

Las figuras rellenas cuentan como letra (par-impar, como en las fuentes: los contornos internos son
huecos). Las que solo traen contorno (stroke) se engruesan al ancho de su linea. El logo se escala para
que su alto total sea el «alto de letra» del pedido.
"""
import hashlib
import io
import math
import re

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from ...nucleo.db import DATOS

CARPETA = DATOS / "logos"
MAXIMO = 2_000_000  # bytes
_ID = re.compile(r"^[0-9a-f]{12}$")


def _svg(datos: bytes):
    from svgelements import SVG
    return SVG.parse(io.BytesIO(datos), reify=True)


def guardar(datos: bytes) -> str:
    """Revisa que el SVG tenga figuras y lo guarda; devuelve su id (mismo archivo = mismo id)."""
    if len(datos) > MAXIMO:
        raise ValueError("El SVG pesa más de 2 MB; simplifícalo o expórtalo de nuevo")
    if b"<svg" not in datos.lower():
        raise ValueError("Ese archivo no es un SVG")
    try:
        svg = _svg(datos)
    except Exception:
        raise ValueError("No se pudo leer el SVG")
    poligonos(svg)
    ident = hashlib.sha1(datos).hexdigest()[:12]
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / f"{ident}.svg").write_bytes(datos)
    return ident


def ruta(ident: str):
    if not _ID.match(ident or ""):
        raise ValueError("Logo desconocido")
    r = CARPETA / f"{ident}.svg"
    if not r.is_file():
        raise ValueError("Logo desconocido: súbelo de nuevo")
    return r


def _anillos(forma, paso):
    """Cada subtrazo de la figura como lista de puntos (curvas muestreadas cada `paso` unidades)."""
    from svgelements import Path
    camino = Path(forma)
    for sub in camino.as_subpaths():
        sub = Path(sub)
        if not len(sub):
            continue
        largo = sub.length(error=1e-3)
        if not largo:
            continue
        n = int(min(4000, max(8, math.ceil(largo / paso))))
        pts = sub.npoint(np.linspace(0, 1, n + 1))
        yield np.asarray(pts, dtype=float)


def _blanco(color) -> bool:
    return color.red > 240 and color.green > 240 and color.blue > 240


def poligonos(svg) -> Polygon:
    """Todas las figuras del SVG en sus unidades (y hacia abajo), ya unidas."""
    from svgelements import Shape
    figuras = [e for e in svg.elements() if isinstance(e, Shape)]
    caja = svg.bbox()
    if not figuras or not caja:
        raise ValueError("El SVG no tiene figuras (si trae texto, conviértelo a curvas antes de exportar)")
    alto = max(caja[3] - caja[1], caja[2] - caja[0], 1e-6)
    paso = alto / 800
    union = Polygon()
    for f in figuras:  # en orden de dibujo: lo blanco encima tapa (es un hueco)
        relleno = f.fill is not None and f.fill.value is not None and f.fill.alpha > 0
        trazo = f.stroke is not None and f.stroke.value is not None and f.stroke.alpha > 0
        ancho = float(f.stroke_width or 0) if trazo else 0
        anillos = list(_anillos(f, paso))
        if relleno:
            forma = Polygon()
            for pts in anillos:
                if len(pts) > 2:
                    forma = forma.symmetric_difference(Polygon(pts).buffer(0))
            union = union.difference(forma) if _blanco(f.fill) else union.union(forma)
        if trazo and ancho > 0:
            linea = unary_union([LineString(pts).buffer(ancho / 2) for pts in anillos if len(pts) > 1])
            union = union.difference(linea) if _blanco(f.stroke) else union.union(linea)
    if union.is_empty:
        raise ValueError("El SVG no tiene figuras rellenas ni contornos con grosor")
    return union


def formas(ident: str, altura: float, engrosar: float = 0) -> list[list[Polygon]]:
    """El logo como una sola «palabra», escalado a `altura` mm de alto y con la Y hacia arriba.

    `engrosar` (mm por lado) ensancha las figuras: sirve para que la tira quepa en trazos delgados
    (el aro y las uniones de un logo) sin cambiar el estilo relleno; los huecos se achican lo mismo."""
    union = poligonos(_svg(ruta(ident).read_bytes()))
    x0, y0, _, y1 = union.bounds
    esc = altura / max(y1 - y0, 1e-6)
    forma = affinity.scale(affinity.translate(union, -x0, -y1), esc, -esc, origin=(0, 0))
    forma = forma.simplify(0.05).buffer(0)
    if engrosar > 0:
        forma = forma.buffer(engrosar, join_style=1)
    # se quitan las motas que no se pueden imprimir
    trozos = [q for q in getattr(forma, "geoms", [forma]) if q.area >= 2.0]
    if not trozos:
        raise ValueError("El logo queda muy chico a ese alto")
    return [trozos]
