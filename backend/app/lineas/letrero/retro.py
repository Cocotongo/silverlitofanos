"""Estilos de letra caja con halo en la pared: retroiluminado y LED doble.

- retro (retroiluminado): caja con frente liso y opaco, abierta por atras. La tira se pega por dentro
  en el frente, mirando a la pared, y la luz sale por atras como un halo. Postes integrados la separan
  de la pared `retro_separacion` mm; cada poste trae un agujero ciego para un perno o taquete (o se
  pega con cinta doble cara). Se imprime boca abajo, en una sola pieza y sin soportes.
- doble (LED doble): cuerpo con un tabique en medio y dos tiras, una de cada lado: la de enfrente
  ilumina una cubierta traslucida y la de atras hace el halo. El cuerpo se imprime con el tabique en la
  cama; los separadores (postes con espiga) se imprimen aparte, de pie, y se encajan en los agujeros
  del tabique. La cubierta lleva un reborde que entra justo en la caja.

El diseno 2D es el mismo que el del perforado (una pieza por letra, sin agujeros).
"""
import math

import numpy as np
from manifold3d import Manifold, OpType
from shapely import contains_xy
from shapely.geometry import Point
from shapely.ops import polylabel, unary_union

from . import generador as g


def _postes(region, r: float, cada: float = 80.0) -> list[Point]:
    """Centros de postes dentro de `region`, lo mas repartidos posible: 2 o mas por pieza (segun su tamano).

    Se toman puntos de una rejilla que caben con el poste completo y se van eligiendo los mas lejanos
    a los ya elegidos, empezando por el mas alejado del centro.
    """
    libre = region.buffer(-(r + 0.5))
    if libre.is_empty:
        return []
    x0, y0, x1, y1 = libre.bounds
    xs, ys = np.meshgrid(np.arange(x0, x1 + 2.5, 2.5), np.arange(y0, y1 + 2.5, 2.5))
    xs, ys = xs.ravel(), ys.ravel()
    ok = contains_xy(libre, xs, ys)
    pts = np.column_stack([xs[ok], ys[ok]])
    if not len(pts):
        c = polylabel(max(g._poligonos(libre), key=lambda z: z.area), tolerance=0.5)
        return [c]
    k = int(min(6, max(2, math.ceil(max(x1 - x0, y1 - y0) / cada) + 1)))
    centro = pts.mean(axis=0)
    elegidos = [pts[np.argmax(((pts - centro) ** 2).sum(1))]]
    dist = ((pts - elegidos[0]) ** 2).sum(1)
    while len(elegidos) < k:
        i = int(np.argmax(dist))
        if dist[i] < (4 * r) ** 2:  # ya no hay lugar para otro poste separado
            break
        elegidos.append(pts[i])
        dist = np.minimum(dist, ((pts - pts[i]) ** 2).sum(1))
    return [Point(x, y) for x, y in elegidos]


def _cilindro(r: float, z0: float, z1: float, x: float, y: float) -> Manifold:
    return Manifold.cylinder(z1 - z0, r, r, circular_segments=32).translate([x, y, z0])


def _quitar(m: Manifold, huecos: list[Manifold]) -> Manifold:
    huecos = [h for h in huecos if not h.is_empty()]
    return m - Manifold.batch_boolean(huecos, OpType.Add) if huecos else m


def _retro(forma, hueco, p):
    """Caja opaca con postes; se arma con el frente en z=0 (asi se imprime)."""
    alto = p.profundidad - p.retro_separacion  # lo que mide la caja; el resto lo ponen los postes
    caja = _quitar(g._prisma(forma, 0, alto), [g._prisma(hueco, p.perf_frente, alto + 1)])
    r = p.retro_poste / 2
    postes = []
    for c in _postes(hueco, r):
        poste = _cilindro(r, p.perf_frente - 0.01, p.profundidad, c.x, c.y)
        perno = _cilindro(p.retro_perno / 2, p.profundidad - 10, p.profundidad + 1, c.x, c.y)
        postes.append(poste - perno)
    frente = Manifold.batch_boolean([caja, *postes], OpType.Add) if postes else caja
    # para imprimir: boca abajo y reflejada (al voltearla se lee derecha); montada: el frente al frente
    return {"carcasa": frente.mirror([0, 1, 0]), "cubierta": None,
            "montaje": [("frente", frente.mirror([0, 0, 1]).translate([0, 0, p.profundidad]))]}


def _doble(forma, hueco, p, cable: bool):
    t, c_alto, sep = p.perf_frente, p.retro_cubierta, p.retro_separacion
    alto = p.profundidad - sep - c_alto  # tabique + camara de enfrente
    if alto < t + 5:
        raise ValueError("Con esa profundidad no cabe la camara de enfrente: sube la profundidad o baja la separacion")
    r = p.retro_poste / 2
    centros = _postes(hueco, r)
    agujeros = [_cilindro(p.retro_perno / 2 + 0.15, -1, t + 1, c.x, c.y) for c in centros]
    if cable:  # paso del cable de la tira de enfrente a la de atras
        libre = hueco.buffer(-4).difference(unary_union([c.buffer(r + 4) for c in centros]))
        if not libre.is_empty:
            pc = polylabel(max(g._poligonos(libre), key=lambda z: z.area), tolerance=0.5)
            agujeros.append(_cilindro(3, -1, t + 1, pc.x, pc.y))
    cuerpo = _quitar(g._prisma(forma, 0, alto), [g._prisma(hueco, t, alto + 1), *agujeros])
    # separadores: poste + espiga que entra en el tabique
    def separador(x, y, z0):
        return (_cilindro(r, z0, z0 + sep, x, y)
                + _cilindro(p.retro_perno / 2, z0 + sep - 0.01, z0 + sep + t, x, y))
    sueltos = [separador(k * (2 * r + 4), 0, 0) for k in range(len(centros))]  # en fila, de pie
    puestos = [separador(c.x, c.y, 0) for c in centros]
    # cubierta traslucida: placa con la forma + reborde que entra en la caja; se imprime con la cara en la cama
    juego = p.tapa_holgura
    reborde = hueco.buffer(-juego).difference(hueco.buffer(-(juego + 1.2)))
    cubierta = g._prisma(forma, 0, c_alto) + g._prisma(reborde, c_alto, c_alto + 3)
    montado_cuerpo = Manifold.compose([cuerpo.translate([0, 0, sep]), *puestos]) if puestos else cuerpo.translate([0, 0, sep])
    montada_cubierta = cubierta.mirror([0, 0, 1]).translate([0, 0, p.profundidad])
    # se imprime con la cara en la cama y se voltea al ponerla: por eso va reflejada (como el frente perforado)
    return {"carcasa": cuerpo, "cubierta": cubierta.mirror([0, 1, 0]),
            "separadores": Manifold.compose(sueltos) if sueltos else None,
            "montaje": [("cuerpo", montado_cuerpo), ("cubierta", montada_cubierta)]}


def construir(d: dict, p) -> list[dict]:
    salida = []
    for i, t in enumerate(d["piezas"], 1):
        forma = t["contorno"]
        hueco = forma.buffer(-p.perf_pared)
        partes = _retro(forma, hueco, p) if d["estilo"] == "retro" else _doble(forma, hueco, p, True)
        salida.append({"n": i, "contorno": forma, **partes})
    return salida

