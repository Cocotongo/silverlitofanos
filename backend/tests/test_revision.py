import os
import struct
import tempfile
import zipfile

os.environ.setdefault("SILVER_DATOS", tempfile.mkdtemp())

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from manifold3d import Manifold  # noqa: E402

from app.diseno import revision  # noqa: E402
from app.main import app  # noqa: E402
from ayuda import nueva_partida  # noqa: E402

cliente = TestClient(app)
KE = [("KE", 220, 220, 240)]


def sopa(m: Manifold) -> np.ndarray:
    mesh = m.to_mesh()
    return np.asarray(mesh.vert_properties)[:, :3][np.asarray(mesh.tri_verts)].astype(np.float32)


def revisar(m: Manifold, camas=KE):
    return revision.revisar_pieza("p.stl", sopa(m), camas)


def tipos(r):
    return {a["tipo"]: a["nivel"] for a in r["avisos"]}


def test_cubo_sano_es_verde():
    r = revisar(Manifold.cube([20, 20, 20]))
    assert r["semaforo"] == "verde" and r["avisos"] == [] and r["medidas_mm"] == [20, 20, 20]


def test_no_cabe_en_la_cama():
    assert tipos(revisar(Manifold.cube([300, 20, 10]))) == {"tamano": "rojo"}
    # girada en la cama si cabe; y si solo cabe en una impresora se avisa sin alarmar
    assert revisar(Manifold.cube([210, 20, 10]).rotate([0, 0, 90]))["semaforo"] == "verde"
    r = revisar(Manifold.cube([240, 20, 10]), KE + [("P2S", 256, 256, 256)])
    assert r["semaforo"] == "verde" and tipos(r) == {"tamano": "info"} and "P2S" in r["avisos"][0]["texto"]


def test_paredes_delgadas():
    base = Manifold.cube([30, 30, 2])
    gruesa = base + Manifold.cube([20, 1.2, 10]).translate([5, 10, 2])
    media = base + Manifold.cube([20, 0.55, 10]).translate([5, 10, 2])
    fina = base + Manifold.cube([20, 0.3, 10]).translate([5, 10, 2])
    assert revisar(gruesa)["semaforo"] == "verde"
    assert tipos(revisar(media)) == {"pared": "amarillo"}
    assert tipos(revisar(fina)) == {"pared": "rojo"}


def test_relieve_y_puntas_no_alarman():
    # una cuna (punta afilada) adelgaza solo en la punta y una cresta solo en un corte: no son paredes
    cuna = Manifold.extrude(revision_cross([(0, 0), (30, 0), (30, 6)]), 10)
    assert "pared" not in tipos(revisar(cuna))
    cresta = Manifold.cube([30, 30, 2]) + Manifold.cylinder(1.2, 3, 0.2, 32).translate([15, 15, 2])
    assert "pared" not in tipos(revisar(cresta))


def revision_cross(puntos):
    from manifold3d import CrossSection
    return CrossSection([puntos])


def test_soportes_solo_informan():
    # se imprime con soportes: los voladizos y puentes se anotan pero no cambian el semaforo
    caja = Manifold.cube([60, 60, 20]) - Manifold.cube([50, 50, 10]).translate([5, 5, 5])
    r = revisar(caja)
    assert r["semaforo"] == "verde" and tipos(r) == {"soportes": "info"} and "50 mm" in r["avisos"][0]["texto"]
    # un techo de 20 mm no necesita soportes
    chica = Manifold.cube([30, 30, 20]) - Manifold.cube([20, 20, 10]).translate([5, 5, 5])
    assert revisar(chica)["avisos"] == []
    hongo = Manifold.cube([6, 6, 20]).translate([17, 17, 0]) + Manifold.cube([40, 40, 2]).translate([0, 0, 20])
    assert "sale 24 mm" in revisar(hongo)["avisos"][0]["texto"]


def test_voladizo_inclinado():
    # trompo simetrico: la cara de abajo sale a ~61 grados de la vertical, y volteado es igual
    trompo = (Manifold.cylinder(5, 3, 3, 64) + Manifold.cylinder(15, 3, 30, 64).translate([0, 0, 5])
              + Manifold.cylinder(15, 30, 3, 64).translate([0, 0, 20]) + Manifold.cylinder(5, 3, 3, 64).translate([0, 0, 35]))
    r = revisar(trompo)
    assert r["semaforo"] == "verde" and tipos(r) == {"soportes": "info"} and "inclinados" in r["avisos"][0]["texto"]
    # un chaflan de 30 grados no cuelga
    cono = Manifold.cylinder(20, 30, 20, 64)
    assert revisar(cono.mirror([0, 0, 1]).translate([0, 0, 20]))["semaforo"] == "verde"


def test_flotando_y_pedazos_sueltos():
    flota = Manifold.cube([10, 10, 10]) + Manifold.cube([10, 10, 10]).translate([20, 0, 5])
    assert tipos(revisar(flota))["flotando"] == "rojo"
    basura = Manifold.cube([10, 10, 10]) + Manifold.cube([1, 1, 1]).translate([20, 0, 0])
    assert tipos(revisar(basura)) == {"pedazos": "amarillo"}


def test_malla_abierta():
    tri = sopa(Manifold.cube([10, 10, 10]))[1:]
    r = revision.revisar_pieza("p.stl", tri, KE)
    assert tipos(r) == {"malla": "rojo"}


def stl(tri: np.ndarray) -> bytes:
    datos = bytearray(b"\0" * 80 + struct.pack("<I", len(tri)))
    for t in tri:
        datos += struct.pack("<3f", 0, 0, 0) + t.astype("<f4").tobytes() + b"\0\0"
    return bytes(datos)


def test_zip_revisa_camas_y_deja_imagen(tmp_path):
    ruta = tmp_path / "p.zip"
    caja = Manifold.cube([60, 60, 20]) - Manifold.cube([50, 50, 10]).translate([5, 5, 5])
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("pieza01.stl", stl(sopa(Manifold.cube([300, 10, 10]))))  # se ignora: hay camas/
        z.writestr("montaje/pieza01.stl", stl(sopa(Manifold.cube([300, 10, 10]))))
        z.writestr("camas/cama01.stl", stl(sopa(caja)))
        z.writestr("camas/cama02.stl", stl(sopa(Manifold.cube([10, 10, 10]))))
    r = revision.revisar_zip(ruta, KE, tmp_path)
    assert [p["nombre"] for p in r["piezas"]] == ["camas/cama01.stl", "camas/cama02.stl"]
    assert r["semaforo"] == "verde" and tipos(r["piezas"][0]) == {"soportes": "info"}
    assert (tmp_path / "revision" / r["piezas"][0]["imagen"]).read_bytes()[:4] == b"\x89PNG"
    assert "imagen" not in r["piezas"][1]


def test_generar_guarda_el_semaforo():
    p = nueva_partida(cliente, data={"cliente": "Ana", "linea": "stand", "producto": "stand-cuadrado"}).json()
    g = cliente.post(f"/api/partidas/{p['id']}/generar").json()
    rev = g["resumen"]["revision"]
    assert rev["semaforo"] in ("verde", "amarillo", "rojo") and len(rev["piezas"]) == 4
    assert rev["camas"]  # sin impresoras dadas de alta usa la KE
    assert cliente.get(f"/api/partidas/{p['id']}/revision/..%2Fsecreto").status_code == 404
    assert cliente.get(f"/api/partidas/{p['id']}/revision/no_existe.png").status_code == 404


def test_estabilidad():
    # bloque ancho y bajo: muy estable; placa alta en una base angosta: se voltea facil
    e = revision.estabilidad([sopa(Manifold.cube([100, 100, 20]))], 200)
    assert e["angulo"] == pytest.approx(np.degrees(np.arctan2(50, 10)), abs=0.1)
    assert revision.revisar_estabilidad(e)[0]["nivel"] == "verde"
    alta = Manifold.cube([100, 10, 2]) + Manifold.cube([100, 3, 200]).translate([0, 3.5, 2])
    e = revision.estabilidad([sopa(alta)], None)
    assert e["angulo"] < 5 and revision.revisar_estabilidad(e)[0]["nivel"] == "rojo"
    assert e["peso_g"] == pytest.approx((100 * 10 * 2 + 100 * 3 * 200) / 1000 * 1.24, abs=1)
    # el centro de masa fuera del apoyo: se cae solo
    chueca = Manifold.cube([10, 10, 2]) + Manifold.cube([60, 10, 4]).translate([0, 0, 2])
    assert revision.revisar_estabilidad(revision.estabilidad([sopa(chueca)], None))[0]["nivel"] == "rojo"
    # orejas de brim que bajan del piso no cuentan como apoyo
    oreja = Manifold.cube([100, 100, 20]) + Manifold.cylinder(5, 0.5, 0.5, 16).translate([200, 50, -5])
    assert revision.estabilidad([sopa(oreja)], 200)["angulo"] > 70


def test_colgador_ojo_de_cerradura():
    from app.lineas.base import Colgador
    # sigma = 6 * (F/2) * L / (b t^2); 1 kg en 1 tornillo, labio de 1 mm, cabeza 8, ranura 4.5
    sigma = revision.esfuerzo_ojo(1000, 1, 1.0, 4.5, 8.0)
    assert sigma == pytest.approx(6 * (9.81 / 2) * 1.75 / 8.0, rel=1e-6)
    ojo = Colgador("Ojo", 1, 1.0, 4.5, 8.0)
    assert revision.revisar_colgador(ojo, 500)[0]["nivel"] == "verde"
    assert revision.revisar_colgador(ojo, 3000)[0]["nivel"] == "amarillo"
    assert revision.revisar_colgador(ojo, 9000)[0]["nivel"] == "rojo"
    assert revision.revisar_colgador(Colgador("Ojo", 1, 1.0, 9.0, 8.0), 10)[0]["nivel"] == "rojo"


def test_uso_en_la_generacion():
    stand = nueva_partida(cliente, data={"cliente": "Ana", "linea": "stand", "producto": "stand-cuadrado"}).json()
    uso = cliente.post(f"/api/partidas/{stand['id']}/generar").json()["resumen"]["revision"]["uso"]
    assert uso["apoyo"] == "mesa" and uso["estabilidad"]["angulo"] > 10 and uso["avisos"][0]["tipo"] == "estabilidad"
    letrero = nueva_partida(cliente, data={"cliente": "Bea", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Hi"}'}).json()
    uso = cliente.post(f"/api/partidas/{letrero['id']}/generar").json()["resumen"]["revision"]["uso"]
    assert uso["apoyo"] == "pared" and uso["avisos"][0]["tipo"] == "colgador" and uso["supuestos"]


def test_marco_de_la_luna_de_pared_sin_pedazos_sueltos():
    from app.lineas.luna_pared import generador as lp
    for d in (300, 600):
        for pieza, *_ in lp.piezas_marco(lp.medidas(d)):
            assert len(pieza.decompose()) == 1
