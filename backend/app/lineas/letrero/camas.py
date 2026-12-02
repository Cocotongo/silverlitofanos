"""Acomodo de las piezas en la cama de la impresora: cuantas impresiones y que va en cada una.

Las carcasas (o frentes) y las cubiertas (o tapas) van en camas separadas, porque casi siempre se
imprimen en distinto color. Cada cama sale como un solo STL con sus piezas ya acomodadas, listo para
abrir en Creality Print, y una imagen de como quedan.
"""
from manifold3d import Manifold
from PIL import Image, ImageDraw, ImageFont

from . import generador as g

SEPARACION = 5.0  # mm entre piezas y al borde
PARTES = ("carcasa", "cubierta", "separadores")  # cada una va en sus propias camas


def _huella(m: Manifold):
    b = m.bounding_box()
    return b[3] - b[0], b[4] - b[1]


def acomodar(medidas: list[tuple[float, float]], cama: float) -> list[list[dict]]:
    """Acomodo por renglones (de la mas alta a la mas baja), girando 90 grados si asi cabe mejor.

    Devuelve por cama una lista de {i, x, y, girada}: i = indice de la pieza, x/y = esquina en la cama.
    """
    orden = sorted(range(len(medidas)), key=lambda i: -max(medidas[i]))
    util = cama - 2 * SEPARACION
    camas: list[dict] = []  # {"renglones": [[y, x_usado, alto]], "piezas": [...]}
    for i in orden:
        w, h = medidas[i]
        # se prefiere acostada (lo largo en X), salvo que no quepa asi
        opciones = [(max(w, h), min(w, h), w < h), (min(w, h), max(w, h), w >= h)]
        opciones = [o for o in opciones if o[0] <= util + 0.01 and o[1] <= util + 0.01]
        if not opciones:
            raise ValueError(f"Una pieza de {w:.0f} x {h:.0f} mm no cabe en la cama de {cama:g} mm")
        puesta = None
        for c in camas:
            for ancho, alto, girada in opciones:
                for r in c["renglones"]:
                    if r[1] + ancho <= util + 0.01 and alto <= r[2] + 0.01:
                        puesta = (c, r[1], r[0], girada)
                        r[1] += ancho + SEPARACION
                        break
                if puesta:
                    break
                usado = sum(r[2] + SEPARACION for r in c["renglones"])
                if usado + alto <= util + 0.01:
                    c["renglones"].append([usado, ancho + SEPARACION, alto])
                    puesta = (c, 0.0, usado, girada)
                    break
            if puesta:
                break
        if not puesta:
            ancho, alto, girada = opciones[0]
            c = {"renglones": [[0.0, ancho + SEPARACION, alto]], "piezas": []}
            camas.append(c)
            puesta = (c, 0.0, 0.0, girada)
        c, x, y, girada = puesta
        c["piezas"].append({"i": i, "x": x + SEPARACION, "y": y + SEPARACION, "girada": girada})
    return [c["piezas"] for c in camas]


def _colocar(m: Manifold, x: float, y: float, girada: bool) -> Manifold:
    if girada:
        m = m.rotate([0, 0, 90])
    b = m.bounding_box()
    return m.translate([x - b[0], y - b[1], -b[2]])


def camas_de(piezas: list[dict], cama: float, nombres=("carcasa", "cubierta")) -> list[dict]:
    """Arma las camas: por cada tipo de parte, sus piezas acomodadas en uno o varios STL."""
    salida = []
    for clave, nombre in zip(PARTES, nombres):
        con = [pz for pz in piezas if pz.get(clave) is not None]
        partes = [pz[clave] for pz in con]
        if not partes:
            continue
        for k, lista in enumerate(acomodar([_huella(m) for m in partes], cama), 1):
            colocadas = [_colocar(partes[e["i"]], e["x"], e["y"], e["girada"]) for e in lista]
            salida.append({"nombre": nombre, "parte": nombre, "piezas": [con[e["i"]]["n"] for e in lista],
                           "malla": Manifold.compose(colocadas)})
    return salida


def imagen(camas: list[dict], cama: float, ruta, escala=1.6):
    """Las camas vistas desde arriba, con el numero de cada pieza."""
    lado = int(cama * escala)
    m = 16
    cols = min(4, len(camas))
    filas = (len(camas) + cols - 1) // cols
    img = Image.new("RGB", (cols * (lado + m) + m, filas * (lado + m + 22) + m), (246, 243, 238))
    dib = ImageDraw.Draw(img)
    try:
        letra = ImageFont.load_default(size=14)
    except TypeError:  # Pillow viejo
        letra = ImageFont.load_default()
    for k, c in enumerate(camas):
        ox, oy = m + (k % cols) * (lado + m), m + (k // cols) * (lado + m + 22)
        dib.text((ox, oy), f"{k + 1}. {c['parte']}: piezas {', '.join(map(str, c['piezas']))}", fill=(60, 55, 50), font=letra)
        oy += 20
        dib.rectangle([ox, oy, ox + lado, oy + lado], fill=(52, 54, 60), outline=(120, 120, 128))
        color = (255, 214, 150) if c["parte"] in ("cubierta", "tapa") else (205, 205, 210)
        huella = c["malla"].slice(0.3)
        for poli in huella.to_polygons():
            pts = [(ox + x * escala, oy + lado - y * escala) for x, y in poli]
            if len(pts) > 2:
                dib.polygon(pts, outline=color)
    img.save(ruta, "PNG")


def cuantas(piezas: list[dict], cama: float) -> int:
    """Impresiones de las piezas principales (carcasas o frentes)."""
    return len(acomodar([_huella(pz["carcasa"]) for pz in piezas], cama))


__all__ = ["acomodar", "camas_de", "imagen", "cuantas", "g"]
