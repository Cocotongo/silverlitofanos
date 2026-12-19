"""Generador de letreros LED tipo neón: texto -> piezas imprimibles (carcasa + cubierta).

Cada letra es un canal (el trazo de la letra) donde va la tira LED, rodeado por una pared.
Encima del canal va una cubierta difusora que asienta en un escalón. El letrero se corta en
piezas que caben en la cama; si el canal cruza el corte, el LED pasa por ahí mismo; si dos
letras solo se tocan por la pared, se abre un túnel en el piso para pasar la tira.

Todas las medidas salen del perfil (ver Perfil): se pueden cambiar si cambia el proveedor de la tira.
"""
import io
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from manifold3d import CrossSection, FillRule, Manifold, OpType
from PIL import Image, ImageDraw
from shapely import affinity
from shapely.ops import polylabel
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, nearest_points, unary_union

FUENTES = Path(__file__).parent / "fuentes"
DENSIDAD_PETG = 1.27  # g/cm3


@dataclass
class Perfil:
    """Medidas de construccion (mm). Las de la tira dependen del proveedor."""
    ancho_tira: float = 10.0       # ancho de la tira LED
    holgura_tira: float = 1.0      # espacio libre a cada lado de la tira en canal y tuneles
    alto_tunel: float = 13.0       # alto del tunel de paso entre letras, desde el piso
    profundidad: float = 50.0      # grosor total del letrero
    base: float = 1.0              # piso (va contra la pared)
    fondo_canal: float = 30.0      # altura donde termina el canal y asienta la cubierta
    pared: float = 9.2             # grosor del contorno alrededor del canal
    escalon: float = 1.2           # ensanche por lado del alojamiento de la cubierta
    tapa_pared: float = 0.9
    tapa_frente: float = 0.4
    tapa_holgura: float = 0.3      # juego entre cubierta y carcasa
    holgura_union: float = 0.2     # juego total entre dos piezas que se juntan
    pieza_max: float = 210.0       # medida maxima de una pieza (cama de 220 mm)
    colgador_diam: float = 9.0
    colgador_largo: float = 15.0
    cable_ancho: float = 10.0
    cable_largo: float = 8.0
    # pinza para el cable: aletas en zigzag junto a la salida; el cable pasa apretado y no jala la soldadura
    pinza_cable: float = 2.8       # hueco por donde pasa el cable (un poco menos que el cable; 0 = sin pinza)
    pinza_alto: float = 6.0        # alto de las aletas desde el piso
    # union entre piezas: cola de milano (macho en la pieza izquierda, hembra en la derecha)
    cola_largo: float = 5.0        # cuanto entra en la otra pieza (0 = sin cola de milano)
    cola_cuello: float = 4.0       # ancho en la linea del corte
    cola_cabeza: float = 6.0       # ancho al fondo
    cola_holgura: float = 0.15     # juego por lado entre macho y hembra (prueba en PLA: 0.15 quedo justa)
    cola_alto: float = 25.0        # desde la parte de atras; no llega al frente para que no se vea
    # estilo perforado: letra caja hueca con agujeritos en el frente y los costados
    perf_agujero: float = 2.5      # lado de cada agujero cuadrado
    perf_paso: float = 5.0         # distancia entre centros de agujeros
    perf_angulo: float = 45.0      # giro de la rejilla (45 = rombos)
    perf_pared: float = 1.6        # pared de la caja
    perf_frente: float = 1.6       # grosor del frente perforado
    perf_tapa: float = 2.0         # grosor de la tapa trasera
    perf_costados: float = 1.0     # 1 = agujeros tambien en los costados, 0 = solo en el frente
    # retroiluminado y LED doble (usan tambien perf_pared y perf_frente)
    retro_separacion: float = 20.0  # de la pared a la caja: lo que da el halo
    retro_poste: float = 10.0       # diametro de los postes / separadores
    retro_perno: float = 4.0        # agujero del perno en el poste (y espiga del separador)
    retro_cubierta: float = 1.2     # grosor de la cubierta traslucida (LED doble)
    # colgador de bola (engate esferico): bola en la pared, soquete atras del letrero
    bola_diam: float = 10.0        # diametro de la bola
    bola_holgura: float = 0.2      # juego entre la bola y la cavidad
    bola_boca: float = 8.8         # boca del soquete (menor que la bola: lo que aprieta)
    bola_pared: float = 2.0        # pared del soquete
    bola_cuello: float = 6.0       # diametro del cuello de la bola
    bola_base: float = 30.0        # diametro de las bases
    # peana (base para pararlo en un mueble), con o sin pila recargable
    peana_margen: float = 10.0     # lo que sobresale la peana alrededor del letrero
    peana_ranura: float = 8.0      # cuanto entra el letrero en la peana
    peana_pared: float = 2.4       # paredes de la peana
    peana_hueco: float = 24.0      # alto libre adentro (porta pilas 2x18650 mide ~21 mm)
    peana_holgura: float = 0.3     # juego de la ranura y de la tapa
    peana_interruptor: float = 12.0  # diametro del agujero del interruptor
    pila_wh: float = 22.0          # energia de las pilas (2 x 18650 de 3000 mAh = 22 Wh)
    tira_w_m: float = 5.0          # consumo de la tira de 5 V por metro (W)

    @property
    def ancho_minimo(self) -> float:
        return self.ancho_tira + 2 * self.holgura_tira


def fuentes() -> list[str]:
    return sorted(p.stem for p in FUENTES.glob("*.ttf"))


def fuentes_detalle() -> list[dict]:
    """Cada fuente con su nombre bonito y que tipo de letra es (de fuentes/fuentes.json)."""
    import json
    info = json.loads((FUENTES / "fuentes.json").read_text(encoding="utf-8"))
    return [{"id": f, "nombre": info.get(f, {}).get("nombre", f.replace("-Regular", "")),
             "tipo": info.get(f, {}).get("tipo", "")} for f in fuentes()]


# ---------------------------------------------------------------- texto -> poligonos

class _Aplanar(BasePen):
    """Convierte los contornos de una letra en listas de puntos (curvas muestreadas)."""

    def __init__(self, glyphset, pasos=12):
        super().__init__(glyphset)
        self.anillos, self.actual, self.pasos = [], [], pasos

    def _moveTo(self, p):
        self.actual = [p]

    def _lineTo(self, p):
        self.actual.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = np.array(self.actual[-1])
        t = np.linspace(0, 1, self.pasos + 1)[1:, None]
        pts = ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * np.array(p3)
        self.actual.extend(map(tuple, pts))

    def _qCurveToOne(self, p1, p2):
        p0 = np.array(self.actual[-1])
        t = np.linspace(0, 1, self.pasos + 1)[1:, None]
        pts = ((1 - t) ** 2) * p0 + 2 * (1 - t) * t * np.array(p1) + t ** 2 * np.array(p2)
        self.actual.extend(map(tuple, pts))

    def _closePath(self):
        if len(self.actual) > 2:
            self.anillos.append(self.actual)
        self.actual = []

    _endPath = _closePath


def letras(texto: str, fuente: str, altura: float) -> list[list[Polygon]]:
    """Devuelve, por palabra, la forma de cada letra en mm (altura = alto de las mayusculas)."""
    if fuente.startswith("logo:"):  # el logo SVG del cliente en lugar del texto
        from . import logo
        ident, _, engrosar = fuente[5:].partition("@")  # "logo:<id>@<mm>" = logo engrosado
        return logo.formas(ident, altura, float(engrosar or 0))
    ruta = FUENTES / f"{fuente}.ttf"
    if not ruta.exists():
        raise ValueError(f"Fuente desconocida: {fuente}")
    f = TTFont(str(ruta))
    cmap, gs, hmtx = f.getBestCmap(), f.getGlyphSet(), f["hmtx"]
    os2 = f["OS/2"] if "OS/2" in f else None
    cap = getattr(os2, "sCapHeight", 0) or 0.7 * f["head"].unitsPerEm
    esc = altura / cap
    palabras, x = [], 0.0
    for palabra in texto.split():
        actual = []
        for ch in palabra:
            nombre = cmap.get(ord(ch))
            if nombre is None:
                raise ValueError(f"La fuente {fuente} no tiene la letra «{ch}»")
            pen = _Aplanar(gs)
            gs[nombre].draw(pen)
            forma = Polygon()
            for anillo in pen.anillos:  # par-impar: los contornos internos son huecos
                forma = forma.symmetric_difference(Polygon(anillo).buffer(0))
            if not forma.is_empty:
                actual.append(affinity.scale(affinity.translate(forma, x), esc, esc, origin=(0, 0)))
            x += hmtx[nombre][0]
        palabras.append(actual)
        x += hmtx[cmap[ord(" ")]][0] if ord(" ") in cmap else 0.3 * f["head"].unitsPerEm
    return palabras


# ---------------------------------------------------------------- 2D -> 3D

def _poligonos(g):
    if g.is_empty:
        return []
    return [p for p in (g.geoms if hasattr(g, "geoms") else [g]) if isinstance(p, Polygon) and p.area > 0.01]


def _seccion(g) -> CrossSection:
    anillos = []
    for p in _poligonos(g):
        p = orient(p, 1.0)
        anillos.append(np.asarray(p.exterior.coords)[:-1])
        anillos.extend(np.asarray(r.coords)[:-1] for r in p.interiors)
    return CrossSection(anillos, FillRule.EvenOdd) if anillos else CrossSection()


def _prisma(g, z0, z1) -> Manifold:
    s = _seccion(g)
    if s.is_empty() or z1 <= z0:
        return Manifold()
    return s.extrude(z1 - z0).translate((0, 0, z0))


def stl_bytes(m: Manifold) -> bytes:
    malla = m.to_mesh()
    v = np.asarray(malla.vert_properties)[:, :3].astype(np.float32)
    tri = v[np.asarray(malla.tri_verts)]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    datos = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    datos["n"], datos["v"] = n, tri
    return b"SilVer letrero".ljust(80, b" ") + np.uint32(len(tri)).tobytes() + datos.tobytes()


# ---------------------------------------------------------------- diseno

def _tuneles(canales: list[Polygon], ancho: float):
    """Une cada letra con la siguiente cuando sus canales no se tocan."""
    barras = []
    for a, b in zip(canales, canales[1:]):
        if a.buffer(0.05).intersects(b):
            continue
        pa, pb = nearest_points(a, b)
        # entra un poco en cada canal para que el paso quede abierto
        d = np.array([pb.x - pa.x, pb.y - pa.y])
        d = d / (np.linalg.norm(d) or 1)
        ini = (pa.x - d[0] * ancho / 2, pa.y - d[1] * ancho / 2)
        fin = (pb.x + d[0] * ancho / 2, pb.y + d[1] * ancho / 2)
        barras.append(LineString([ini, fin]).buffer(ancho / 2, cap_style="flat"))
    return unary_union(barras) if barras else Polygon()


def _cortes(contorno, x0, x1, maximo, evitar):
    """Elige donde cortar en vertical para que ninguna pieza pase de `maximo` de ancho.

    Reparte el ancho en el menor numero de piezas posible y, cerca de cada reparto parejo, busca la
    linea que cruza menos material y no pasa por un tunel (asi no quedan piezas diminutas al final).
    """
    alto = contorno.bounds[3] - contorno.bounds[1] + 10
    y0 = contorno.bounds[1] - 5
    n = int(np.ceil((x1 - x0) / (maximo - 1)))
    for n in range(n, n + 4):
        seg = (x1 - x0) / n
        cortes, inicio = [], x0
        for k in range(1, n):
            lo = max(inicio + 0.6 * seg, x1 - (n - k) * (maximo - 1))
            hi = min(inicio + maximo - 1, x1 - (n - k) * 0.6 * seg)
            mejor = None
            for x in np.arange(lo, hi + 0.01, 1.0):
                linea = box(x - 0.05, y0, x + 0.05, y0 + alto)
                if linea.intersects(evitar):
                    continue
                costo = linea.intersection(contorno).area
                if mejor is None or costo < mejor[0]:
                    mejor = (costo, x)
            if mejor is None:
                break
            cortes.append(mejor[1])
            inicio = mejor[1]
        else:
            return cortes
    raise ValueError("No encontré dónde cortar las piezas; prueba con letras más chicas o pieza_max mayor")


def _colgador(pieza, p: Perfil):
    """Ojo de cerradura en el piso, en la zona mas holgada de la mitad de arriba de la pieza."""
    b = pieza.bounds
    arriba = pieza.intersection(box(b[0], (b[1] + b[3]) / 2, b[2], b[3]))
    zona = max(_poligonos(arriba) or _poligonos(pieza), key=lambda q: q.area)
    c = polylabel(zona, tolerance=0.5)
    r = p.colgador_diam / 2
    ranura = LineString([(c.x, c.y), (c.x, c.y + p.colgador_largo - p.colgador_diam)]).buffer(r / 2, cap_style="round")
    forma = Point(c.x, c.y).buffer(r).union(ranura)
    return forma if pieza.buffer(-1).contains(forma) else Polygon()


ESTILOS = {"relleno": "Relleno (la letra completa se ilumina)", "neon": "Neón (tubo de ancho fijo que sigue el trazo)",
           "perforado": "Perforado (letra caja con agujeritos por donde sale la luz)",
           "retro": "Retroiluminado (frente opaco, halo de luz en la pared)",
           "doble": "LED doble (frente iluminado y halo en la pared)"}
CAJA = {"perforado", "retro", "doble"}  # letra caja: se disenan como el perforado


def delgados(canal, p: Perfil):
    """Zonas del trazo donde no cabe la tira con su holgura (sin contar las puntitas de las letras)."""
    r = p.ancho_minimo / 2
    resto = canal.difference(canal.buffer(-r).buffer(r + 0.01))
    return unary_union([q for q in _poligonos(resto) if q.area > max(20.0, p.ancho_minimo ** 2 * 0.15)])


def _esqueleto(forma, paso=0.25):
    """Linea central de una forma (para el estilo neon): esqueleto de la imagen, convertido a segmentos."""
    from skimage.morphology import skeletonize

    x0, y0, x1, y1 = forma.bounds
    x0, y0 = x0 - 2, y0 - 2
    W, H = int((x1 - x0) / paso) + 5, int((y1 - y0) / paso) + 5
    img = Image.new("1", (W, H), 0)
    dib = ImageDraw.Draw(img)
    a_px = lambda cs: [((x - x0) / paso, (y - y0) / paso) for x, y in cs]  # noqa: E731
    for q in _poligonos(forma):
        dib.polygon(a_px(q.exterior.coords), fill=1)
        for r in q.interiors:
            dib.polygon(a_px(r.coords), fill=0)
    esq = skeletonize(np.ascontiguousarray(np.array(img.convert("L")) > 0))
    # quita ramitas sueltas cerca de las esquinas: recorta las puntas unas vueltas
    vecinos = lambda m: sum(np.roll(np.roll(m, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)  # noqa: E731
                            if dy or dx)
    for _ in range(int(3 / paso)):
        n = vecinos(esq.astype(np.uint8))
        esq &= ~(n <= 1)
    ys, xs = np.nonzero(esq)
    pts = set(zip(ys.tolist(), xs.tolist()))
    segs = []
    for y, x in pts:
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            if (y + dy, x + dx) in pts:
                segs.append([(x0 + x * paso, y0 + y * paso), (x0 + (x + dx) * paso, y0 + (y + dy) * paso)])
    from shapely.geometry import MultiLineString
    # une los segmentos en trazos y quita el escalonado de los pixeles
    return linemerge(MultiLineString(segs)).simplify(paso * 1.5) if segs else MultiLineString()


def _canal_neon(formas, p: Perfil):
    """Tubo de ancho fijo (tira + holgura) que sigue la linea central de cada letra."""
    r = p.ancho_minimo / 2
    return unary_union([_esqueleto(f).buffer(r, quad_segs=8) for f in formas])


def disenar(texto: str, fuente: str, altura: float, p: Perfil, estilo: str = "relleno") -> dict:
    """Calcula el diseno en 2D: canales, contornos, tuneles y cortes. Sin 3D (rapido)."""
    if p.fondo_canal <= p.base + 1 or p.fondo_canal >= p.profundidad:
        raise ValueError("fondo_canal debe quedar entre la base y la profundidad")
    if estilo not in ESTILOS:
        raise ValueError(f"Estilo desconocido: {estilo}")
    if estilo in CAJA:
        from . import perforado
        return perforado.disenar(texto, fuente, altura, p, estilo)
    advertencias, palabras, n_delgados = [], [], 0
    ancho_tunel = p.ancho_minimo
    for formas in letras(texto, fuente, altura):
        if not formas:
            continue
        if estilo == "neon":
            canal, delgado = _canal_neon(formas, p), Polygon()
        else:
            canal = unary_union(formas)
            delgado = delgados(canal, p)
            n_delgados += len(_poligonos(delgado))
        grupos = sorted(_poligonos(canal), key=lambda q: q.bounds[0])
        tuneles = _tuneles(grupos, ancho_tunel)
        contorno = unary_union([canal.buffer(p.pared), tuneles.buffer(p.pared)])
        palabras.append({"canal": canal, "tuneles": tuneles, "contorno": contorno, "delgado": delgado})
    if not palabras:
        raise ValueError("El texto está vacío")
    if n_delgados:
        n = n_delgados
        advertencias.append(f"{n} zona{'s' if n > 1 else ''} del trazo mide{'n' if n > 1 else ''} menos de "
                            f"{p.ancho_minimo:g} mm (tira + holgura) y la tira no cabe (en rojo en la vista previa): "
                            f"sube el alto de letra, usa otra fuente o el estilo neón")
    # las palabras que se tocan por la pared se juntan; si no, quedan separadas (el cable brinca)
    piezas = []
    for w in palabras:
        b = w["contorno"].bounds
        if b[3] - b[1] > p.pieza_max:
            raise ValueError(f"El letrero mide {b[3] - b[1]:.0f} mm de alto y la pieza máxima es {p.pieza_max:g} mm")
        cortes = _cortes(w["contorno"], b[0], b[2], p.pieza_max - p.cola_largo, w["tuneles"].buffer(1))
        lims = [b[0] - 1] + cortes + [b[2] + 1]
        trozos = []
        for i, (xa, xb) in enumerate(zip(lims, lims[1:])):
            ga = p.holgura_union / 2 if i > 0 else 0
            gb = p.holgura_union / 2 if i < len(lims) - 2 else 0
            caja = box(xa + ga, b[1] - 1, xb - gb, b[3] + 1)
            trozos.append({"caja": caja, "contorno": w["contorno"].intersection(caja)})
        trozos[-1]["cable"] = True
        for izq, der in zip(trozos, trozos[1:]):
            ci, cd, n = _colas(w, izq["caja"].bounds[2], der["caja"].bounds[0], p)
            for t, c in ((izq, ci), (der, cd)):
                t["machos"] = unary_union([t.get("machos", Polygon()), c["machos"]])
                t["hembras"] = unary_union([t.get("hembras", Polygon()), c["hembras"]])
            if n == 0 and p.cola_largo > 0:
                advertencias.append("Hay un corte sin espacio para cola de milano; esa unión va solo pegada")
        for t in trozos:
            t.update(palabra=w)
        piezas.extend(trozos)
    return {"palabras": palabras, "piezas": piezas, "advertencias": list(dict.fromkeys(advertencias))}


def _colas(w, xa, xb, p: Perfil):
    """Colas de milano en cada tramo de pared que cruza el corte entre xa (pieza izq.) y xb (der.).

    Devuelve, para la pieza izquierda y la derecha, sus machos y hembras en 2D, y cuantas colas caben.
    """
    vacio = {"machos": Polygon(), "hembras": Polygon()}
    if p.cola_largo <= 0:
        return vacio, dict(vacio), 0
    x = (xa + xb) / 2
    # bajo el asiento de la cubierta la pared es el contorno menos el canal (y los tuneles abajo)
    hueco = unary_union([w["canal"], w["tuneles"]]).buffer(0.8)
    pared = w["contorno"].difference(hueco)
    b = w["contorno"].bounds
    linea = LineString([(x, b[1] - 1), (x, b[3] + 1)]).intersection(pared)
    machos, hembras = [], []
    lado_der = box(xb, b[1] - 1, xb + 100, b[3] + 1)
    lado_izq = box(xa - 100, b[1] - 1, xa, b[3] + 1)
    for seg in (linea.geoms if hasattr(linea, "geoms") else [linea]):
        margen = p.cola_cabeza / 2 + p.cola_holgura + 0.2
        if seg.is_empty or seg.length < 2 * margen:
            continue
        lo, hi = seg.bounds[1] + margen, seg.bounds[3] - margen
        medio = (lo + hi) / 2
        # prueba posiciones desde el centro del tramo, y el macho hacia la derecha o hacia la izquierda
        for yc in sorted(np.arange(lo, hi + 0.01, 0.5), key=lambda y: abs(y - medio)):
            hecho = False
            for sentido in (1, -1):
                punta = x + sentido * p.cola_largo
                cola = Polygon([(x, yc - p.cola_cuello / 2), (punta, yc - p.cola_cabeza / 2),
                                (punta, yc + p.cola_cabeza / 2), (x, yc + p.cola_cuello / 2)])
                hembra = cola.buffer(p.cola_holgura, join_style="mitre")
                destino, origen = (lado_der, lado_izq) if sentido == 1 else (lado_izq, lado_der)
                # la hembra tiene que quedar rodeada de pared en la otra pieza
                if not pared.buffer(-0.2).contains(hembra.intersection(destino)):
                    continue
                borde = xa if sentido == 1 else xb
                cuello = box(min(borde, x) - 0.5, yc - p.cola_cuello / 2, max(borde, x) + 0.5, yc + p.cola_cuello / 2)
                machos.append((sentido, unary_union([cola, cuello]).buffer(0)))
                hembras.append((sentido, hembra.intersection(destino.buffer(0.01))))
                hecho = True
                break
            if hecho:
                break
    # sentido 1: macho en la pieza izquierda; -1: macho en la derecha
    return ({"machos": unary_union([m for s, m in machos if s == 1]), "hembras": unary_union([h for s, h in hembras if s == -1])},
            {"machos": unary_union([m for s, m in machos if s == -1]), "hembras": unary_union([h for s, h in hembras if s == 1])},
            len(machos))


def _cable(canal, pieza, p: Perfil):
    """Hueco en el piso para sacar el cable: al final del canal (lo mas a la derecha)."""
    c = canal.intersection(pieza)
    if c.is_empty:
        return Polygon()
    b = c.bounds
    final = c.intersection(box(b[2] - p.cable_largo * 2, b[1], b[2], b[3]))
    centro = polylabel(max(_poligonos(final) or _poligonos(c), key=lambda q: q.area), tolerance=0.3)
    return box(centro.x - p.cable_largo / 2, centro.y - p.cable_ancho / 2,
               centro.x + p.cable_largo / 2, centro.y + p.cable_ancho / 2).intersection(c.buffer(-0.6))


PINZA_ALETAS, PINZA_GRUESO = 3, 2.0


def _pinza(cavidad, salida, p: Perfil):
    """Aletas alternadas (una pegada a cada pared) alrededor de la salida del cable.

    Cada aleta es un arco con centro en la salida, asi cruza el canal aunque vaya en curva o en
    diagonal. El cable se mete en zigzag entre ellas: queda apretado y, si alguien lo jala, la
    fuerza la aguantan las aletas y no la soldadura de la tira."""
    import math
    if p.pinza_cable <= 0 or salida.is_empty or cavidad.is_empty:
        return Polygon()
    c = salida.centroid
    sx0, sy0, sx1, sy1 = salida.bounds
    r0 = math.hypot(sx1 - sx0, sy1 - sy0) / 2 + 2.5
    paso = PINZA_GRUESO + max(2 * p.pinza_cable, 5.0)
    r_max = r0 + (PINZA_ALETAS - 1) * paso
    cerca = [q for q in _poligonos(cavidad.intersection(c.buffer(r_max + 4))) if q.intersects(salida)]
    if not cerca:
        return Polygon()
    trozo = cerca[0]
    # empezamos a medir el arco del lado contrario a donde sigue el canal: asi ningun arco se parte
    resto = trozo.difference(c.buffer(r0))
    if resto.is_empty:
        return Polygon()
    th0 = math.atan2(resto.centroid.y - c.y, resto.centroid.x - c.x) + math.pi
    pared = trozo.buffer(0.6)  # las aletas entran un poco en la pared para quedar soldadas a ella
    aletas = []
    for k in range(PINZA_ALETAS):
        r = r0 + k * paso
        circulo = LineString([(c.x + r * math.cos(th0 + 2 * math.pi * i / 180),
                               c.y + r * math.sin(th0 + 2 * math.pi * i / 180)) for i in range(181)])
        cruce = circulo.intersection(pared)
        arcos = [ln for ln in getattr(cruce, "geoms", [cruce])
                 if isinstance(ln, LineString) and p.pinza_cable + 3 < ln.length < 3 * p.ancho_minimo + 20]
        if not arcos:
            return Polygon() if k < 2 else unary_union(aletas).buffer(0)
        for ln in arcos:
            punta = Point(ln.coords[0] if k % 2 == 0 else ln.coords[-1])  # el hueco cambia de lado
            aleta = ln.buffer(PINZA_GRUESO / 2, cap_style=2).intersection(pared)
            aletas.append(aleta.difference(punta.buffer(p.pinza_cable + 0.6)))
    return unary_union(aletas).buffer(0)


def _gramos(m: Manifold, cascara=0.85, relleno=0.15) -> float:
    """Peso aproximado ya impreso: cascara (paredes y tapas) + relleno."""
    v_cascara = min(m.surface_area() * cascara, m.volume())
    return (v_cascara + (m.volume() - v_cascara) * relleno) / 1000 * DENSIDAD_PETG


def construir(d: dict, p: Perfil):
    """Arma en 3D cada pieza (carcasa) y su cubierta."""
    if d.get("estilo") == "perforado":
        from . import perforado
        return perforado.construir(d, p)
    if d.get("estilo") in ("retro", "doble"):
        from . import retro
        return retro.construir(d, p)
    salida = []
    for i, t in enumerate(d["piezas"], 1):
        w, caja = t["palabra"], t["caja"]
        contorno = t["contorno"]
        canal = w["canal"].intersection(caja)
        alojamiento = w["canal"].buffer(p.escalon).intersection(caja)
        tunel = w["tuneles"].intersection(caja)
        carcasa = _prisma(contorno, 0, p.profundidad)
        huecos = [_prisma(canal, p.base, p.fondo_canal + 0.01),
                  _prisma(alojamiento, p.fondo_canal, p.profundidad + 1),
                  _prisma(tunel, p.base, p.base + p.alto_tunel),
                  _prisma(_colgador(contorno, p), -1, p.base + 0.01)]
        pinza = Polygon()
        if t.get("cable"):
            salida_cable = _cable(w["canal"], caja, p)
            huecos.append(_prisma(salida_cable, -1, p.base + 0.01))
            pinza = _pinza(canal, salida_cable, p)
        if t.get("hembras") is not None and not t["hembras"].is_empty:
            huecos.append(_prisma(t["hembras"], -1, p.cola_alto + p.cola_holgura))
        carcasa = carcasa - Manifold.batch_boolean([h for h in huecos if not h.is_empty()], OpType.Add)
        if t.get("machos") is not None and not t["machos"].is_empty:
            carcasa = carcasa + _prisma(t["machos"], 0, p.cola_alto)
        if not pinza.is_empty:
            carcasa = carcasa + _prisma(pinza, p.base - 0.01, p.base + p.pinza_alto)
        ext = w["canal"].buffer(p.escalon - p.tapa_holgura)
        inter = w["canal"].buffer(p.escalon - p.tapa_holgura - p.tapa_pared)
        cubierta = (_prisma(ext.intersection(caja), p.fondo_canal, p.profundidad)
                    - _prisma(inter.intersection(caja), p.fondo_canal + p.tapa_frente, p.profundidad + 1))
        salida.append({"n": i, "carcasa": carcasa, "cubierta": cubierta, "contorno": contorno,
                       "montaje": [("carcasa", carcasa), ("cubierta", cubierta)]})
    return salida


def caja_medidas(p: Perfil) -> tuple[float, float]:
    from . import caja_pila
    return caja_pila._exterior(p)[:2]


def vista_previa(d: dict, ruta, escala=2.0, peana=None, caja=None):
    """Vista de frente: canal encendido, contorno, cortes y colas de milano (y la peana, si va)."""
    todo = unary_union([w["contorno"] for w in d["palabras"]])
    if d.get("estilo") in ("retro", "doble"):
        todo = todo.buffer(14)  # cabe el halo
    if peana:
        abajo = peana["y_letrero"] + peana["ranura"] - peana["alto"]
        frente_peana = box(peana["x0"], abajo, peana["x1"], peana["y_letrero"] + peana["ranura"])
        todo = unary_union([todo, frente_peana])
    x0, y0, x1, y1 = todo.bounds
    m = 20
    W, H = int((x1 - x0) * escala + 2 * m), int((y1 - y0) * escala + 2 * m)
    img = Image.new("RGB", (W, H), (22, 22, 26))
    dib = ImageDraw.Draw(img)
    tx = lambda xy: [((x - x0) * escala + m, H - ((y - y0) * escala + m)) for x, y in xy]  # noqa: E731

    def pinta(g, color, borde=None):
        for q in _poligonos(g):
            dib.polygon(tx(q.exterior.coords), fill=color, outline=borde)
            for r in q.interiors:
                dib.polygon(tx(r.coords), fill=(22, 22, 26))

    estilo = d.get("estilo")
    if peana:
        pinta(frente_peana, (88, 84, 78))
    if estilo in CAJA:
        for w in d["palabras"]:
            if estilo != "perforado":  # halo en la pared
                for k, tono in ((14, (70, 52, 30)), (9, (130, 92, 45)), (4, (210, 150, 70))):
                    pinta(w["contorno"].buffer(k), tono)
            pinta(w["contorno"], (255, 238, 210) if estilo == "doble" else (40, 40, 46))
            pinta(w["agujeros"], (255, 226, 170))
            pinta(w.get("delgado", Polygon()), (230, 60, 60))
    for w in ([] if estilo in CAJA else d["palabras"]):
        pinta(w["contorno"], (60, 60, 66))
        pinta(w["canal"].buffer(2), (255, 190, 120))  # brillo
        pinta(w["canal"], (255, 238, 210))
        pinta(w["tuneles"].difference(w["canal"]), (130, 110, 90))
        pinta(w.get("delgado", Polygon()), (230, 60, 60))
    for t, sig in zip(d["piezas"], d["piezas"][1:]):
        if t["palabra"] is not sig["palabra"] or sig["caja"].bounds[0] - t["caja"].bounds[2] > 1:
            continue
        x = t["caja"].bounds[2]
        dib.line(tx([(x, y0 - 3), (x, y1 + 3)]), fill=(90, 160, 255), width=2)
        if t.get("machos") is not None:
            pinta(t["machos"], (90, 160, 255))
    if caja:  # la caja de pila va atras: se marca su contorno
        cx, cy, cl, cw = caja
        dib.rectangle(_rect(tx([(cx, cy), (cx + cl, cy + cw)])), outline=(120, 200, 255), width=2)
    img.save(ruta, "PNG")


def _rect(pts):
    (ax, ay), (bx, by) = pts
    return [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]


def _medidas(d, p: Perfil) -> dict:
    todo = unary_union([w["contorno"] for w in d["palabras"]]).bounds
    medidas = [(round(t["contorno"].bounds[2] - t["contorno"].bounds[0]),
                round(t["contorno"].bounds[3] - t["contorno"].bounds[1])) for t in d["piezas"]]
    return {"medidas": f"{todo[2] - todo[0]:.0f} x {todo[3] - todo[1]:.0f} x {p.profundidad:g} mm",
            "piezas": len(d["piezas"]), "medidas_piezas": [f"{a} x {b}" for a, b in medidas],
            "advertencias": d["advertencias"]}


GRAMOS_POR_METRO = DENSIDAD_PETG * np.pi * 0.0875 ** 2 * 100  # filamento de 1.75 mm


def _metros_tira(d, p: Perfil) -> float:
    """Largo aproximado de tira LED: por el centro del canal, o por la orilla interior en perforado."""
    total = 0.0
    for w in d["palabras"]:
        if d.get("estilo") in CAJA:
            dentro = w["canal"].buffer(-(p.perf_pared + p.ancho_tira / 2 + 1))
            total += sum(q.exterior.length for q in _poligonos(dentro)) * (2 if d["estilo"] == "doble" else 1)
        else:
            total += _esqueleto(w["canal"]).length + sum(q.length for q in _poligonos(w["tuneles"])) / 2
    return total / 1000


def cotizacion(d, p: Perfil, piezas) -> dict:
    """Datos para cotizar: peso, filamento, tira LED e impresiones."""
    from . import camas
    gramos = sum(_gramos(pz[k]) for pz in piezas for k in camas.PARTES if pz.get(k) is not None)
    return {"gramos": round(gramos), "filamento_m": round(gramos / GRAMOS_POR_METRO, 1),
            "tira_m": round(_metros_tira(d, p), 2), "impresiones": camas.cuantas(piezas, p.pieza_max + 10)}


def _con_base(d, p: Perfil, piezas, base: str) -> tuple[dict, dict | None]:
    """Datos de la peana (si va): medidas, peso, autonomia de la pila y avisos."""
    if base == "ninguna":
        return {}, None
    from . import peana
    if base == "caja":
        from . import caja_pila
        cb = caja_pila.construir(d, p)
        partes = [cb["caja"], cb["tapa"], *cb["patas"]]
        datos = {"base": base, "base_medidas": cb["medidas"], "base_gramos": round(sum(_gramos(m) for m in partes)),
                 "base_piezas": len(partes), "autonomia_h": peana.autonomia(_metros_tira(d, p), p, pilas=1)}
        d["advertencias"] = d["advertencias"] + cb["avisos"]
        return datos, {"caja": cb, "medidas": None, "armada": cb["armada"],
                       "camas": [("caja_pila", [cb["caja"]]), ("tapa_caja", [cb["tapa"]]), ("patas", cb["patas"])]}
    pb = peana.construir(d, p, base)
    pb["camas"] = [("base", pb["tramos"]), ("tapa_base", pb["tapas"])]
    md = pb["medidas"]
    datos = {"base": base, "base_medidas": f"{md['ancho']:.0f} x {md['fondo']:.0f} x {md['alto']:.0f} mm",
             "base_gramos": round(sum(_gramos(m) for m in pb["tramos"] + pb["tapas"])),
             "base_piezas": len(pb["tramos"]) + len(pb["tapas"])}
    if base == "pila":
        datos["autonomia_h"] = peana.autonomia(_metros_tira(d, p), p)
    d["advertencias"] = d["advertencias"] + pb["avisos"]
    return datos, pb


def _total(r: dict, datos_base: dict) -> dict:
    if datos_base:
        r = {**r, **datos_base, "gramos": r["gramos"] + datos_base["base_gramos"]}
        r["filamento_m"] = round(r["gramos"] / GRAMOS_POR_METRO, 1)
    return r


def revisar(texto: str, fuente: str, altura: float, perfil: Perfil, estilo: str = "relleno",
            base: str = "ninguna") -> dict:
    """Medidas, piezas, avisos y datos para cotizar, para mostrarlos antes de generar."""
    d = disenar(texto, fuente, altura, perfil, estilo)
    piezas = construir(d, perfil)
    datos_base, _ = _con_base(d, perfil, piezas, base)
    return _total({**_medidas(d, perfil), **cotizacion(d, perfil, piezas)}, datos_base)


def generar(texto: str, fuente: str, altura: float, perfil: Perfil, carpeta: Path, estilo: str = "relleno",
            base: str = "ninguna") -> dict:
    d = disenar(texto, fuente, altura, perfil, estilo)
    piezas = construir(d, perfil)
    datos_base, pb = _con_base(d, perfil, piezas, base)
    d["base"] = base
    zip_ruta = carpeta / "letrero.zip"
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        from . import camas
        nombres, camas_n = NOMBRES.get(estilo, (("carcasa", "cubierta"), ("carcasa", "cubierta")))
        for pz in piezas:
            for clave, nombre in zip(camas.PARTES, nombres):
                if pz.get(clave) is not None:
                    z.writestr(f"pieza{pz['n']:02d}_{nombre}.stl", stl_bytes(pz[clave]))
            # como queda armado, para la vista 3D
            for nombre, m in pz.get("montaje", []):
                z.writestr(f"montaje/pieza{pz['n']:02d}_{nombre}.stl", stl_bytes(m))
        # las mismas piezas ya acomodadas en la cama: un STL por impresion
        cama = perfil.pieza_max + 10
        lista = camas.camas_de(piezas, cama, camas_n)
        if pb:
            if base == "caja":
                z.writestr("base/caja_pila.stl", stl_bytes(pb["caja"]["caja"]))
                z.writestr("base/tapa_caja.stl", stl_bytes(pb["caja"]["tapa"]))
                if pb["caja"]["patas"]:
                    z.writestr("base/pata.stl", stl_bytes(pb["caja"]["patas"][0]))
            else:
                for k, m in enumerate(pb["tramos"], 1):
                    z.writestr(f"base/base{k:02d}_boca_abajo.stl", stl_bytes(m))
                for k, m in enumerate(pb["tapas"], 1):
                    z.writestr(f"base/tapa{k:02d}.stl", stl_bytes(m))
            z.writestr("montaje/base.stl", stl_bytes(pb["armada"]))
            z.writestr("base/LEEME.txt", LEEME_BASE[base])
            for nombre, mallas in pb["camas"]:
                if not mallas:
                    continue
                lista += camas.camas_de([{"n": k, "carcasa": m} for k, m in enumerate(mallas, 1)], cama, (nombre,))
        for k, c in enumerate(lista, 1):
            z.writestr(f"camas/cama{k:02d}_{c['nombre']}.stl", stl_bytes(c["malla"]))
        z.writestr("camas/LEEME.txt", "\n".join(
            f"cama{k:02d}_{c['nombre']}.stl: piezas {', '.join(map(str, c['piezas']))}" for k, c in enumerate(lista, 1))
            + f"\nCada archivo ya trae sus piezas acomodadas en una cama de {cama:g} x {cama:g} mm.\n")
        z.writestr("perfil.txt", "\n".join(f"{k}: {v}" for k, v in asdict(perfil).items()))
        if perfil.pinza_cable > 0 and estilo not in ("retro", "doble"):
            z.writestr("CABLE.txt", LEEME_CABLE.format(c=perfil.pinza_cable, a=perfil.pinza_alto))
    caja = pb["caja"]["lugar"] + caja_medidas(perfil) if base == "caja" else None
    vista_previa(d, carpeta / "previa.png", peana=pb and pb["medidas"], caja=caja)
    camas.imagen(lista, cama, carpeta / "camas.png")
    return {**_total({**_medidas(d, perfil), **cotizacion(d, perfil, piezas)}, datos_base),
            "estilo": estilo, "perfil": asdict(perfil),
            "camas": [{"archivo": f"cama{k:02d}_{c['nombre']}.stl", "parte": c["parte"], "piezas": c["piezas"]}
                      for k, c in enumerate(lista, 1)]}


# nombre de cada parte por estilo: en las piezas sueltas y en las camas
NOMBRES = {"perforado": (("frente_boca_abajo", "tapa"), ("frente", "tapa")),
           "retro": (("frente_boca_abajo", None), ("frente", None)),
           "doble": (("cuerpo", "cubierta", "separadores"), ("cuerpo", "cubierta", "separadores"))}


LEEME_CABLE = (
    "Pinza para el cable\n"
    "La pieza que trae la salida del cable tiene aletas en arco alrededor del agujero ({a:g} mm de alto).\n"
    "1. Termina la tira antes de las aletas (unos 3 cm antes de la salida).\n"
    "2. Suelda el cable, ponle termofil sobre la soldadura y una gota de silicon caliente encima.\n"
    "3. Mete el cable en zigzag entre las aletas, apretado (hueco de {c:g} mm), y sacalo por el agujero.\n"
    "Asi, si alguien jala el cable, la fuerza la aguantan las aletas y no la soldadura.\n"
    "Si tu cable no entra o queda flojo, cambia «Pinza del cable: hueco» en el perfil LED (0 = sin pinza).\n")


LEEME_BASE = {
    "peana": ("Peana con cable\n"
              "base*_boca_abajo.stl: se imprimen asi, con la ranura en la cama (sin soportes).\n"
              "tapa*.stl: la tapa de abajo. Si son varias, cada una une dos tramos de la base.\n"
              "Pega los tramos, atornilla la tapa (tornillos de 3 mm, cabeza plana) y pega el letrero en la ranura.\n"
              "El cable baja por atras del letrero, entra por el agujero junto a la ranura y sale por atras.\n"),
    "caja": ("Caja de pila atras del letrero\n"
             "caja_pila.stl: se imprime con la cara plana en la cama (sin soportes). Se pega atras del letrero,\n"
             "donde marca el recuadro azul de la vista previa, con el puerto USB-C y el interruptor hacia abajo.\n"
             "tapa_caja.stl: va del lado de la pared, con 4 tornillos de 3 mm cabeza plana. Sus dos ojos de\n"
             "cerradura sirven para colgar el letrero (2 tornillos en la pared, a la distancia de los ojos).\n"
             "pata.stl: imprime las que diga el resumen y pegalas atras en los extremos, para que quede parejo.\n"
             "Adentro: porta pilas 1x18650, modulo de carga USB-C con salida de 5 V (tipo IP5306) e interruptor\n"
             "de 12 mm. Conexion: pila -> B+/B- del modulo; salida 5 V -> interruptor -> tira LED de 5 V.\n"
             "El cable de la tira sale por atras del letrero y entra por el agujero del costado de la caja.\n"),
    "pila": ("Peana con pila recargable\n"
             "base*_boca_abajo.stl: se imprimen asi, con la ranura en la cama (sin soportes).\n"
             "tapa*.stl: la tapa de abajo. Si son varias, cada una une dos tramos de la base.\n"
             "Adentro van: porta pilas 2x18650 (en paralelo), modulo de carga USB-C con salida de 5 V\n"
             "(tipo IP5306, puerto en el agujero rectangular de atras) e interruptor de 12 mm.\n"
             "Conexion: pilas -> B+/B- del modulo; salida 5 V -> interruptor -> tira LED de 5 V.\n"
             "Usa pilas 18650 protegidas. El cable de la tira baja por atras del letrero y entra junto a la ranura.\n"
             "Atornilla la tapa (tornillos de 3 mm, cabeza plana) y pega el letrero en la ranura.\n"),
}


def ensayo_png(texto: str, fuente: str, altura: float, perfil: Perfil, estilo: str = "relleno",
               base: str = "ninguna") -> bytes:
    """Vista previa rapida (solo 2D) para probar texto, fuente y tamano."""
    buf = io.BytesIO()
    d = disenar(texto, fuente, altura, perfil, estilo)
    peana = caja = None
    if base == "caja":
        from . import caja_pila
        caja = caja_pila._lugar(unary_union([t["contorno"] for t in d["piezas"]]), *caja_medidas(perfil))[:2] \
            + caja_medidas(perfil)
    elif base != "ninguna":
        from . import peana as pn
        peana = pn.medidas(d, perfil)
    vista_previa(d, buf, escala=1.0, peana=peana, caja=caja)
    return buf.getvalue()


# ---------------------------------------------------------------- pieza de prueba de la union

def _marcas(piso, n, evitar, diam=2.5):
    """Hasta `n` puntos dentro de `piso`, lejos de `evitar`, para grabar cuantas marcas lleva la prueba."""
    zona = piso.buffer(-diam).difference(evitar.buffer(diam))
    puntos = []
    for q in sorted(_poligonos(zona), key=lambda q: -q.area):
        b = q.bounds
        for y in np.arange(b[1], b[3], 0.5):
            for x in np.arange(b[0], b[2], 0.5):
                c = Point(x, y)
                if q.contains(c) and all(c.distance(o) >= diam * 1.8 for o in puntos):
                    puntos.append(c)
                    if len(puntos) == n:
                        return unary_union([o.buffer(diam / 2) for o in puntos])
    return unary_union([o.buffer(diam / 2) for o in puntos]) if puntos else Polygon()


def prueba_union(texto: str, fuente: str, altura: float, perfil: Perfil,
                 holguras=(0.15, 0.2, 0.3), corte: int = 1, ventana: float = 20.0) -> dict:
    """Recorta solo la union entre la pieza `corte` y la siguiente, para calibrar la cola de milano.

    Genera un par (izquierda/derecha) por cada holgura de cola. Cada pieza va recortada a `ventana` mm
    a cada lado del corte y a la altura de la cola + 3 mm, para que imprima rapido y con poco material.
    Atras (en el piso) lleva 1, 2, 3... puntos grabados para saber cual holgura es cual.
    """
    pares = []
    for k, h in enumerate(holguras, 1):
        p = Perfil(**{**asdict(perfil), "cola_holgura": h})
        d = disenar(texto, fuente, altura, p)
        piezas = d["piezas"]
        if corte < 1 or corte >= len(piezas) or piezas[corte - 1]["palabra"] is not piezas[corte]["palabra"]:
            raise ValueError("Ese corte no existe o separa dos palabras (ahí no hay cola de milano)")
        izq, der = piezas[corte - 1], piezas[corte]
        x = (izq["caja"].bounds[2] + der["caja"].bounds[0]) / 2
        par = construir({"piezas": [izq, der]}, p)
        z1 = min(p.cola_alto + 3, p.profundidad)
        caja = box(x - ventana, -1e4, x + ventana, 1e4)
        recorte = _prisma(caja, -1, z1)
        lado = []
        for t, pz in zip((izq, der), par):
            m = pz["carcasa"] ^ recorte
            piso = t["contorno"].intersection(caja)
            evitar = unary_union([t.get("hembras") or Polygon(), t.get("machos") or Polygon(),
                                  t["palabra"]["canal"], box(x - 3, -1e4, x + 3, 1e4)])
            puntos = _marcas(piso.difference(t["palabra"]["canal"].buffer(0.5)), k, evitar)
            m = m - _prisma(puntos, -1, 0.4)
            lado.append(m)
        pares.append({"holgura": h, "izq": lado[0], "der": lado[1], "x": x})
    return {"pares": pares, "colas": len(_poligonos(izq.get("machos") or Polygon())) + len(_poligonos(der.get("machos") or Polygon()))}


def prueba_union_zip(texto: str, fuente: str, altura: float, perfil: Perfil, holguras=(0.15, 0.2, 0.3),
                     corte: int = 1) -> bytes:
    r = prueba_union(texto, fuente, altura, perfil, holguras, corte)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, par in enumerate(r["pares"], 1):
            nombre = f"{k}punto{'s' if k > 1 else ''}_holgura_{par['holgura']:.2f}".replace(".", "_")
            z.writestr(f"{nombre}_izquierda.stl", stl_bytes(par["izq"]))
            z.writestr(f"{nombre}_derecha.stl", stl_bytes(par["der"]))
        z.writestr("LEEME.txt", (
            f"Prueba de union «{texto}» ({fuente}, {altura:g} mm), corte {corte}.\n"
            "Cada par trae puntos grabados atras: 1 punto = primera holgura, 2 = segunda, etc.\n"
            + "\n".join(f"{k} punto(s): holgura de cola {par['holgura']:g} mm por lado"
                        for k, par in enumerate(r["pares"], 1))
            + "\nImprime con el mismo filamento y perfil del letrero. Desliza una pieza sobre la otra desde atras:\n"
            "debe entrar con presion de la mano, sin martillo, y no tener juego al jalar de frente.\n"
            "Pon en el perfil LED la holgura que mejor quede (campo cola_holgura).\n"))
    return buf.getvalue()
