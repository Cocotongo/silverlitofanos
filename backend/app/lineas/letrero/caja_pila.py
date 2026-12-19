"""Caja de pila atras del letrero: para letreros colgados que funcionan con pila recargable.

- caja: se pega atras del letrero (cara de abajo contra la parte de atras). Adentro: 1 pila 18650 en
  su porta pilas, modulo de carga USB-C con salida de 5 V e interruptor. El puerto USB-C y el
  interruptor quedan en el canto de abajo, donde se alcanzan con el letrero colgado.
- tapa: va del lado de la pared, atornillada, con dos ojos de cerradura: el letrero se cuelga de la caja.
- patas: separadores del mismo grueso que la caja, pegados atras en los extremos, para que el letrero
  quede parejo con la pared.

La caja se pone donde mas superficie de letrero tiene atras, lo mas cerca del centro (para que cuelgue
derecho). Coordenadas propias de la caja: x = largo, y = ancho (0 = canto de abajo), z = grueso
(0 = la cara que se pega al letrero).
"""
import math

from manifold3d import Manifold, OpType
from shapely.geometry import box
from shapely.ops import polylabel, unary_union

from . import generador as g
from .peana import REBAJE, _caja, _cil

LARGO, ANCHO = 120.0, 42.0  # hueco interior: porta pilas 1x18650 (~78 x 21) + modulo + interruptor
PATA = 14.0                 # diametro de las patas (caben en trazos delgados)


def _exterior(p):
    pa = p.peana_pared
    return LARGO + 2 * pa, ANCHO + 2 * pa, pa + p.peana_hueco + REBAJE


def _lugar(todo, L, W):
    """Esquina (x, y) de la caja en el letrero: maxima superficie de apoyo, cerca del centro."""
    x0, y0, x1, y1 = todo.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    mejor, puntos = None, -1.0
    for x in [x0 + k * (x1 - x0 - L) / 20 for k in range(21)] if x1 - x0 > L else [cx - L / 2]:
        for y in [y0 + k * (y1 - y0 - W) / 10 for k in range(11)] if y1 - y0 > W else [cy - W / 2]:
            apoyo = todo.intersection(box(x, y, x + L, y + W)).area / (L * W)
            lejos = math.hypot(x + L / 2 - cx, y + W / 2 - cy) / max(x1 - x0, 1)
            valor = apoyo - 0.6 * lejos
            if valor > puntos:
                mejor, puntos = (x, y, apoyo), valor
    return mejor


def _cuerpo(p, lado_cable: int) -> Manifold:
    L, W, T = _exterior(p)
    pa = p.peana_pared
    huecos = [_caja(pa, pa, L - pa, W - pa, pa, T + 1),
              _caja(pa / 2, pa / 2, L - pa / 2, W - pa / 2, T - REBAJE, T + 1)]  # rebaje de la tapa
    zc = pa + p.peana_hueco / 2
    # canto de abajo (y = 0): USB-C e interruptor
    usb = g._prisma(box(-5, -2.25, 5, 2.25), 0, pa + 2).rotate([-90, 0, 0])
    huecos.append(usb.translate([L - 22, -1, zc]))
    huecos.append(_cil(pa + 2, p.peana_interruptor / 2, 0, 0).rotate([-90, 0, 0]).translate([L - 48, -1, zc]))
    # entrada del cable de la tira, en el costado que da hacia la salida del cable del letrero
    xs = -1 if lado_cable < 0 else L - pa - 1
    huecos.append(_cil(pa + 2, 3, 0, 0).rotate([0, 90, 0]).translate([xs, W / 2, pa + 4]))
    cuerpo = _caja(0, 0, L, W, 0, T) - Manifold.batch_boolean(huecos, OpType.Add)
    postes = [_cil(T - REBAJE - pa + 0.01, 3.5, x, y, pa) - _cil(T, 1.25, x, y, pa + 1) for x, y in _tornillos(p)]
    return Manifold.batch_boolean([cuerpo, *postes], OpType.Add)


def _tornillos(p):
    L, W, _ = _exterior(p)
    pa = p.peana_pared
    return [(x, y) for x in (pa + 3.5, L - pa - 3.5) for y in (pa + 3.5, W - pa - 3.5)]


def _ojo(x, y, z0, z1) -> Manifold:
    """Ojo de cerradura: entra la cabeza del tornillo (9 mm) y baja por la ranura (5 mm)."""
    cabeza = _cil(z1 - z0, 4.5, x, y, z0)
    # la ranura va hacia arriba: al colgarlo, la caja baja y el tornillo queda arriba, en lo angosto
    ranura = _caja(x - 2.5, y, x + 2.5, y + 7, z0, z1) + _cil(z1 - z0, 2.5, x, y + 7, z0)
    return cabeza + ranura


def _tapa(p) -> Manifold:
    L, W, _ = _exterior(p)
    pa, j = p.peana_pared, p.peana_holgura
    tapa = _caja(pa / 2 + j, pa / 2 + j, L - pa / 2 - j, W - pa / 2 - j, 0, REBAJE)
    agujeros = [_ojo(x, W / 2 - 4, -1, REBAJE + 1) for x in (L * 0.25, L * 0.75)]
    for x, y in _tornillos(p):
        agujeros += [_cil(REBAJE + 2, 1.7, x, y, -1),
                     Manifold.cylinder(1.21, 3.2, 1.7, circular_segments=32).translate([x, y, -0.01])]
    return tapa - Manifold.batch_boolean(agujeros, OpType.Add)


def _patas(todo, caja_xy, L, T) -> list[tuple[float, float]]:
    """Centros de patas: en los extremos del letrero y cada ~250 mm, lejos de la caja."""
    x0, _, x1, _ = todo.bounds
    n = max(2, math.ceil((x1 - x0) / 250) + 1)
    centros = []
    for k in range(n):
        x = x0 + 15 + k * (x1 - x0 - 30) / (n - 1)
        if caja_xy[0] - 20 < x < caja_xy[0] + L + 20:
            continue
        franja = todo.intersection(box(x - 25, -1e4, x + 25, 1e4)).buffer(-PATA / 2 + 1)
        if franja.is_empty:
            continue
        c = polylabel(max(g._poligonos(franja), key=lambda q: q.area), tolerance=0.5)
        centros.append((c.x, c.y))
    return centros


def construir(d: dict, p) -> dict:
    if d.get("estilo") in ("retro", "doble"):
        raise ValueError("La caja de pila atrás no va con retroiluminado ni LED doble (ya van separados de "
                         "la pared): usa la peana con pila")
    todo = unary_union([t["contorno"] for t in d["piezas"]])
    L, W, T = _exterior(p)
    x, y, apoyo = _lugar(todo, L, W)
    cable = next((t for t in d["piezas"] if t.get("cable")), d["piezas"][-1])
    lado = 1 if cable["contorno"].centroid.x > x + L / 2 else -1
    cuerpo, tapa = _cuerpo(p, lado), _tapa(p)
    patas_xy = _patas(todo, (x, y), L, T)
    pata = _cil(T, PATA / 2, 0, 0)
    # armada en coordenadas del letrero: detras (z negativa), la cara de pegar en z = 0
    armada = (Manifold.compose([cuerpo, tapa.translate([0, 0, T - REBAJE])])
              .rotate([0, 180, 0]).translate([x + L, y, 0]))  # girada: la tapa hacia la pared
    patas_armadas = [pata.translate([px, py, -T]) for px, py in patas_xy]
    avisos = []
    if apoyo < 0.5:
        avisos.append(f"La caja de pila apoya solo {apoyo:.0%} en el letrero: pégala bien o usa la peana")
    if not patas_xy:
        avisos.append("No hubo dónde poner patas separadoras: el letrero puede quedar inclinado")
    return {"caja": cuerpo, "tapa": tapa, "patas": [pata] * len(patas_xy), "lugar": (x, y),
            "armada": Manifold.compose([armada, *patas_armadas]), "avisos": avisos,
            "medidas": f"{L:.0f} x {W:.0f} x {T:.0f} mm"}
