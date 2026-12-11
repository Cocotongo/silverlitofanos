import io
import os
import tempfile
import zipfile

os.environ.setdefault("SILVER_DATOS", tempfile.mkdtemp())

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app.main import app  # noqa: E402
from ayuda import nueva_partida  # noqa: E402

cliente = TestClient(app)


def logo_jpg() -> bytes:
    """Logo redondo oscuro con detalles claros, sobre fondo blanco (como suelen llegar)."""
    im = Image.new("RGB", (400, 400), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((40, 40, 360, 360), fill=(110, 20, 40))
    d.rectangle((150, 120, 250, 280), fill="white")
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


def test_linea_registrada():
    lineas = {l["id"]: l for l in cliente.get("/api/lineas").json()}
    s = lineas["stand"]
    assert {p["id"] for p in s["productos"]} == {"stand-cuadrado", "stand-vertical", "stand-horizontal"}
    assert s["archivo"]["requerido"] is False


def test_stand_con_logo_genera_piezas_qr_y_nfc():
    r = nueva_partida(cliente, data={"cliente": "Yes&Chic", "linea": "stand", "producto": "stand-vertical",
                                     "config": '{"nombre": "Yes&Chic", "nfc_enlace": "https://wa.me/528100000000"}'},
                      files={"archivo": ("logo.jpg", logo_jpg(), "image/jpeg")})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["precio"] == 450 and p["config"]["formato"] == "vertical"
    g = cliente.post(f"/api/partidas/{p['id']}/generar")
    assert g.status_code == 200, g.text
    res = g.json()["resumen"]
    assert res["medidas"] == "120×180 mm" and res["piezas"] == 4 and res["gramos"] > 30
    assert cliente.get(f"/api/partidas/{p['id']}/previa").headers["content-type"] == "image/png"
    z = zipfile.ZipFile(io.BytesIO(cliente.get(f"/api/partidas/{p['id']}/descarga").content))
    nombres = z.namelist()
    assert {"qr_para_imprimir.pdf", "LEEME.txt", "vista_frente.png"} <= set(nombres)
    assert sum(n.endswith(".stl") for n in nombres) == 4 and any("_logo_" in n for n in nombres)
    leeme = z.read("LEEME.txt").decode()
    assert "NFC" in leeme and "https://wa.me/528100000000" in leeme


def test_stand_sin_logo_usa_iniciales_y_sin_nfc():
    r = nueva_partida(cliente, data={"cliente": "Ana", "linea": "stand", "producto": "stand-horizontal",
                                     "config": '{"nombre": "Fancy Coquette", "nfc": false, "redes": '
                                               '[{"tipo": "tiktok", "enlace": "https://tiktok.com/@fancy"}]}'})
    assert r.status_code == 201, r.text
    g = cliente.post(f"/api/partidas/{r.json()['id']}/generar")
    assert g.status_code == 200, g.text
    z = zipfile.ZipFile(io.BytesIO(cliente.get(f"/api/partidas/{r.json()['id']}/descarga").content))
    assert "etiqueta NTAG213" not in z.read("LEEME.txt").decode()


def test_validaciones():
    r = nueva_partida(cliente, data={"cliente": "Ana", "linea": "stand", "producto": "stand-cuadrado"})
    pid = r.json()["id"]
    assert cliente.patch(f"/api/partidas/{pid}", json={"config": {"color_placa": {"nombre": "x", "hex": "rojo"}}}).status_code == 422
    assert cliente.patch(f"/api/partidas/{pid}", json={"config": {"formato": "redondo"}}).status_code == 422
    malo = nueva_partida(cliente, data={"cliente": "Ana", "linea": "stand", "producto": "stand-cuadrado"},
                         files={"archivo": ("logo.svg", b"<svg/>", "image/svg+xml")})
    assert malo.status_code == 400


def test_cuatro_redes_caben_en_los_tres_formatos():
    from app.lineas.stand import ConfigStand, banner, generador

    redes = [{"tipo": t, "enlace": f"https://x.com/{t}"} for t in ("facebook", "instagram", "whatsapp", "tiktok")]
    for formato in ("cuadrado", "vertical", "horizontal"):
        c = ConfigStand(formato=formato, redes=redes, nombre="Yes & Chic", subtitulo="Accesorios")
        d = generador.disenar(banner(c, None))
        assert len(d["ventanas"]) == 4
        # los QR no se enciman entre ellos
        v = d["ventanas"]
        assert all(not v[i].intersects(v[j]) for i in range(4) for j in range(i + 1, 4))


def test_placa_lleva_orejas_en_las_esquinas():
    from app.lineas.stand import ConfigStand, banner, generador

    b = banner(ConfigStand(formato="cuadrado"), None)
    _, piezas, pasos = generador.construir(b)
    x0, y0, z0, x1, y1, z1 = piezas["placa"].bounding_box()
    r = generador.OREJA_DIAM / 2
    assert x0 < -r + 0.5 and y0 < -r + 0.5 and x1 > b.ancho + r - 0.5   # sobresalen de la placa
    assert any("orejas" in p for p in pasos["placa"])


def test_icono_nice_disponible():
    from app.lineas.stand import ConfigStand, generador

    c = ConfigStand(redes=[{"tipo": "nice", "enlace": "https://nice.com.mx"}])
    assert c.redes[0].tipo.value == "nice"
    assert generador.icono("nice", 20).area > 100


def test_cambiar_logo_de_un_stand_ya_creado():
    r = nueva_partida(cliente, data={"cliente": "Yes&Chic", "linea": "stand", "producto": "stand-cuadrado",
                                     "config": '{"nombre": "Yes&Chic"}'},
                      files={"archivo": ("logo.jpg", logo_jpg(), "image/jpeg")})
    pid = r.json()["id"]
    assert cliente.post(f"/api/partidas/{pid}/generar").json()["generado"] is True
    png = io.BytesIO()
    Image.new("RGB", (300, 300), "black").save(png, "PNG")
    c = cliente.put(f"/api/partidas/{pid}/archivos", files={"archivos": ("nuevo.png", png.getvalue(), "image/png")})
    assert c.status_code == 200, c.text
    p = c.json()
    assert p["archivos"] == ["original.png"] and p["generado"] is False  # hay que volver a generar
    assert cliente.get(f"/api/partidas/{pid}/archivo").headers["content-type"] == "image/png"
    malo = cliente.put(f"/api/partidas/{pid}/archivos", files={"archivos": ("x.txt", b"hola", "text/plain")})
    assert malo.status_code == 400
    assert cliente.get(f"/api/partidas/{pid}").json()["archivos"] == ["original.png"]


def test_tarjeta_con_segunda_cuenta():
    from app.lineas.stand import ConfigStand, banner, generador

    una = generador.tarjeta_2d(banner(ConfigStand(), None))[1]
    dos = generador.tarjeta_2d(banner(ConfigStand(tarjeta2="012 180 00123456789 0"), None))[1]
    assert dos.area > una.area
    assert dos.bounds[1] > 1 and dos.bounds[3] < 46 - 1 and dos.bounds[2] < 72 - 1  # todo dentro de la tarjeta
