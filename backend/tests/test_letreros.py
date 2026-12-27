import io
import os
import tempfile
import zipfile

import pytest

os.environ.setdefault("SILVER_DATOS", tempfile.mkdtemp())

from fastapi.testclient import TestClient  # noqa: E402

from app.lineas.letrero import generador  # noqa: E402
from app.main import app  # noqa: E402
from ayuda import aprobar_diseno, nueva_partida  # noqa: E402

cliente = TestClient(app)


def test_perfiles_editables():
    perfiles = cliente.get("/api/lineas/letrero/perfiles").json()
    assert perfiles and perfiles[0]["ancho_tira"] == 10 and perfiles[0]["alto_tunel"] == 13
    assert perfiles[0]["holgura_union"] == 0.2
    nuevo = cliente.post("/api/lineas/letrero/perfiles", json={"nombre": "Tira 8 mm", "proveedor": "X",
                                                               "ancho_tira": 8}).json()
    assert nuevo["ancho_tira"] == 8 and nuevo["pared"] == 9.2
    e = cliente.patch(f"/api/lineas/letrero/perfiles/{nuevo['id']}", json={"alto_tunel": 11}).json()
    assert e["alto_tunel"] == 11 and e["ancho_tira"] == 8
    assert cliente.patch(f"/api/lineas/letrero/perfiles/{nuevo['id']}", json={"ancho_tira": -1}).status_code == 422
    assert cliente.post("/api/lineas/letrero/perfiles", json={"ancho_tira": 8}).status_code == 422
    assert cliente.delete(f"/api/lineas/letrero/perfiles/{nuevo['id']}").status_code == 204


def test_pedido_de_letrero():
    assert "Pacifico-Regular" in cliente.get("/api/lineas/letrero/fuentes").json()
    r = nueva_partida(cliente, data={"cliente": "Bea", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Hola Ana", "fuente": "Pacifico-Regular"}'})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["estado"] == "nuevo" and p["config"]["altura"] == 90 and p["archivo"] == ""
    assert cliente.get("/api/lineas/letrero/ensayo", params={"texto": "Hola Ana"}).content[:4] == b"\x89PNG"

    g = cliente.post(f"/api/partidas/{p['id']}/generar").json()
    assert g["generado"] and g["resumen"]["piezas"] >= 2 and g["resumen"]["perfil"]["ancho_tira"] == 10
    z = zipfile.ZipFile(io.BytesIO(cliente.get(f"/api/partidas/{p['id']}/descarga").content))
    nombres = z.namelist()
    assert "pieza01_carcasa.stl" in nombres and "pieza01_cubierta.stl" in nombres and "perfil.txt" in nombres
    assert any(n.startswith("camas/cama01_carcasa") for n in nombres) and "camas/LEEME.txt" in nombres
    assert [c["parte"] for c in g["resumen"]["camas"]][0] == "carcasa"
    assert cliente.get(f"/api/lineas/letrero/partidas/{p['id']}/camas.png").content[:4] == b"\x89PNG"
    sueltas = cliente.get(f"/api/lineas/letrero/partidas/{p['id']}/piezas").json()
    assert "pieza01_carcasa.stl" in sueltas and not any("/" in n for n in sueltas)
    assert len(cliente.get(f"/api/lineas/letrero/partidas/{p['id']}/piezas/pieza01_carcasa.stl").content) > 84
    assert cliente.get(f"/api/lineas/letrero/partidas/{p['id']}/piezas/..%2Fx.stl").status_code == 404

    assert cliente.patch(f"/api/partidas/{p['id']}", json={"config": {"fuente": "Comic"}}).status_code == 422
    assert cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "armando"}).status_code == 409  # sin diseño aprobado
    assert aprobar_diseno(cliente, p["id"])["estado"] == "aprobado"
    assert cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "armando"}).json()["estado"] == "armando"
    # en produccion ya no se cambia el diseño aprobado
    assert cliente.patch(f"/api/partidas/{p['id']}", json={"config": {"texto": "Hola"}}).status_code == 409


def test_geometria():
    p = generador.Perfil()
    d = generador.disenar("Pretty Cutters", "Lobster-Regular", 120, p)
    # ninguna pieza pasa de la cama y entre piezas queda la holgura
    for t in d["piezas"]:
        b = t["contorno"].bounds
        assert b[2] - b[0] <= p.pieza_max and b[3] - b[1] <= p.pieza_max
    for a, b in zip(d["piezas"], d["piezas"][1:]):
        if a["palabra"] is b["palabra"]:
            assert abs(b["caja"].bounds[0] - a["caja"].bounds[2] - p.holgura_union) < 1e-6
    # P y r no se tocan: tunel del ancho de la tira + holgura
    t = d["palabras"][0]["tuneles"]
    assert not t.is_empty and t.minimum_rotated_rectangle.length > 0
    piezas = generador.construir(d, p)
    for pz in piezas:
        assert pz["carcasa"].status().name == "NoError" and pz["carcasa"].volume() > 0
        assert abs(pz["cubierta"].bounding_box()[5] - pz["cubierta"].bounding_box()[2] - 20) < 1e-6
    # la cubierta entra en el alojamiento con su holgura
    assert abs(p.escalon - p.tapa_holgura - p.tapa_pared) < 1e-9


@pytest.mark.parametrize("estilo", ["relleno", "neon", "perforado"])
def test_pinza_del_cable(estilo):
    from shapely.geometry import Polygon

    p = generador.Perfil()
    d = generador.disenar("Hola Ana", "Pacifico-Regular", 120, p, estilo)
    con = generador.construir(d, p)
    sin = generador.construir(d, generador.Perfil(pinza_cable=0))
    clave = "cubierta" if estilo == "perforado" else "carcasa"  # en perforado la salida va en la tapa
    for t, a, b in zip(d["piezas"], con, sin):
        extra = a[clave].volume() - b[clave].volume()
        if not t.get("cable"):
            assert abs(extra) < 1e-6
            continue
        # aletas en zigzag: al menos 2, de 2 mm de grueso y pinza_alto de alto
        assert a[clave].status().name == "NoError" and extra > 2 * 2 * p.pinza_alto * p.pinza_cable
        hueco = t["palabra"]["canal"] if estilo != "perforado" else t["contorno"].buffer(-p.perf_pared)
        salida = generador._cable(hueco, t["caja"], p)
        aletas = generador._pinza(hueco.intersection(t["caja"]), salida, p)
        assert len(generador._poligonos(aletas)) >= 2 and not aletas.intersects(salida)
    assert generador._pinza(Polygon(), Polygon(), p).is_empty


def test_tira_mas_ancha_avisa():
    ancha = generador.Perfil(ancho_tira=20)
    assert generador.disenar("Hola", "Pacifico-Regular", 60, ancha)["advertencias"]


def test_colas_de_milano_embonan():
    p = generador.Perfil()
    d = generador.disenar("Pretty Cutters", "Lobster-Regular", 120, p)
    piezas = generador.construir(d, p)
    for (a, ta), (b, tb) in zip(zip(piezas, d["piezas"]), zip(piezas[1:], d["piezas"][1:])):
        if ta["palabra"] is not tb["palabra"]:
            continue
        # cada union lleva al menos una cola y las piezas no chocan entre si
        assert not (ta["machos"].is_empty and tb["machos"].is_empty)
        assert (a["carcasa"] ^ b["carcasa"]).volume() < 0.01
    sin = generador.Perfil(cola_largo=0)
    assert all(t.get("machos") is None or t["machos"].is_empty
               for t in generador.disenar("Pretty Cutters", "Lobster-Regular", 120, sin)["piezas"])


def test_migra_perfiles_viejos():
    from sqlalchemy import create_engine, inspect, text

    from app.nucleo.migracion import subir

    engine = create_engine(f"sqlite:///{tempfile.mkdtemp()}/v.db")
    with engine.begin() as con:
        con.execute(text("CREATE TABLE perfil_led (id INTEGER PRIMARY KEY, nombre VARCHAR, ancho_tira FLOAT)"))
        con.execute(text("INSERT INTO perfil_led VALUES (1, 'viejo', 10)"))
    subir(engine, "0001")
    with engine.connect() as con:
        assert "cola_largo" in {c["name"] for c in inspect(con).get_columns("perfil_led")}
        assert con.execute(text("SELECT cola_holgura FROM perfil_led")).scalar() == 0.2  # perfiles viejos conservan su valor
    subir(engine)
    with engine.connect() as con:
        assert con.execute(text("SELECT pinza_cable, pinza_alto FROM perfil_led")).one() == (2.8, 6.0)


def test_prueba_de_union():
    r = generador.prueba_union("Pretty Cutters", "Lobster-Regular", 120, generador.Perfil(), (0.15, 0.3))
    assert r["colas"] >= 1 and len(r["pares"]) == 2
    for par in r["pares"]:
        for m in (par["izq"], par["der"]):
            assert m.status().name == "NoError" and m.volume() > 0 and len(m.decompose()) == 1
            assert m.bounding_box()[5] <= 28.01
        assert (par["izq"] ^ par["der"]).volume() < 1e-3  # las piezas no chocan
    pid = cliente.get("/api/lineas/letrero/perfiles").json()[0]["id"]
    z = cliente.get(f"/api/lineas/letrero/perfiles/{pid}/prueba-union", params={"holguras": "0.2"})
    assert z.status_code == 200
    nombres = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "LEEME.txt" in nombres and len([n for n in nombres if n.endswith(".stl")]) == 2
    assert cliente.get(f"/api/lineas/letrero/perfiles/{pid}/prueba-union", params={"holguras": "x"}).status_code == 422


def test_trazos_delgados_y_revision():
    p = generador.Perfil()
    d = generador.disenar("Pretty Cutters", "Lobster-Regular", 120, p)
    assert any("menos de 12 mm" in a for a in d["advertencias"])
    assert sum(w["delgado"].area for w in d["palabras"]) > 0
    r = cliente.get("/api/lineas/letrero/revision", params={"texto": "Pretty Cutters", "fuente": "Lobster-Regular"})
    assert r.status_code == 200 and r.json()["piezas"] >= 2 and r.json()["advertencias"]
    # ninguna pieza (con la cola que sobresale) pasa de la medida maxima, ni queda diminuta
    for t in d["piezas"]:
        b = t["contorno"].bounds
        assert b[2] - b[0] <= p.pieza_max - p.cola_largo and b[2] - b[0] > 40


def test_estilo_neon():
    p = generador.Perfil()
    assert {e["id"] for e in cliente.get("/api/lineas/letrero/estilos").json()} == {"relleno", "neon", "perforado", "retro", "doble"}
    d = generador.disenar("Pretty Cutters", "Lobster-Regular", 120, p, "neon")
    assert not any("menos de" in a for a in d["advertencias"])
    for w in d["palabras"]:
        # el tubo es de ancho parejo: cabe la tira en todo el canal
        casi = generador.Perfil(holgura_tira=p.holgura_tira - 0.1)
        assert generador.delgados(w["canal"], casi).is_empty
    piezas = generador.construir(d, p)
    assert all(len(pz["carcasa"].decompose()) == 1 and pz["carcasa"].volume() > 0 for pz in piezas)
    r = nueva_partida(cliente, data={"cliente": "Neo", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Hola", "estilo": "neon"}'})
    assert r.status_code == 201 and r.json()["config"]["estilo"] == "neon"
    assert nueva_partida(cliente, data={"cliente": "X", "linea": "letrero", "producto": "letrero-chico",
                                              "config": '{"texto": "Hola", "estilo": "otro"}'}).status_code == 422


def test_estilo_perforado():
    p = generador.Perfil()
    d = generador.disenar("Wa", "Lobster-Regular", 150, p, "perforado")
    assert all(len(generador._poligonos(w["agujeros"])) > 50 for w in d["palabras"])
    piezas = generador.construir(d, p)
    for pz in piezas:
        montado = dict(pz["montaje"])["frente"]
        for m in (pz["carcasa"], pz["cubierta"], montado):
            assert m.status().name == "NoError" and len(m.decompose()) == 1 and m.volume() > 0
        # el frente se imprime boca abajo (desde z=0) y montado no choca con la tapa
        assert abs(pz["carcasa"].bounding_box()[2]) < 1e-6
        assert (montado ^ pz["cubierta"]).volume() < 1e-3
        assert montado.bounding_box()[5] == p.profundidad
    # sin agujeros en costados el frente pesa mas (menos huecos)
    sin = generador.Perfil(perf_costados=0)
    m0 = generador.construir(generador.disenar("W", "Lobster-Regular", 150, sin, "perforado"), sin)[0]["carcasa"]
    m1 = generador.construir(generador.disenar("W", "Lobster-Regular", 150, p, "perforado"), p)[0]["carcasa"]
    assert m0.volume() > m1.volume()
    r = cliente.get("/api/lineas/letrero/revision", params={"texto": "Wa", "fuente": "Lobster-Regular",
                                                          "altura": 150, "estilo": "perforado"})
    assert r.status_code == 200 and r.json()["piezas"] == len(piezas)
    assert cliente.get("/api/lineas/letrero/perfiles").json()[0]["perf_paso"] == 5



def test_fuentes_y_cotizacion():
    detalle = cliente.get("/api/lineas/letrero/fuentes/detalle").json()
    ids = {f["id"] for f in detalle}
    assert len(detalle) >= 14 and {"Pacifico-Regular", "BebasNeue-Regular", "DancingScript-Bold"} <= ids
    assert all(f["nombre"] and f["tipo"] for f in detalle)
    p = generador.Perfil()
    for f in ("BebasNeue-Regular", "DancingScript-Bold", "Yellowtail-Regular"):
        assert generador.disenar("Señal Año", f, 100, p)["piezas"]
    r = generador.revisar("Pretty Cutters", "Lobster-Regular", 120, p)
    assert r["gramos"] > 100 and r["filamento_m"] > 10 and 1.5 < r["tira_m"] < 6 and 1 <= r["impresiones"] <= r["piezas"]
    from app.lineas.letrero import camas
    assert len(camas.acomodar([(100, 100)] * 4, 220)) == 1 and len(camas.acomodar([(200, 200)] * 3, 220)) == 3
    assert len(camas.acomodar([(30, 200)] * 6, 220)) == 1  # se giran y caben juntas


LOGO = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">
  <path d="M60 90 C20 60 10 40 25 25 C40 10 55 20 60 30 C65 20 80 10 95 25 C110 40 100 60 60 90 Z" fill="#c00"/>
  <circle cx="150" cy="50" r="40" fill="black"/><circle cx="150" cy="50" r="22" fill="#fff"/>
</svg>"""


def test_logo_svg():
    from app.lineas.letrero import logo
    r = cliente.post("/api/lineas/letrero/logos", files={"archivo": ("logo.svg", LOGO, "image/svg+xml")})
    assert r.status_code == 201, r.text
    ident = r.json()["id"]
    assert cliente.get(f"/api/lineas/letrero/logos/{ident}.svg").status_code == 200
    assert cliente.get("/api/lineas/letrero/logos/../x.svg").status_code == 404
    # lo blanco encima del circulo negro es un hueco: queda un aro
    figuras = logo.formas(ident, 100)[0]
    assert len(figuras) == 2 and any(len(q.interiors) == 1 for q in figuras)
    assert max(q.bounds[3] for q in figuras) - min(q.bounds[1] for q in figuras) == pytest.approx(100, abs=0.5)
    rev = cliente.get("/api/lineas/letrero/revision", params={"texto": "Logo", "logo": ident, "altura": 100}).json()
    assert rev["piezas"] >= 1 and rev["medidas"].startswith(("2", "1"))
    assert cliente.post("/api/lineas/letrero/logos", files={"archivo": ("a.svg", b"hola", "image/svg+xml")}).status_code == 422
    p = nueva_partida(cliente, data={"cliente": "Logo", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Cafe", "logo": "%s", "altura": 100}' % ident}).json()
    assert p["config"]["logo"] == ident
    assert cliente.post(f"/api/partidas/{p['id']}/generar").json()["generado"]
    assert nueva_partida(cliente, data={"cliente": "X", "linea": "letrero", "producto": "letrero-chico",
                                              "config": '{"logo": "abcdefabcdef"}'}).status_code == 422


@pytest.mark.parametrize("estilo", ["retro", "doble"])
def test_estilos_con_halo(estilo):
    p = generador.Perfil()
    d = generador.disenar("Wa", "Lobster-Regular", 150, p, estilo)
    assert d["estilo"] == estilo and all(w["agujeros"].is_empty for w in d["palabras"])
    piezas = generador.construir(d, p)
    for pz in piezas:
        partes = dict(pz["montaje"])
        for m in [pz["carcasa"], *partes.values()] + ([pz["cubierta"]] if pz["cubierta"] is not None else []):
            assert m.status().name == "NoError" and m.volume() > 0
        # armado: de la pared (z=0) al frente (profundidad), sin piezas encimadas
        b = [m.bounding_box() for m in partes.values()]
        assert min(x[2] for x in b) == pytest.approx(0, abs=1e-6)
        assert max(x[5] for x in b) == pytest.approx(p.profundidad, abs=1e-6)
        if estilo == "retro":
            assert pz["cubierta"] is None and pz.get("separadores") is None
        else:
            assert (partes["cuerpo"] ^ partes["cubierta"]).volume() < 1e-3
            assert pz["separadores"] is not None
            # los separadores encajan en los agujeros del tabique: armados no chocan con el cuerpo
            assert pz["carcasa"].bounding_box()[2] == pytest.approx(0, abs=1e-6)
    r = nueva_partida(cliente, data={"cliente": "Halo", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Hi", "estilo": "%s"}' % estilo}).json()
    g = cliente.post(f"/api/partidas/{r['id']}/generar").json()
    partes = {c["parte"] for c in g["resumen"]["camas"]}
    assert partes == ({"frente"} if estilo == "retro" else {"cuerpo", "cubierta", "separadores"})
    sueltas = cliente.get(f"/api/lineas/letrero/partidas/{r['id']}/piezas").json()
    assert sueltas and all(cliente.get(f"/api/lineas/letrero/partidas/{r['id']}/piezas/{n}").status_code == 200
                           for n in sueltas)


def test_colgador_de_bola():
    from app.lineas.letrero import colgador
    p = generador.Perfil()
    b, s = colgador.bola(p), colgador.soquete(p)
    for m in (b, s):
        assert m.status().name == "NoError" and m.volume() > 0
        assert m.bounding_box()[2] == pytest.approx(0, abs=1e-6)  # se imprime desde la cama
    # la bola es mas grande que la boca: traba; y la cavidad le deja juego
    assert colgador.datos(p)["apriete"] == pytest.approx(1.2) and not colgador.datos(p)["avisos"]
    suelto = generador.Perfil(bola_boca=10.5)
    assert any("no va a trabar" in a for a in colgador.datos(suelto)["avisos"])
    pid = cliente.get("/api/lineas/letrero/perfiles").json()[0]["id"]
    z = zipfile.ZipFile(io.BytesIO(cliente.get(f"/api/lineas/letrero/perfiles/{pid}/colgador-bola",
                                               params={"cantidad": 3}).content))
    assert {"bola.stl", "soquete.stl", "cama_3_bolas.stl", "cama_3_soquetes.stl", "LEEME.txt"} <= set(z.namelist())


def test_logo_engrosado_quita_zonas_rojas():
    from app.lineas.letrero import generador, logo
    from app.lineas.letrero.generador import Perfil

    # aro delgado (6 mm a 150 mm de alto) con un hueco grande: en relleno la tira no cabe en el aro
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 150 150">'
           b'<path fill-rule="evenodd" d="M75 0 A75 75 0 1 0 75.01 0 Z M75 6 A69 69 0 1 0 75.01 6 Z"/></svg>')
    ident = logo.guardar(svg)
    delgado = generador.revisar("aro", f"logo:{ident}", 150, Perfil(), "relleno")
    grueso = generador.revisar("aro", f"logo:{ident}@3", 150, Perfil(), "relleno")
    assert delgado["advertencias"] and not grueso["advertencias"]


@pytest.mark.parametrize("tipo", ["peana", "pila"])
def test_peana(tipo):
    from app.lineas.letrero import peana
    p = generador.Perfil()
    d = generador.disenar("Hola Ana", "Pacifico-Regular", 90, p)
    pb = peana.construir(d, p, tipo)
    md = pb["medidas"]
    for m in pb["tramos"] + pb["tapas"] + [pb["armada"]]:
        assert m.status().name == "NoError" and m.volume() > 0
    # cada tramo cabe en la cama, se imprime desde z=0 y la tapa une los tramos (cortes distintos)
    for t in pb["tramos"] + pb["tapas"]:
        b = t.bounding_box()
        assert b[3] - b[0] <= p.pieza_max + 0.01 and b[2] == pytest.approx(0, abs=1e-6)
    assert len(pb["tapas"]) == len(pb["tramos"]) + (1 if len(pb["tramos"]) > 1 else 0)
    # armada: el letrero entra `peana_ranura` mm y la peana queda abajo, sin chocar con las piezas
    b = pb["armada"].bounding_box()
    assert b[4] == pytest.approx(md["y_letrero"] + p.peana_ranura, abs=1e-6)
    assert b[2] == pytest.approx(-p.peana_margen, abs=1e-6)
    for pz in generador.construir(d, p):
        for _, m in pz["montaje"]:
            assert (m ^ pb["armada"]).volume() < 1e-3
    r = nueva_partida(cliente, data={"cliente": "Base", "linea": "letrero", "producto": "letrero-chico",
                                           "config": '{"texto": "Hi", "base": "%s"}' % tipo}).json()
    g = cliente.post(f"/api/partidas/{r['id']}/generar").json()["resumen"]
    assert g["base"] == tipo and g["base_gramos"] > 0 and ("autonomia_h" in g) == (tipo == "pila")
    assert {"base", "tapa_base"} <= {c["parte"] for c in g["camas"]}
    assert "base.stl" in cliente.get(f"/api/lineas/letrero/partidas/{r['id']}/piezas").json()
    rev = cliente.get("/api/lineas/letrero/revision", params={"texto": "Hi", "base": tipo}).json()
    assert rev["base_medidas"] and rev["gramos"] > rev["base_gramos"]
    assert cliente.get("/api/lineas/letrero/ensayo", params={"texto": "Hi", "base": tipo}).content[:4] == b"\x89PNG"


def test_peana_invalida():
    assert cliente.get("/api/lineas/letrero/revision", params={"texto": "Hi", "base": "mesa"}).status_code == 422
    assert nueva_partida(cliente, data={"cliente": "X", "linea": "letrero", "producto": "letrero-chico",
                                        "config": '{"base": "mesa"}'}).status_code == 422
    assert {b["id"] for b in cliente.get("/api/lineas/letrero/bases").json()} == {"ninguna", "peana", "pila", "caja"}


def test_caja_de_pila_atras():
    from app.lineas.letrero import caja_pila
    p = generador.Perfil()
    d = generador.disenar("Hola Ana", "Pacifico-Regular", 120, p)
    cb = caja_pila.construir(d, p)
    for m in [cb["caja"], cb["tapa"], *cb["patas"], cb["armada"]]:
        assert m.status().name == "NoError" and m.volume() > 0
    assert cb["caja"].bounding_box()[2] == pytest.approx(0, abs=1e-6) and len(cb["patas"]) >= 2
    # armada: atras del letrero (z <= 0), sin chocar con ninguna pieza
    assert cb["armada"].bounding_box()[5] == pytest.approx(0, abs=1e-6)
    for pz in generador.construir(d, p):
        for _, m in pz["montaje"]:
            assert (m ^ cb["armada"]).volume() < 1e-3
    with pytest.raises(ValueError):
        caja_pila.construir(generador.disenar("Hi", "Pacifico-Regular", 120, p, "retro"), p)
    r = nueva_partida(cliente, data={"cliente": "Caja", "linea": "letrero", "producto": "letrero-chico",
                                     "config": '{"texto": "Hi", "base": "caja"}'}).json()
    g = cliente.post(f"/api/partidas/{r['id']}/generar").json()["resumen"]
    assert g["base"] == "caja" and g["autonomia_h"] > 0
    assert {"caja_pila", "tapa_caja"} <= {c["parte"] for c in g["camas"]}  # en uno chico no siempre hay patas
    assert cliente.get("/api/lineas/letrero/ensayo", params={"texto": "Hi", "base": "caja"}).content[:4] == b"\x89PNG"
