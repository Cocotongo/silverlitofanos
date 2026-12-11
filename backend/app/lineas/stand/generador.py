"""Stand inteligente para negocios: placa con logo, redes y QR + tarjeta bancaria + base con NFC.

Todas las piezas se imprimen acostadas con la cara visible hacia arriba.
Un solo extrusor: el relieve sale del otro color pausando (M600) en la altura indicada.
"""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import segno
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from manifold3d import CrossSection, FillRule, Manifold
from PIL import Image, ImageDraw
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from skimage import measure

DENSIDAD_PLA = 1.24
MIN_TRAZO = 0.8  # mm: lo minimo que saca limpio una boquilla de 0.4
# orejas anti-levantamiento: discos delgados en las 4 esquinas de la placa (siempre van; se cortan al terminar)
OREJA_DIAM = 16.0
OREJA_ALTO = 0.4  # 2 capas de 0.2
_AQUI = Path(__file__).parent
F_SANS = str(_AQUI.parent / "letrero" / "fuentes" / "Montserrat-Bold.ttf")
F_SANS_REG = F_SANS
F_SERIF = str(_AQUI / "fuentes" / "DejaVuSerif-Bold.ttf")


@dataclass
class Red:
    tipo: str  # facebook | instagram | whatsapp | tiktok | web
    enlace: str


@dataclass
class Banner:
    nombre: str = "MI NEGOCIO"
    subtitulo: str = "Renta & venta"
    logo_png: str | None = None
    logo_texto: str = ""        # si no hay logo: estas letras en su lugar (por defecto las iniciales)
    banco: str = "BBVA"
    tarjeta: str = "4152 3140 0000 0000"
    tarjeta_etiqueta: str = "Tarjeta"
    tarjeta2: str = ""            # segunda cuenta opcional (p. ej. la CLABE)
    tarjeta2_etiqueta: str = "CLABE"
    titular: str = "Nombre Apellido"
    redes: list = field(default_factory=lambda: [
        Red("facebook", "https://facebook.com/minegocio"),
        Red("instagram", "https://instagram.com/minegocio"),
        Red("whatsapp", "https://wa.me/528100000000")])
    leyenda_base: str = "ACERCA TU TELÉFONO"
    nfc: bool = True
    formato: str = "cuadrado"   # cuadrado | vertical | horizontal
    logo_sobresale: bool = True  # logo como pieza aparte que asoma por arriba (como la foto)
    # medidas (mm)
    ancho: float = 150
    alto: float = 150
    grosor: float = 4.0
    radio: float = 12
    relieve: float = 0.8
    marco_qr: float = 1.2      # alto del marco que contiene la resina
    qr: float = 24             # lado del sticker QR
    base_largo: float = 165
    base_fondo: float = 50
    base_alto: float = 6
    holgura_ranura: float = 0.3
    ranura_prof: float = 4
    nfc_diam: float = 25.6     # etiqueta adhesiva NTAG213 redonda de 25 mm
    nfc_alto: float = 0.5      # hueco por debajo de la base; se tapa con fieltro
    tarjeta_ancho: float = 72
    tarjeta_alto: float = 46
    tarjeta_grosor: float = 2.0
    logo_grosor: float = 2.4
    logo_alto: float = 34          # alto del logo suelto
    logo_asoma: float = 13         # cuanto sobresale por arriba de la placa
    logo_medallon: bool = False    # logo relleno (circulo/escudo) con detalles claros encima en otro color
    engrosar_claro: float = 0.3    # mm por lado que se engrosan los detalles claros del medallon
    # colores (para la vista previa y las instrucciones)
    color_placa: tuple = (244, 166, 200)
    color_relieve: tuple = (25, 25, 25)
    color_texto: tuple = (250, 200, 220)
    nombre_placa: str = "rosa"
    nombre_relieve: str = "negro"
    nombre_texto: str = "rosa"


# ------------------------------------------------------------------ 2D

class _Pen(BasePen):
    def __init__(self, gs, pasos=10):
        super().__init__(gs)
        self.anillos, self.act, self.pasos = [], [], pasos

    def _moveTo(self, p): self.act = [p]
    def _lineTo(self, p): self.act.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = np.array(self.act[-1]); t = np.linspace(0, 1, self.pasos + 1)[1:, None]
        self.act.extend(map(tuple, (1-t)**3*p0 + 3*(1-t)**2*t*p1 + 3*(1-t)*t**2*p2 + t**3*np.array(p3)))

    def _qCurveToOne(self, p1, p2):
        p0 = np.array(self.act[-1]); t = np.linspace(0, 1, self.pasos + 1)[1:, None]
        self.act.extend(map(tuple, (1-t)**2*p0 + 2*(1-t)*t*np.array(p1) + t**2*np.array(p2)))

    def _closePath(self):
        if len(self.act) > 2:
            self.anillos.append(self.act)
        self.act = []
    _endPath = _closePath


_fuentes = {}


def texto(s, fuente, alto, espaciado=0.0):
    """Texto como poligono; alto = alto de mayusculas en mm; origen abajo-izquierda de la linea base."""
    if fuente not in _fuentes:
        _fuentes[fuente] = TTFont(fuente)
    f = _fuentes[fuente]
    cmap, gs = f.getBestCmap(), f.getGlyphSet()
    cap = getattr(f["OS/2"], "sCapHeight", 0) or 0.7 * f["head"].unitsPerEm
    esc = alto / cap
    x, formas = 0.0, []
    for ch in s:
        g = cmap.get(ord(ch))
        if g is None:
            continue
        pen = _Pen(gs); gs[g].draw(pen)
        forma = Polygon()
        for a in pen.anillos:
            forma = forma.symmetric_difference(Polygon(a).buffer(0))
        if not forma.is_empty:
            formas.append(affinity.translate(forma, x))
        x += gs[g].width + espaciado * f["head"].unitsPerEm
    return affinity.scale(unary_union(formas), esc, esc, origin=(0, 0))


def colocar(g, cx, cy, ancho_max=None, alto_max=None):
    """Centra g en (cx, cy), reduciendo si no cabe."""
    x0, y0, x1, y1 = g.bounds
    e = min([1.0] + ([ancho_max / (x1 - x0)] if ancho_max else []) + ([alto_max / (y1 - y0)] if alto_max else []))
    g = affinity.scale(g, e, e, origin=(x0, y0))
    x0, y0, x1, y1 = g.bounds
    return affinity.translate(g, cx - (x0 + x1) / 2, cy - (y0 + y1) / 2)


def logo_de_png(ruta, alto_mm, simplificar=0.06, mancha_min=0.6):
    """Vectoriza un logo (JPG/PNG). El fondo se detecta con el color del borde de la imagen;
    se limpia el ruido del JPG y se marcan los trazos mas delgados que MIN_TRAZO."""
    from skimage.filters import threshold_otsu, gaussian
    from skimage.morphology import remove_small_holes, remove_small_objects
    im = Image.open(ruta).convert("RGBA")
    fondo_b = Image.new("RGBA", im.size, (255, 255, 255, 255))
    rgb = np.asarray(Image.alpha_composite(fondo_b, im).convert("RGB"), dtype=float)
    borde = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    dist = np.linalg.norm(rgb - np.median(borde, 0), axis=2)          # que tan distinto es del fondo
    dist = gaussian(dist, 0.8)                                       # suaviza artefactos del JPG
    mascara = dist > max(threshold_otsu(dist), 40)
    esc = alto_mm / mascara.shape[0]
    px_min = int(mancha_min / esc ** 2)
    mascara = remove_small_holes(remove_small_objects(mascara, max_size=px_min), max_size=px_min)
    mascara = np.pad(mascara, 2).astype(float)
    forma = Polygon()
    for c in measure.find_contours(mascara, 0.5):
        if len(c) < 4:
            continue
        p = Polygon([(x * esc, (mascara.shape[0] - y) * esc) for y, x in c]).buffer(0)
        forma = forma.symmetric_difference(p)
    forma = forma.simplify(simplificar).buffer(0)
    return {"forma": forma, "finos": finos(forma)}


def finos(forma, minimo=MIN_TRAZO):
    """Partes del dibujo mas delgadas que `minimo` (no las saca bien la impresora)."""
    abierto = forma.buffer(-minimo / 2).buffer(minimo / 2)
    resto = forma.difference(abierto.buffer(0.05))
    partes = [p for p in getattr(resto, "geoms", [resto]) if p.geom_type == "Polygon"
              and p.area > 0.5 and p.minimum_rotated_rectangle.length > 4 * minimo]   # ignora esquinas
    return unary_union(partes) if partes else Polygon()


def caja_redonda(x0, y0, x1, y1, r):
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=16)


# íconos de redes: dibujos de referencia (iconos/<tipo>.png, negro = relieve) vectorizados una vez
ICONOS = _AQUI / "iconos"
# grosor de linea del dibujo como fraccion del diametro (los de contorno se engruesan si quedan finos)
TRAZO_ICONO = {"whatsapp": 0.043, "web": 0.027, "nice": 0.05}
_iconos: dict = {}


def _icono_base(tipo):
    """Forma del icono con diametro 1 y centro en (0, 0)."""
    if tipo not in _iconos:
        forma = logo_de_png(str(ICONOS / f"{tipo}.png"), 100, simplificar=0.08)["forma"]
        x0, y0, x1, y1 = forma.bounds
        e = 1 / max(x1 - x0, y1 - y0)
        _iconos[tipo] = affinity.scale(affinity.translate(forma, -(x0 + x1) / 2, -(y0 + y1) / 2), e, e, origin=(0, 0))
    return _iconos[tipo]


def icono(tipo, d=24):
    if tipo == "instagram":
        r = d / 2
        ext = caja_redonda(-r, -r, r, r, d * 0.28)
        anillo = ext.difference(caja_redonda(-r + 2, -r + 2, r - 2, r - 2, d * 0.28 - 2))
        lente = Point(0, 0).buffer(d * 0.24).difference(Point(0, 0).buffer(d * 0.24 - 2))
        return unary_union([anillo, lente, Point(r * 0.52, r * 0.52).buffer(1.3)])
    forma = affinity.scale(_icono_base(tipo if (ICONOS / f"{tipo}.png").exists() else "web"), d, d, origin=(0, 0))
    if tipo == "web" and d < 16:   # chico, las letras WWW se empastan: queda el globo con la banda vacia
        forma = unary_union([p for p in getattr(forma, "geoms", [forma])
                             if not (abs(p.centroid.y) < 0.12 * d and p.area < 0.02 * d * d)])
    trazo = TRAZO_ICONO.get(tipo, 0) * d
    if trazo and trazo < MIN_TRAZO + 0.2:   # lineas muy finas para la boquilla de 0.4: se engruesan
        forma = forma.buffer((MIN_TRAZO + 0.2 - trazo) / 2, join_style=1)
    return forma


# ------------------------------------------------------------------ 3D

def _seccion(g):
    an = []
    polys = [] if g.is_empty else (g.geoms if hasattr(g, "geoms") else [g])
    for p in polys:
        if not isinstance(p, Polygon) or p.area < 0.01:
            continue
        p = orient(p, 1.0)
        an.append(np.asarray(p.exterior.coords)[:-1])
        an.extend(np.asarray(r.coords)[:-1] for r in p.interiors)
    return CrossSection(an, FillRule.EvenOdd) if an else CrossSection()


def prisma(g, z0, z1):
    s = _seccion(g)
    return Manifold() if s.is_empty() else s.extrude(z1 - z0).translate((0, 0, z0))


def stl(m):
    malla = m.to_mesh()
    v = np.asarray(malla.vert_properties)[:, :3].astype(np.float32)
    tri = v[np.asarray(malla.tri_verts)]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    d = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    d["n"], d["v"] = n, tri
    return b"SilVer banner".ljust(80, b" ") + np.uint32(len(tri)).tobytes() + d.tobytes()


def gramos(m, cascara=0.8, relleno=0.15):
    vc = min(m.surface_area() * cascara, m.volume())
    return (vc + (m.volume() - vc) * relleno) / 1000 * DENSIDAD_PLA


# ------------------------------------------------------------------ diseño

FORMATOS = {  # ancho, alto, base_fondo, ranura_prof
    "cuadrado": (150, 150, 50, 4),
    "vertical": (120, 180, 60, 6),
    "horizontal": (195, 130, 50, 4),
}



def aplicar_formato(b: Banner):
    W, H, fondo, prof = FORMATOS[b.formato]
    b.ancho, b.alto, b.base_fondo, b.ranura_prof = W, H, fondo, prof
    b.base_largo = min(W + 15, 210)
    b.base_alto = max(6, prof + 2)
    return b


def letras_logo(b: Banner):
    return b.logo_texto.strip() or "".join(w[0] for w in b.nombre.split()[:3]).upper() or "SV"


def logo_forma(b: Banner, alto):
    if b.logo_png:
        return logo_de_png(b.logo_png, alto)["forma"]
    return texto(letras_logo(b), F_SERIF, alto)


def _redes_rejilla(b: Banner, x0, y0, x1, y1):
    """Dos columnas, cada red con su icono a la izquierda del QR (para 3-4 redes en espacios bajos)."""
    n = len(b.redes)
    filas = -(-n // 2)
    alto_f = (y1 - y0) / filas
    ancho_c = (x1 - x0) / 2
    d_ic = min(20, ancho_c - b.qr - 4.4 - 6 - 2, alto_f - 6)
    if alto_f < b.qr + 5 or d_ic < 10:
        raise ValueError(f"No caben {n} redes con QR de {b.qr:g} mm en este formato; "
                         "quita una red, baja el tamaño del QR o el del logo")
    pos = []
    for k in range(n):
        f, c = divmod(k, 2)
        en_fila = min(2, n - f * 2)
        cx = (x0 + x1) / 2 + (c - (en_fila - 1) / 2) * ancho_c
        cy = y1 - (f + 0.5) * alto_f
        celda = d_ic + 6 + b.qr + 4.4
        xi = cx - celda / 2 + d_ic / 2
        xq = cx + celda / 2 - 2.2 - b.qr / 2
        pos.append(((xi, cy), (xq, cy)))
    return _colocar_redes(b, pos, d_ic)


def _colocar_redes(b: Banner, pos, d_ic):
    iconos, marcos, ventanas = [], [], []
    for red, ((ix, iy), (qx, qy)) in zip(b.redes, pos):
        iconos.append(affinity.translate(icono(red.tipo, d_ic), ix, iy))
        v = box(qx - b.qr / 2, qy - b.qr / 2, qx + b.qr / 2, qy + b.qr / 2)
        ventanas.append(v)
        marcos.append(v.buffer(2.2, join_style=1).difference(v))
    return iconos, marcos, ventanas


def _redes(b: Banner, x0, y0, x1, y1, modo):
    """Acomoda las redes en el rectangulo dado. modo 'filas': icono a la izq. del QR; 'columnas': icono arriba."""
    n = len(b.redes)
    if modo == "filas":
        paso = min(34, (y1 - y0) / max(n, 1))
        if paso < b.qr + 5:
            raise ValueError(f"No caben {n} redes con QR de {b.qr:g} mm en este formato")
        d_ic = min(24, paso - 8)
        xq = x1 - b.qr / 2 - 2.2
        xi = xq - b.qr / 2 - 2.2 - 6 - d_ic / 2
        cent = (y0 + y1) / 2
        pos = [((xi, cent + (n - 1) / 2 * paso - k * paso), (xq, cent + (n - 1) / 2 * paso - k * paso)) for k in range(n)]
    else:
        # una fila si caben; si no, dos filas (p. ej. 4 redes = 2 arriba y 2 abajo)
        filas = 1 if (x1 - x0) / max(n, 1) >= b.qr + 5 else 2
        por_fila = -(-n // filas)
        paso = min(40, (x1 - x0) / max(por_fila, 1))
        d_ic = min(20, (y1 - y0) / filas - b.qr - 10)
        alto = d_ic + 6 + b.qr + 4.4          # icono + QR con su marco
        sep = 4                                # entre filas
        if (paso < b.qr + 5 or d_ic < 10) and filas == 2:
            return _redes_rejilla(b, x0, y0, x1, y1)
        if paso < b.qr + 5 or d_ic < 10:
            raise ValueError(f"No caben {n} redes con QR de {b.qr:g} mm en este formato; "
                             "quita una red, baja el tamaño del QR o el del logo")
        ytop0 = (y0 + y1) / 2 + (filas * alto + (filas - 1) * sep) / 2
        cx = (x0 + x1) / 2
        pos = []
        for k in range(n):
            f, c = divmod(k, por_fila)
            en_fila = min(por_fila, n - f * por_fila)
            x = cx + (c - (en_fila - 1) / 2) * paso
            ytop = ytop0 - f * (alto + sep)
            pos.append(((x, ytop - d_ic / 2), (x, ytop - d_ic - 6 - 2.2 - b.qr / 2)))
    return _colocar_redes(b, pos, d_ic)


def disenar(b: Banner):
    W, H = b.ancho, b.alto
    placa = caja_redonda(0, -b.radio, W, H, b.radio).intersection(box(0, 0, W, H))  # abajo recta: entra en la ranura
    abajo = b.ranura_prof + 6   # lo que queda dentro de la base + margen
    tw, th = b.tarjeta_ancho, b.tarjeta_alto
    if b.logo_sobresale:   # el logo se coloca primero: lo demas va debajo de el
        bruto = logo_de_png(b.logo_png, b.logo_alto) if b.logo_png else {"forma": texto(letras_logo(b), F_SERIF, b.logo_alto)}
        cx0 = W / 2 if b.formato == "vertical" else 6 + tw / 2 + (4 if b.formato == "cuadrado" else 0)
        lg = colocar(bruto["forma"], cx0, H + b.logo_asoma - b.logo_alto / 2, max(64, b.logo_alto), b.logo_alto)
        piso_logo = lg.bounds[1]
    else:
        piso_logo = H - 8
    y_nom = min(H - (24 if b.logo_sobresale else 44), piso_logo - 9)       # linea del nombre
    textos_bajan = (8 if b.nombre else 0) + (8 if b.subtitulo else 0)
    t_top = y_nom + (6 if b.nombre else 0) - textos_bajan - 6            # arriba de la tarjeta
    if b.formato == "vertical":
        cx, cab = W / 2, H
        zona = box(cx - tw / 2, t_top - th, cx + tw / 2, t_top)
        redes = _redes(b, 4, abajo, W - 4, t_top - th - 4, "columnas")
    elif b.formato == "horizontal":
        cx, cab = 6 + tw / 2, H
        zona = box(6, t_top - th, 6 + tw, t_top)
        redes = _redes(b, 6 + tw + 8, abajo, W - 6, H - 8, "columnas")
    else:
        cx, cab = 6 + tw / 2 + 4, H
        zona = box(6, t_top - th, 6 + tw, t_top)
        redes = _redes(b, W / 2 + 6, abajo, W - 6, H - 12, "filas")
    # logo: suelto (pieza aparte que asoma por arriba) o en relieve sobre la placa
    claro = Polygon()
    if b.logo_sobresale:
        if b.logo_medallon:
            partes = [p for p in getattr(lg, "geoms", [lg]) if p.geom_type == "Polygon"]
            relleno = unary_union([Polygon(p.exterior) for p in partes]).convex_hull
            claro = relleno.difference(lg).buffer(b.engrosar_claro).intersection(relleno.buffer(-0.6))
            lg = relleno
        guia = lg.intersection(placa)
        relieve_logo = []
    else:
        lg = colocar(logo_forma(b, 26), cx, cab - 20, 64, 24)
        guia, relieve_logo = None, [lg]
    nombre = colocar(texto(b.nombre, F_SANS_REG, 6, 0.12), cx, y_nom, min(80, W - 12)) if b.nombre else Polygon()
    sub = colocar(texto(b.subtitulo, F_SERIF, 3.6), cx, y_nom - (8 if b.nombre else 0), 70) if b.subtitulo else Polygon()
    iconos, marcos, ventanas = redes
    relieve = unary_union(relieve_logo + [nombre, sub] + iconos)
    if relieve.intersection(zona.buffer(1)).area > 0.5 or unary_union(marcos).intersection(zona.buffer(1)).area > 0.5:
        raise ValueError("El diseño se encima con la tarjeta bancaria; revisa nombre o redes")
    return {"placa": placa, "relieve": relieve, "marcos": unary_union(marcos), "ventanas": ventanas,
            "zona_tarjeta": zona, "logo": lg if b.logo_sobresale else None, "guia_logo": guia,
            "claro": claro, "finos": finos(claro) if b.logo_medallon else finos(lg)}


def tarjeta_2d(b: Banner):
    w, h = b.tarjeta_ancho, b.tarjeta_alto
    cuerpo = caja_redonda(0, 0, w, h, 4)
    t = [colocar(texto(b.banco, F_SANS_REG, 4.5), w - 4 - texto(b.banco, F_SANS_REG, 4.5).bounds[2] / 2, h - 8),
         ]
    izq = lambda g, y: affinity.translate(g, 5 - g.bounds[0], y - g.bounds[1])  # noqa: E731

    def numero(s, alto):
        n = texto(s, F_SANS_REG, alto)
        return affinity.scale(n, min(1, (w - 10) / (n.bounds[2] - n.bounds[0])), 1, origin=(0, 0))
    if b.tarjeta2.strip():  # dos cuentas: renglones mas apretados
        t.append(izq(texto(b.tarjeta_etiqueta or "Tarjeta", F_SANS_REG, 2.8), h - 17))
        t.append(izq(numero(b.tarjeta, 3.6), h - 22.5))
        t.append(izq(texto(b.tarjeta2_etiqueta or "CLABE", F_SANS_REG, 2.8), h - 28))
        t.append(izq(numero(b.tarjeta2, 3.6), h - 33.5))
        t.append(izq(colocar(texto(b.titular, F_SANS_REG, 3.2), 0, 0, w - 10), h - 41.5))
    else:
        t.append(izq(texto(b.tarjeta_etiqueta or "Tarjeta", F_SANS_REG, 3.6), h - 21))
        t.append(izq(numero(b.tarjeta, 3.8), h - 28))
        t.append(izq(colocar(texto(b.titular, F_SANS_REG, 3.6), 0, 0, w - 10), h - 38))
    return cuerpo, unary_union(t)


def base_2d(b: Banner):
    L, F = b.base_largo, b.base_fondo
    cuerpo = caja_redonda(0, 0, L, F, 5)
    y_ranura = F - 12
    ranura = box((L - b.ancho) / 2 - b.holgura_ranura, y_ranura,
                 (L + b.ancho) / 2 + b.holgura_ranura, y_ranura + b.grosor + b.holgura_ranura)
    leyenda = colocar(texto(b.leyenda_base, F_SANS, 4.2, 0.04), L - 42, 12, 66) if b.leyenda_base.strip() else Polygon()
    if not leyenda.is_empty and leyenda.bounds[2] - leyenda.bounds[0] > 60:  # dos renglones
        pal = b.leyenda_base.split()
        a, z = " ".join(pal[:len(pal) // 2]), " ".join(pal[len(pal) // 2:])
        leyenda = unary_union([colocar(texto(a, F_SANS, 4.2, 0.04), L - 42, 17.5, 60),
                               colocar(texto(z, F_SANS, 4.2, 0.04), L - 42, 10, 60)])
    nfc = Point(L - 42, 14).buffer(b.nfc_diam / 2, 64)
    # portatarjetas: dos topes con ranura de 1.2 mm para tarjetas de presentacion (89x51)
    px = 38
    tope = unary_union([caja_redonda(px - 14, 6, px + 14, 9, 1.0), caja_redonda(px - 14, 10.2, px + 14, 13.2, 1.0)])
    return cuerpo, ranura, leyenda, nfc, tope, y_ranura


def orejas(b: Banner):
    """Discos en las esquinas: abajo son rectas; arriba van sobre la curva del redondeo."""
    e = b.radio * (1 - 2 ** -0.5)  # punto de la curva a 45 grados
    centros = [(0, 0), (b.ancho, 0), (e, b.alto - e), (b.ancho - e, b.alto - e)]
    return unary_union([Point(x, y).buffer(OREJA_DIAM / 2, 48) for x, y in centros])


def construir(b: Banner):
    d = disenar(b)
    g = b.grosor
    placa = prisma(d["placa"], 0, g)
    placa = placa - prisma(d["zona_tarjeta"].exterior.buffer(0.3), g - 0.4, g + 1)   # guia para pegar
    color = prisma(d["relieve"], g, g + b.relieve) + prisma(d["marcos"], g, g + b.marco_qr)
    placa_total = placa + color + prisma(orejas(b), 0, OREJA_ALTO)
    extra = {}
    if d["logo"] is not None:
        placa_total = placa_total - prisma(d["guia_logo"].boundary.buffer(0.25), g - 0.4, g + 1)
        extra["logo"] = prisma(d["logo"], 0, b.logo_grosor) + prisma(d["claro"], b.logo_grosor, b.logo_grosor + 0.6)
    cuerpo, letras = tarjeta_2d(b)
    tarjeta = prisma(cuerpo, 0, b.tarjeta_grosor) + prisma(letras, b.tarjeta_grosor, b.tarjeta_grosor + 0.6)
    bc, ranura, leyenda, nfc, tope, y_ranura = base_2d(b)
    A = b.base_alto
    base = prisma(bc, 0, A) - prisma(ranura, A - b.ranura_prof, A + 1)
    if b.nfc:
        base = base - prisma(nfc, -1, b.nfc_alto)
    base = base + prisma(tope, A, A + 8) + prisma(leyenda, A, A + 0.6)
    piezas = {"placa": placa_total, "tarjeta_bancaria": tarjeta, "base": base, **extra}
    capas = 0.2
    cambios = {
        "placa": [f"Pausa / cambio de filamento en Z = {g + capas:.2f} mm: {b.nombre_placa} -> {b.nombre_relieve}",
                  f"Trae orejas de {OREJA_DIAM:g} mm en las esquinas para que no se levanten: córtalas con cúter al terminar"],
        "tarjeta_bancaria": [f"Pausa / cambio de filamento en Z = {b.tarjeta_grosor + capas:.2f} mm: {b.nombre_relieve} -> {b.nombre_texto}"],
        "base": (["Al terminar: pegar la etiqueta NFC en el hueco de abajo y taparla con fieltro o patitas de hule"] if b.nfc else [])
                + [f"Pausa / cambio de filamento en Z = {A + capas:.2f} mm: {b.nombre_relieve} -> {b.nombre_texto} (los topes del "
                   "portatarjetas tambien salen de ese color; si los quieres negros, imprimelos aparte)"],
        "logo": ([f"Pausa / cambio de filamento en Z = {b.logo_grosor + capas:.2f} mm: {b.nombre_relieve} -> {b.nombre_texto}. "
                  "Se pega sobre la guia marcada en la placa; asoma por arriba."] if b.logo_medallon else
                 [f"Un solo color ({b.nombre_relieve}). Se pega sobre la guia marcada en la placa; asoma por arriba."]),
    }
    return d, piezas, cambios


# ------------------------------------------------------------------ salidas

def qr_pdf(b: Banner, ruta):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(ruta), pagesize=letter)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, 260 * mm, f"QR para {b.nombre}: imprimir al 100% (sin ajustar a pagina). "
                                    f"Cada cuadro mide {b.qr:g} mm.")
    for i, red in enumerate(b.redes):
        q = segno.make(red.enlace, error="m")
        mat = np.array(list(q.matrix), dtype=bool)
        n = mat.shape[0] + 4  # zona blanca de 2 modulos
        m = b.qr / n
        x0, y0 = (20 + i * (b.qr + 12)) * mm, 220 * mm
        c.setLineWidth(0.2); c.rect(x0, y0, b.qr * mm, b.qr * mm)
        for (fy, fx) in zip(*np.nonzero(mat)):
            c.rect(x0 + (fx + 2) * m * mm, y0 + (n - fy - 3) * m * mm, m * mm, m * mm, stroke=0, fill=1)
        c.drawString(x0, y0 - 5 * mm, red.tipo)
    c.save()


def previa(b: Banner, d, ruta, esc=5, rojos=True):
    fondo, negro, texto_c = b.color_placa, b.color_relieve, b.color_texto
    m = 30
    W, H = int((b.ancho + 2 * m) * esc), int((b.alto + 2 * m + 12) * esc)
    img = Image.new("RGB", (W, H), (245, 240, 236))
    dib = ImageDraw.Draw(img)
    T = lambda xy, dx=0, dy=0: [((x + dx + m) * esc, H - (y + dy + m + 12) * esc) for x, y in xy]  # noqa: E731

    def pinta(g, col, dx=0, dy=0, hueco=None):
        ps = [] if g.is_empty else (g.geoms if hasattr(g, "geoms") else [g])
        for p in sorted([p for p in ps if isinstance(p, Polygon)], key=lambda p: -p.area):
            if True:
                dib.polygon(T(p.exterior.coords, dx, dy), fill=col)
                for r in p.interiors:
                    dib.polygon(T(r.coords, dx, dy), fill=hueco or fondo)
    # base vista de frente (franja) y placa
    bc, *_ = base_2d(b)
    dib.rectangle([(m - 7.5) * esc, H - (m + 12) * esc, (m + b.ancho + 7.5) * esc, H - (m - 6) * esc], fill=negro)
    pinta(d["placa"], fondo)
    dib.line(T(d["placa"].exterior.coords), fill=(170, 165, 160), width=max(1, esc // 2))  # se ve aunque sea blanca
    pinta(d["relieve"], negro)
    if d["logo"] is not None:
        pinta(d["logo"], negro)
        pinta(d["claro"], texto_c, hueco=negro)
    if rojos:
        pinta(d["finos"].buffer(0.3), (230, 30, 30))
    pinta(d["marcos"], negro)
    for i, (v, red) in enumerate(zip(d["ventanas"], b.redes)):
        q = segno.make(red.enlace, error="m")
        mat = np.array(list(q.matrix), dtype=bool)
        n = mat.shape[0] + 2
        x0, y0, x1, y1 = v.bounds
        s = (x1 - x0) / n
        pinta(v.buffer(0.01), (255, 255, 255))
        for fy, fx in zip(*np.nonzero(mat)):
            pinta(box(x0 + (fx + 1) * s, y1 - (fy + 2) * s, x0 + (fx + 2) * s, y1 - (fy + 1) * s), negro)
    cuerpo, letras = tarjeta_2d(b)
    zx, zy = d["zona_tarjeta"].bounds[:2]
    pinta(cuerpo, negro, zx, zy)
    pinta(letras, texto_c, zx, zy, hueco=negro)
    img.save(ruta)


def render(m, color_fn, ancho=700, alto=480, elev=40, azim=20):
    """Render isometrico simple con z-buffer (sin OpenGL)."""
    malla = m.to_mesh()
    v = np.asarray(malla.vert_properties)[:, :3].astype(float)
    t = np.asarray(malla.tri_verts)
    a, e = np.radians(azim), np.radians(elev)
    c = v - (v.min(0) + v.max(0)) / 2
    xr = c[:, 0] * np.cos(a) - c[:, 1] * np.sin(a)
    yr = c[:, 0] * np.sin(a) + c[:, 1] * np.cos(a)
    p = np.c_[xr, yr * np.sin(e) + c[:, 2] * np.cos(e), -yr * np.cos(e) + c[:, 2] * np.sin(e)]
    esc = 0.9 * min(ancho / np.ptp(p[:, 0]), alto / np.ptp(p[:, 1]))
    mid = (p.min(0) + p.max(0)) / 2
    px = np.c_[(p[:, 0] - mid[0]) * esc + ancho / 2, alto / 2 - (p[:, 1] - mid[1]) * esc, p[:, 2]]
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    luz = np.array([-0.4, -0.6, 0.9]); luz /= np.linalg.norm(luz)
    k = np.clip(0.35 + 0.65 * (n @ luz), 0.2, 1.0)
    base = color_fn(tri)
    zb = np.full((alto, ancho), -np.inf); img = np.zeros((alto, ancho, 3)) + [245, 240, 236]
    nx = n[:, 0] * np.cos(a) - n[:, 1] * np.sin(a); ny = n[:, 0] * np.sin(a) + n[:, 1] * np.cos(a)
    vis = (-ny * np.cos(e) + n[:, 2] * np.sin(e)) > -1e-6
    for i in np.nonzero(vis)[0]:
        q = px[t[i]]
        x0, x1 = int(max(q[:, 0].min(), 0)), int(min(q[:, 0].max() + 1, ancho))
        y0, y1 = int(max(q[:, 1].min(), 0)), int(min(q[:, 1].max() + 1, alto))
        if x1 <= x0 or y1 <= y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = q
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        w1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den
        w2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den
        w3 = 1 - w1 - w2
        dentro = (w1 >= -1e-6) & (w2 >= -1e-6) & (w3 >= -1e-6)
        z = w1 * az + w2 * bz + w3 * cz
        sub = zb[y0:y1, x0:x1]
        ok = dentro & (z > sub)
        sub[ok] = z[ok]
        img[y0:y1, x0:x1][ok] = base[i] * k[i]
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


def vista_3d(piezas, b, ruta):
    rosa, negro, claro = np.array(b.color_placa), np.array(b.color_relieve), np.array(b.color_texto)
    def placa(tri):
        return np.where((tri[:, :, 2].mean(1) > b.grosor + 1e-4)[:, None], negro, rosa)

    def tarjeta(tri):
        return np.where((tri[:, :, 2].mean(1) > b.tarjeta_grosor + 1e-4)[:, None], claro, negro)

    def base(tri):
        return np.where((tri[:, :, 2].mean(1) > b.base_alto + 1e-4)[:, None], claro, negro)
    imgs = [render(piezas["placa"], placa), render(piezas["tarjeta_bancaria"], tarjeta, 420, 300),
            render(piezas["base"], base, 700, 300)]
    if "logo" in piezas:
        lg = render(piezas["logo"], lambda tri: np.where((tri[:, :, 2].mean(1) > b.logo_grosor + 1e-4)[:, None], claro, negro), 260, 180)
        mask = Image.fromarray(((np.asarray(lg).astype(int) - [245, 240, 236]).__abs__().sum(2) > 6).astype(np.uint8) * 255)
        imgs[0].paste(lg, (0, imgs[0].height - lg.height), mask)
    W = imgs[0].width + max(i.width for i in imgs[1:])
    H = max(imgs[0].height, imgs[1].height + imgs[2].height)
    out = Image.new("RGB", (W, H), (245, 240, 236))
    out.paste(imgs[0], (0, 0)); out.paste(imgs[1], (imgs[0].width + 140, 0)); out.paste(imgs[2], (imgs[0].width, imgs[1].height))
    out.save(ruta)
