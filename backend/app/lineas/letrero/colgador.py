"""Colgador de bola (engate esferico): se cuelga y se quita el letrero sin tornillos a la vista.

- bola: base que se atornilla a la pared (dos tornillos avellanados) con una bola en un cuello.
- soquete: va pegado atras del letrero. Tiene una cavidad esferica con una boca mas angosta que la
  bola y cuatro ranuras para que flexione: la bola entra a presion y queda trabada.

Las dos piezas se imprimen con la base en la cama y sin soportes.
"""
import io
import math
import zipfile

from manifold3d import Manifold, OpType

from . import generador as g

BASE_ALTO = 3.0
LABIO = 1.2  # grosor de la orilla de la boca antes de que empiece la esfera
CEJA = 2.0   # grosor de la placa del soquete que se pega al letrero


def _cil(h, r0, r1=None, z=0.0, x=0.0, y=0.0) -> Manifold:
    return Manifold.cylinder(h, r0, r0 if r1 is None else r1, circular_segments=64).translate([x, y, z])


def datos(p) -> dict:
    """Medidas que importan para que embone: apriete de la boca, pared y avisos."""
    rc = p.bola_diam / 2 + p.bola_holgura
    apriete = p.bola_diam - p.bola_boca
    avisos = []
    if p.bola_boca >= p.bola_diam:
        avisos.append("La boca es igual o más grande que la bola: no va a trabar")
    elif apriete < 0.6:
        avisos.append(f"La boca aprieta solo {apriete:.2f} mm: puede soltarse con el peso del letrero")
    elif apriete > 2.0:
        avisos.append(f"La boca aprieta {apriete:.2f} mm: va a costar meterla y puede romper el soquete")
    if p.bola_cuello >= p.bola_boca:
        avisos.append("El cuello es más grueso que la boca: la bola no entra hasta el fondo")
    if p.bola_pared < 1.2:
        avisos.append("Pared del soquete menor a 1.2 mm: muy frágil")
    if p.bola_base < 2 * rc + 2 * p.bola_pared + 4:
        avisos.append("La base es muy chica para la bola")
    return {"apriete": round(apriete, 2), "pared": p.bola_pared, "holgura": p.bola_holgura,
            "cavidad": round(2 * rc, 2), "avisos": avisos}


def bola(p) -> Manifold:
    r = p.bola_diam / 2
    cuello_largo = LABIO + p.bola_pared * 0.5 + 1.0
    zc = BASE_ALTO + cuello_largo + r * 0.8
    pieza = (_cil(BASE_ALTO, p.bola_base / 2) + _cil(zc - BASE_ALTO, p.bola_cuello / 2, z=BASE_ALTO - 0.01)
             + Manifold.sphere(r, 64).translate([0, 0, zc]))
    # tornillos avellanados a los lados de la bola
    d = p.bola_base / 2 - 4.5
    huecos = []
    for x in (-d, d):
        huecos += [_cil(BASE_ALTO + 2, 2.1, z=-1, x=x), _cil(2.0, 2.1, 4.2, z=BASE_ALTO - 1.99, x=x)]
    return pieza - Manifold.batch_boolean(huecos, OpType.Add)


def soquete(p) -> Manifold:
    """Armado con la boca en z=0 hacia abajo; al final se voltea para imprimirlo con la ceja en la cama."""
    rc = p.bola_diam / 2 + p.bola_holgura
    rb = p.bola_boca / 2
    zc = LABIO + math.sqrt(max(rc ** 2 - rb ** 2, 0.0))
    alto = zc + rc + p.bola_pared
    rext = rc + p.bola_pared
    cuerpo = _cil(alto, rext) + _cil(CEJA, p.bola_base / 2, z=alto - CEJA)
    huecos = [Manifold.sphere(rc, 64).translate([0, 0, zc]),
              _cil(zc + 0.01, rb, z=-0.01),
              _cil(1.0, rb + 0.8, rb, z=-0.01)]  # chaflan de entrada
    # ranuras: de la boca hasta un poco arriba del centro, atravesando la pared
    for ang in (0, 90):
        huecos.append(Manifold.cube([2 * rext + 2, 1.2, zc + rc * 0.3 + 1], center=False)
                      .translate([-(rext + 1), -0.6, -1]).rotate([0, 0, ang]))
    pieza = cuerpo - Manifold.batch_boolean(huecos, OpType.Add)
    return pieza.mirror([0, 0, 1]).translate([0, 0, alto])


def zip_bytes(p, cantidad: int = 2) -> bytes:
    b, s = bola(p), soquete(p)
    paso = p.bola_base + 5
    juego_b = Manifold.compose([b.translate([k * paso, 0, 0]) for k in range(cantidad)])
    juego_s = Manifold.compose([s.translate([k * paso, 0, 0]) for k in range(cantidad)])
    info = datos(p)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bola.stl", g.stl_bytes(b))
        z.writestr("soquete.stl", g.stl_bytes(s))
        z.writestr(f"cama_{cantidad}_bolas.stl", g.stl_bytes(juego_b))
        z.writestr(f"cama_{cantidad}_soquetes.stl", g.stl_bytes(juego_s))
        z.writestr("LEEME.txt", (
            "Colgador de bola\n"
            "bola.stl: se atornilla a la pared (2 tornillos avellanados de 4 mm).\n"
            "soquete.stl: se pega atras del letrero con la boca hacia la pared.\n"
            "Imprime las dos con la base en la cama, en PETG de preferencia (flexiona mejor).\n"
            f"Bola {p.bola_diam:g} mm, boca {p.bola_boca:g} mm (aprieta {info['apriete']:g} mm), "
            f"holgura {p.bola_holgura:g} mm, pared {p.bola_pared:g} mm.\n"
            + "".join(f"Aviso: {a}\n" for a in info["avisos"])))
    return buf.getvalue()
