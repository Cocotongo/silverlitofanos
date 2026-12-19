"""Base (peana) para que el letrero se pare solo en un mueble, con o sin pila recargable.

La peana es una caja baja y hueca, un poco mas ancha que el letrero:
- arriba, una ranura donde entra la parte de abajo del letrero (siguiendo por donde toca la orilla);
- adentro, el hueco para el cable o para la pila: 2 pilas 18650 en su porta pilas, un modulo de carga
  USB-C con salida de 5 V y un interruptor;
- atras, el agujero del cable, o el del puerto USB-C y el del interruptor;
- abajo, una tapa atornillada (tornillos de 3 mm) para meter y cambiar la electronica.

Si no cabe en la cama, la caja se corta en tramos y la tapa se corta a medio tramo: cada tapa atornilla
dos tramos vecinos y los mantiene alineados (ademas se pegan).

Coordenadas propias: x = la del letrero, y = fondo (0 = frente, donde se ve la cara del letrero),
z = alto (0 = la mesa).
"""
import math

from manifold3d import Manifold, OpType
from shapely.geometry import box
from shapely.ops import unary_union

from . import generador as g

TIPOS = {"ninguna": "Sin base (va colgado)", "peana": "Peana con cable",
         "pila": "Peana con pila recargable (USB-C)", "caja": "Colgado, con caja de pila atrás (USB-C)"}
REBAJE = 2.0      # grosor de la tapa de abajo
TECHO = 2.5       # lo que queda entre el fondo de la ranura y el hueco
MIN_PILAS = 130   # largo de hueco para porta pilas 2x18650 (~80 mm) + modulo + interruptor


def _cil(h, r, x, y, z=0.0) -> Manifold:
    return Manifold.cylinder(h, r, r, circular_segments=32).translate([x, y, z])


def _caja(x0, y0, x1, y1, z0, z1) -> Manifold:
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def medidas(d: dict, p) -> dict:
    """Donde va la peana respecto al letrero: limites, alto y tramos de la ranura."""
    todo = unary_union([w["contorno"] for w in d["palabras"]])
    x0, y0, x1, y1 = todo.bounds
    m, h = p.peana_margen, p.peana_ranura
    franja = todo.intersection(box(x0 - 1, y0 - 1, x1 + 1, y0 + h))
    tramos = sorted((q.bounds[0], q.bounds[2]) for q in g._poligonos(franja))
    unidos: list[list[float]] = []
    for a, b in tramos:  # se juntan los que se tocan o quedan muy cerca
        if unidos and a <= unidos[-1][1] + 6:
            unidos[-1][1] = max(unidos[-1][1], b)
        else:
            unidos.append([a, b])
    alto = REBAJE + p.peana_hueco + h + TECHO
    return {"x0": x0 - m, "x1": x1 + m, "fondo": p.profundidad + 2 * m, "alto": alto, "y_letrero": y0,
            "ranuras": unidos, "ranura": h, "ancho": x1 - x0 + 2 * m}


def _cuerpo(md, p, tipo) -> Manifold:
    x0, x1, F, H = md["x0"], md["x1"], md["fondo"], md["alto"]
    m, h, pa, j = p.peana_margen, p.peana_ranura, p.peana_pared, p.peana_holgura
    cuerpo = _caja(x0, 0, x1, F, 0, H)
    techo = H - h - TECHO  # donde termina el hueco
    huecos = [_caja(x0 + pa, pa, x1 - pa, F - pa, REBAJE - 0.01, techo),
              _caja(x0 + pa / 2, pa / 2, x1 - pa / 2, F - pa / 2, -1, REBAJE)]  # rebaje de la tapa
    # ranura: por donde la orilla del letrero toca la franja de abajo
    for a, b in md["ranuras"]:
        huecos.append(_caja(a - j, m - j, b + j, m + p.profundidad + j, H - h, H + 1))
    # el cable baja por atras del letrero y entra por aqui (en el ultimo tramo de ranura, a la derecha)
    a, b = md["ranuras"][-1]
    xc = max(a + 5, b - 12)
    huecos.append(_cil(h + TECHO + 2, 3.5, xc, m + p.profundidad + j + 4, techo - 1))
    # atras, a la derecha: salida del cable o puerto USB-C e interruptor
    zc = REBAJE + p.peana_hueco / 2
    if tipo == "pila":
        usb = g._prisma(box(-5, -2.25, 5, 2.25), 0, pa + 2)  # 10 x 4.5 mm
        huecos.append(usb.rotate([90, 0, 0]).translate([x1 - 25, F + 1, zc]))
        huecos.append(_cil(pa + 2, p.peana_interruptor / 2, 0, 0).rotate([90, 0, 0]).translate([x1 - 50, F + 1, zc]))
    else:
        huecos.append(_cil(pa + 2, 3, 0, 0).rotate([90, 0, 0]).translate([x1 - 25, F + 1, zc]))
    cuerpo = cuerpo - Manifold.batch_boolean(huecos, OpType.Add)
    # postes para los tornillos de la tapa, pegados a las paredes de enfrente y de atras
    postes = [_cil(techo - REBAJE + 0.01, 3.5, x, y, REBAJE) - _cil(13, 1.25, x, y, REBAJE - 1)
              for x, y in _tornillos(md, p)]
    return Manifold.batch_boolean([cuerpo, *postes], OpType.Add)


def _cortes(md, p) -> list[float]:
    n = max(1, math.ceil(md["ancho"] / p.pieza_max))
    return [md["x0"] + k * md["ancho"] / n for k in range(1, n)]


def _tornillos(md, p) -> list[tuple[float, float]]:
    """Posiciones de tornillo: cerca de las esquinas, a cada lado de cada corte y cada ~100 mm."""
    pa, F = p.peana_pared, md["fondo"]
    xs = [md["x0"] + pa + 5, md["x1"] - pa - 5]
    for c in _cortes(md, p):
        xs += [c - 9, c + 9]
    xs.sort()
    llenos = []
    for a, b in zip(xs, xs[1:]):
        llenos.append(a)
        n = max(0, math.ceil((b - a) / 100) - 1)  # un tornillo cada 100 mm como maximo
        llenos += [a + (b - a) * k / (n + 1) for k in range(1, n + 1)]
    llenos.append(xs[-1])
    # se evita poner un poste en el camino del cable / USB / interruptor de atras
    return [(x, y) for x in llenos for y in (pa + 3.5, F - pa - 3.5)
            if not (y > F / 2 and md["x1"] - 60 < x < md["x1"] - 15)]


def _tapa(md, p) -> Manifold:
    pa, j, F = p.peana_pared, p.peana_holgura, md["fondo"]
    tapa = _caja(md["x0"] + pa / 2 + j, pa / 2 + j, md["x1"] - pa / 2 - j, F - pa / 2 - j, 0, REBAJE)
    agujeros = []
    for x, y in _tornillos(md, p):  # pasante + avellanado (la cabeza queda al ras)
        agujeros += [_cil(REBAJE + 2, 1.7, x, y, -1),
                     Manifold.cylinder(1.21, 3.2, 1.7, circular_segments=32).translate([x, y, -0.01])]
    return tapa - Manifold.batch_boolean(agujeros, OpType.Add)


def _tramos(m: Manifold, cortes: list[float], x0: float, x1: float, juego: float) -> list[Manifold]:
    lims = [x0 - 1] + cortes + [x1 + 1]
    salida = []
    for i, (a, b) in enumerate(zip(lims, lims[1:])):
        ga = juego / 2 if i > 0 else 0
        gb = juego / 2 if i < len(lims) - 2 else 0
        trozo = m ^ _caja(a + ga, -50, b - gb, 500, -50, 500)
        if not trozo.is_empty():
            salida.append(trozo)
    return salida


def construir(d: dict, p, tipo: str) -> dict:
    """Tramos de la peana y de la tapa (listos para imprimir) y la peana armada bajo el letrero."""
    md = medidas(d, p)
    cuerpo, tapa = _cuerpo(md, p, tipo), _tapa(md, p)
    cortes = _cortes(md, p)
    paso = md["ancho"] / (len(cortes) + 1)
    cortes_tapa = [md["x0"] + (k - 0.5) * paso for k in range(1, len(cortes) + 2)] if cortes else []
    tramos = _tramos(cuerpo, cortes, md["x0"], md["x1"], p.holgura_union)
    tapas = _tramos(tapa, cortes_tapa, md["x0"], md["x1"], p.holgura_union)
    # para imprimir: la peana boca abajo (el techo con la ranura en la cama), la tapa tal cual
    imprimir = [t.rotate([180, 0, 0]).translate([0, md["fondo"], md["alto"]]) for t in tramos]
    # armada, en coordenadas del letrero (cara en z = profundidad, el letrero acostado)
    armada = (Manifold.compose([cuerpo, tapa])
              .rotate([-90, 0, 0])  # y -> z (fondo), z -> y (alto)
              .translate([0, md["y_letrero"] + p.peana_ranura - md["alto"], 0]))
    b = armada.bounding_box()
    armada = armada.translate([0, 0, p.peana_margen + p.profundidad - b[5]])
    avisos = []
    if tipo == "pila" and md["ancho"] - 2 * p.peana_pared < MIN_PILAS:
        avisos.append(f"La base mide {md['ancho']:.0f} mm: no caben 2 pilas 18650 con su módulo; usa 1 pila "
                      f"o un letrero más ancho")
    return {"tramos": imprimir, "tapas": tapas, "armada": armada, "medidas": md, "avisos": avisos}


def autonomia(tira_m: float, p, pilas: int = 2) -> float:
    """Horas aproximadas con la pila llena, a todo brillo (85 % de eficiencia del modulo).

    `pila_wh` es la energia de las 2 pilas de la peana; la caja trasera lleva 1."""
    consumo = max(tira_m * p.tira_w_m, 0.1)
    return round(p.pila_wh * pilas / 2 * 0.85 / consumo, 1)

