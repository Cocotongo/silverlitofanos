"""Estilo perforado: letra caja hueca con agujeritos en el frente (y en los costados) por donde sale la luz.

Cada letra (o grupo de letras que se tocan) es una pieza con dos partes:
- frente: caja de pared delgada con el frente perforado. Se imprime boca abajo (el frente en la cama),
  asi los agujeros del frente salen limpios y la caja no necesita soportes. Los agujeros de los costados
  son rombos (cuadros a 45 grados), que se imprimen sin soporte.
- tapa: placa trasera con la forma de la letra, un reborde que entra justo en la caja, colgadores y
  salida de cable. La tira LED (tipo S o normal) se pega sobre la tapa siguiendo el contorno por dentro.
"""
import math

import numpy as np
from manifold3d import Manifold, OpType
from shapely import contains_xy
from shapely.affinity import rotate
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from . import generador as g


def agujeros_frente(cara, p) -> Polygon:
    """Rejilla de cuadros de lado `perf_agujero` cada `perf_paso`, girada `perf_angulo`, dentro de `cara`."""
    s, paso, ang = p.perf_agujero, p.perf_paso, p.perf_angulo
    if s <= 0 or paso <= s or cara.is_empty:
        return Polygon()
    c = cara.centroid
    # se genera la rejilla sin girar sobre la caja girada al reves y luego se gira todo junto
    rx0, ry0, rx1, ry1 = rotate(cara, -ang, origin=c).bounds
    xs = np.arange(math.floor(rx0 / paso) * paso, rx1 + paso, paso)
    ys = np.arange(math.floor(ry0 / paso) * paso, ry1 + paso, paso)
    X, Y = np.meshgrid(xs, ys)
    X, Y = X.ravel(), Y.ravel()
    # centros girados a su lugar real
    a = math.radians(ang)
    cx = c.x + (X - c.x) * math.cos(a) - (Y - c.y) * math.sin(a)
    cy = c.y + (X - c.x) * math.sin(a) + (Y - c.y) * math.cos(a)
    # el cuadro entero tiene que caber: su centro debe quedar a media diagonal del borde
    dentro = cara.buffer(-s * math.sqrt(2) / 2)
    ok = contains_xy(dentro, cx, cy)
    cuadro = rotate(box(-s / 2, -s / 2, s / 2, s / 2), ang, origin=(0, 0))
    q = np.asarray(cuadro.exterior.coords)[:-1]
    return unary_union([Polygon(q + (x, y)) for x, y in zip(cx[ok], cy[ok])])


def _agujeros_costado(forma, caja, alto, p) -> list[Manifold]:
    """Rombos que atraviesan las paredes, en filas a lo alto, sin tocar los cortes entre piezas."""
    s, paso = p.perf_agujero, p.perf_paso
    diag = s * math.sqrt(2)
    margen = p.perf_frente + 2.0
    filas = np.arange(margen + diag / 2, alto - 3.0 - diag / 2 + 0.01, paso)
    if p.perf_costados <= 0 or s <= 0 or not len(filas):
        return []
    cortes = caja.exterior.buffer(paso * 0.6)
    largo = p.perf_pared * 3
    base = Manifold.cube([largo, s, s], center=True).rotate([45, 0, 0])
    huecos = []
    for q in g._poligonos(forma):
        for anillo in [q.exterior, *q.interiors]:
            L = anillo.length
            for d in np.arange(paso / 2, L - paso / 2 + 0.01, paso):
                pt = anillo.interpolate(d)
                if cortes.contains(pt):
                    continue
                a, b = anillo.interpolate(max(d - 1, 0)), anillo.interpolate(min(d + 1, L))
                tx, ty = b.x - a.x, b.y - a.y
                n = math.hypot(tx, ty) or 1
                # normal hacia fuera o hacia dentro: da igual, el hueco atraviesa la pared completa
                nx, ny = ty / n, -tx / n
                cxm, cym = pt.x - nx * p.perf_pared / 2, pt.y - ny * p.perf_pared / 2
                giro = math.degrees(math.atan2(ny, nx))
                for z in filas:
                    huecos.append(base.rotate([0, 0, giro]).translate([cxm, cym, z]))
    return huecos


def disenar(texto, fuente, altura, p, estilo="perforado") -> dict:
    """Diseno 2D: una pieza por letra o grupo de letras que se tocan (cortada si no cabe en la cama)."""
    advertencias, palabras, piezas = [], [], []
    n_delgados = 0
    for formas in g.letras(texto, fuente, altura):
        if not formas:
            continue
        letra = unary_union(formas)
        # por dentro tiene que caber la tira con su holgura
        interior = letra.buffer(-p.perf_pared)
        delgado = g.delgados(interior, p) if not interior.is_empty else letra
        n_delgados += len(g._poligonos(delgado))
        w = {"canal": letra, "contorno": letra, "tuneles": Polygon(), "delgado": delgado,
             "agujeros": agujeros_frente(letra.buffer(-(p.perf_pared + 1.0)), p) if estilo == "perforado" else Polygon()}
        palabras.append(w)
        for grupo in sorted(g._poligonos(letra), key=lambda q: q.bounds[0]):
            b = grupo.bounds
            if b[3] - b[1] > p.pieza_max:
                raise ValueError(f"Una letra mide {b[3] - b[1]:.0f} mm de alto y la pieza máxima es {p.pieza_max:g} mm")
            cortes = g._cortes(grupo, b[0], b[2], p.pieza_max, Polygon()) if b[2] - b[0] > p.pieza_max else []
            if cortes:
                advertencias.append("Hay letras más anchas que la cama: van cortadas en partes que se pegan")
            lims = [b[0] - 1] + cortes + [b[2] + 1]
            for i, (xa, xb) in enumerate(zip(lims, lims[1:])):
                ga = p.holgura_union / 2 if i > 0 else 0
                gb = p.holgura_union / 2 if i < len(lims) - 2 else 0
                caja = box(xa + ga, b[1] - 1, xb - gb, b[3] + 1)
                piezas.append({"caja": caja, "contorno": grupo.intersection(caja), "palabra": w,
                               "cable": i == len(lims) - 2})
    if not palabras:
        raise ValueError("El texto está vacío")
    if n_delgados:
        advertencias.append(f"{n_delgados} zona{'s' if n_delgados > 1 else ''} de la letra no deja{'n' if n_delgados > 1 else ''} "
                            f"{p.ancho_minimo:g} mm por dentro para la tira (en rojo): sube el alto de letra o usa otra fuente")
    return {"palabras": palabras, "piezas": piezas, "advertencias": list(dict.fromkeys(advertencias)),
            "estilo": estilo}


def construir(d: dict, p) -> list[dict]:
    """Frente perforado (boca abajo, listo para imprimir) y tapa trasera de cada pieza."""
    alto = p.profundidad - p.perf_tapa  # la caja va de la cara de la tapa al frente
    juego = p.tapa_holgura
    salida = []
    for i, t in enumerate(d["piezas"], 1):
        forma, caja = t["contorno"], t["caja"]
        hueco = forma.buffer(-p.perf_pared)
        caras = t["palabra"]["agujeros"].intersection(caja.buffer(-1.0))
        frente = g._prisma(forma, 0, alto)
        quitar = [g._prisma(hueco, p.perf_frente, alto + 1), g._prisma(caras, -1, p.perf_frente + 1)]
        quitar += _agujeros_costado(forma, caja, alto, p)
        frente = frente - Manifold.batch_boolean([h for h in quitar if not h.is_empty()], OpType.Add)
        # tapa: placa + reborde que entra en la caja (con juego) para que no se mueva
        reborde = hueco.buffer(-juego).difference(hueco.buffer(-(juego + 1.2)))
        tapa = g._prisma(forma, 0, p.perf_tapa) + g._prisma(reborde, p.perf_tapa, p.perf_tapa + 3)
        huecos_tapa = [g._prisma(g._colgador(hueco.buffer(-(juego + 1.5)), p), -1, p.perf_tapa + 0.01)]
        pinza = Polygon()
        if t.get("cable"):
            salida_cable = g._cable(hueco, caja, p)
            huecos_tapa.append(g._prisma(salida_cable, -1, p.perf_tapa + 0.01))
            pinza = g._pinza(hueco.buffer(-(juego + 1.2)).intersection(caja), salida_cable, p)
        tapa = tapa - Manifold.batch_boolean([h for h in huecos_tapa if not h.is_empty()], OpType.Add)
        if not pinza.is_empty:
            tapa = tapa + g._prisma(pinza, p.perf_tapa - 0.01, p.perf_tapa + p.pinza_alto)
        # `frente` se armo con el frente en z=0 mirando hacia abajo: para imprimir se refleja en Y
        # (asi, al voltearlo, la letra se lee derecha); `montado` es como queda puesta sobre la tapa
        salida.append({"n": i, "carcasa": frente.mirror([0, 1, 0]), "cubierta": tapa, "contorno": forma,
                       "montaje": [("tapa", tapa), ("frente", frente.mirror([0, 0, 1]).translate([0, 0, p.profundidad]))]})
    return salida
