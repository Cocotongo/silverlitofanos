import io
import os
import tempfile

os.environ["SILVER_DATOS"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app  # noqa: E402
from ayuda import nueva_partida  # noqa: E402

cliente = TestClient(app)


def foto():
    buf = io.BytesIO()
    Image.linear_gradient("L").resize((200, 150)).save(buf, "JPEG")
    buf.seek(0)
    return {"archivo": ("f.jpg", buf, "image/jpeg")}


def litofano():
    r = nueva_partida(cliente, data={"cliente": "Rosa María Pérez", "telefono": "8112345678", "linea": "litofano",
                                     "producto": "panel-100"}, files=foto())
    assert r.status_code == 201, r.text
    return r.json()


def test_versiones_y_liga_publica():
    p = litofano()
    pid = p["id"]
    assert "apruebe el diseño" in cliente.get(f"/api/partidas/{pid}").json()["bloqueo_produccion"]
    assert cliente.post(f"/api/partidas/{pid}/versiones").status_code == 409  # sin generar
    cliente.post(f"/api/partidas/{pid}/generar")

    v1 = cliente.post(f"/api/partidas/{pid}/versiones").json()
    assert v1["numero"] == 1 and v1["estado"] == "enviada" and v1["archivo"] == "litofano.zip" and len(v1["token"]) > 20
    assert cliente.get(f"/api/partidas/{pid}").json()["estado"] == "previa_enviada"  # pasa a diseño

    # el cliente pide cambios desde la liga
    pub = cliente.get(f"/api/publico/diseno/{v1['token']}").json()
    assert pub == {**pub, "cliente": "Rosa", "numero": 1, "estado": "enviada", "ultima": True}
    assert "precio" not in pub and "telefono" not in pub
    assert cliente.get(f"/api/publico/diseno/{v1['token']}/previa").content[:4] == b"\x89PNG"
    assert cliente.post(f"/api/publico/diseno/{v1['token']}/cambios", json={"comentario": "  "}).status_code == 422
    c = cliente.post(f"/api/publico/diseno/{v1['token']}/cambios", json={"comentario": "Más claro, porfa"}).json()
    assert c["estado"] == "cambios" and c["comentario"] == "Más claro, porfa"
    assert cliente.post(f"/api/publico/diseno/{v1['token']}/aprobar").status_code == 409  # ya respondida

    # se ajusta, se regenera y se manda v2; v1 queda como estaba
    cliente.patch(f"/api/partidas/{pid}", json={"config": {"zoom": 1.5}})
    cliente.post(f"/api/partidas/{pid}/generar")
    v2 = cliente.post(f"/api/partidas/{pid}/versiones").json()
    v3 = cliente.post(f"/api/partidas/{pid}/versiones").json()  # se mandó otra antes de que respondiera
    lista = cliente.get(f"/api/partidas/{pid}/versiones").json()
    assert [(v["numero"], v["estado"]) for v in lista] == [(1, "cambios"), (2, "reemplazada"), (3, "enviada")]
    assert cliente.get(f"/api/publico/diseno/{v2['token']}").json()["ultima"] is False
    assert cliente.post(f"/api/publico/diseno/{v2['token']}/aprobar").status_code == 409

    a = cliente.post(f"/api/publico/diseno/{v3['token']}/aprobar").json()
    assert a["estado"] == "aprobada" and a["respondida_en"]
    p = cliente.get(f"/api/partidas/{pid}").json()
    assert p["version_aprobada"] == 3 and p["estado"] == "aprobado" and p["bloqueo_produccion"] is None
    z = cliente.get(f"/api/partidas/{pid}/versiones/3/descarga")
    assert z.status_code == 200 and z.content[:2] == b"PK" and "_v3.zip" in z.headers["content-disposition"]
    assert cliente.get(f"/api/partidas/{pid}/versiones/3/previa").content[:4] == b"\x89PNG"

    # cambiar el diseño antes de producir quita la aprobacion
    b = cliente.patch(f"/api/partidas/{pid}", json={"config": {"zoom": 2}}).json()
    assert b["version_aprobada"] is None and b["estado"] == "previa_enviada" and "apruebe" in b["bloqueo_produccion"]
    assert cliente.get(f"/api/partidas/{pid}/versiones").json()[-1]["estado"] == "reemplazada"

    # aprobado en taller (por WhatsApp) y a produccion
    cliente.post(f"/api/partidas/{pid}/generar")
    v4 = cliente.post(f"/api/partidas/{pid}/versiones").json()
    assert cliente.post(f"/api/partidas/{pid}/versiones/{v4['numero']}/aprobar").json()["version_aprobada"] == 4
    assert cliente.patch(f"/api/partidas/{pid}", json={"estado": "imprimiendo"}).status_code == 200
    assert cliente.post(f"/api/partidas/{pid}/versiones").status_code == 409  # ya en produccion

    assert cliente.get("/api/publico/diseno/no-existe").status_code == 404
    # una semana después de responder, la liga vence
    from app.diseno import servicio
    servicio.DIAS_TRAS_RESPUESTA, antes = -1, servicio.DIAS_TRAS_RESPUESTA
    try:
        r = cliente.get(f"/api/publico/diseno/{v4['token']}")
        assert r.status_code == 410 and "venció" in r.json()["detail"]
    finally:
        servicio.DIAS_TRAS_RESPUESTA = antes
    assert cliente.delete(f"/api/partidas/{pid}").status_code == 204  # se lleva sus versiones
    assert cliente.get(f"/api/publico/diseno/{v4['token']}").status_code == 404


def test_lineas_sin_paso_de_diseno_no_piden_aprobacion():
    r = nueva_partida(cliente, data={"cliente": "Luis", "linea": "luna", "producto": "luna-100"})
    p = cliente.get(f"/api/partidas/{r.json()['id']}").json()  # ya aceptada y pagada
    assert p["bloqueo_produccion"] is None
    assert cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "imprimiendo"}).status_code == 200


def test_url_publica(monkeypatch):
    monkeypatch.delenv("SILVER_URL_PUBLICA", raising=False)
    assert cliente.get("/api/diseno/publicacion").json() == {"url_publica": None}
    monkeypatch.setenv("SILVER_URL_PUBLICA", "https://servidor.tu-red.ts.net/")
    assert cliente.get("/api/diseno/publicacion").json() == {"url_publica": "https://servidor.tu-red.ts.net"}


def test_liga_vence():
    from datetime import datetime, timedelta, timezone

    from app.diseno import servicio
    from app.diseno.modelos import VersionDiseno

    ahora = datetime.now(timezone.utc)
    nueva = VersionDiseno(partida_id=1, numero=1, creado=ahora - timedelta(days=29))
    assert not servicio.liga_vencida(nueva, ahora)
    assert servicio.liga_vencida(VersionDiseno(partida_id=1, numero=1, creado=ahora - timedelta(days=31)), ahora)
    # ya respondida: unos días para que el cliente la vuelva a ver, luego vence (fecha sin zona, como SQLite)
    respondida = VersionDiseno(partida_id=1, numero=1, creado=ahora,
                               respondida_en=(ahora - timedelta(days=8)).replace(tzinfo=None))
    assert servicio.liga_vencida(respondida, ahora)
    respondida.respondida_en = ahora - timedelta(days=2)
    assert not servicio.liga_vencida(respondida, ahora)


def test_vista_3d_y_angulos_en_la_liga():
    """La liga trae una copia ligera del modelo y 4 fotos de angulos, nunca el STL de produccion."""
    import gzip
    import zipfile

    from app.diseno import vista3d
    from app.nucleo.db import ARCHIVOS

    p = litofano()
    cliente.post(f"/api/partidas/{p['id']}/generar")
    v = cliente.post(f"/api/partidas/{p['id']}/versiones").json()
    pub = cliente.get(f"/api/publico/diseno/{v['token']}").json()
    assert pub["modelo_3d"] is True and pub["angulos"] == ["frente", "tres_cuartos", "lado", "arriba"]

    r = cliente.get(f"/api/publico/diseno/{v['token']}/modelo")
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"
    grupos = vista3d.decodificar(r.content)  # httpx ya lo descomprimio
    triangulos = sum(len(f) for _, _, f in grupos)
    assert 1000 < triangulos <= vista3d.TRIANGULOS_MAX

    # la copia ligera conserva el tamano del panel (100 mm de foto + marco) pero no es el STL de produccion
    zips = sorted(ARCHIVOS.glob("*/versiones/v1/litofano.zip"), key=lambda f: f.stat().st_mtime)
    with zipfile.ZipFile(zips[-1]) as z:
        stl = z.read(z.namelist()[0])
    assert len(stl) > 5 * len(gzip.compress(r.content))
    v_min = min(vv.min(0) for _, vv, _ in grupos)
    v_max = max(vv.max(0) for _, vv, _ in grupos)
    produccion = vista3d.leer_stl(stl).reshape(-1, 3)
    assert abs((v_max - v_min)[0] - (produccion.max(0) - produccion.min(0))[0]) < 2

    for n in range(1, 5):
        a = cliente.get(f"/api/publico/diseno/{v['token']}/angulo/{n}")
        assert a.status_code == 200 and a.content[:4] == b"\x89PNG"
    assert cliente.get(f"/api/publico/diseno/{v['token']}/angulo/5").status_code == 404
    assert cliente.get(f"/api/publico/diseno/no-existe/modelo").status_code == 404


def test_version_sin_vista_3d_sale_igual(monkeypatch):
    """Si preparar la vista 3D falla, la version se manda con la foto de siempre."""
    from app.diseno import vista3d

    def falla(*a, **k):
        raise RuntimeError("malla rota")
    monkeypatch.setattr(vista3d, "generar", falla)
    p = litofano()
    cliente.post(f"/api/partidas/{p['id']}/generar")
    v = cliente.post(f"/api/partidas/{p['id']}/versiones")
    assert v.status_code == 201
    pub = cliente.get(f"/api/publico/diseno/{v.json()['token']}").json()
    assert pub["modelo_3d"] is False and pub["angulos"] == []
    assert cliente.get(f"/api/publico/diseno/{v.json()['token']}/modelo").status_code == 404


def test_codificar_y_simplificar():
    import numpy as np

    from app.diseno import vista3d
    from app.lineas.base import DE_PIE

    # una rejilla fina de 200x200 celdas (80 000 triangulos) se reduce y vuelve igual de grande
    n = 200
    x, y = np.meshgrid(np.linspace(0, 100, n + 1), np.linspace(0, 50, n + 1))
    v = np.stack([x, y, np.sin(x / 7) * 2], -1)
    a, b, c, d = v[:-1, :-1], v[:-1, 1:], v[1:, 1:], v[1:, :-1]
    tri = np.concatenate([np.stack([a, b, c], -2), np.stack([a, c, d], -2)]).reshape(-1, 3, 3).astype(np.float32)
    pieza = vista3d.Pieza("cara_blanco.stl", tri, vista3d.color_de("cara_blanco.stl"))
    res = vista3d.simplificar([pieza], 20_000)
    assert sum(len(f) for _, _, f in res) <= 20_000
    (color, vv, ff), = vista3d.decodificar(vista3d.codificar(res))
    assert color == (238, 232, 218) and len(ff) == len(res[0][2])
    assert np.allclose(vv.min(0)[:2], [0, 0], atol=0.6) and np.allclose(vv.max(0)[:2], [100, 50], atol=0.6)

    # de pie: lo que miraba a +Z mira a -Y
    de_pie = vista3d.transformar(np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 5]]], np.float32), DE_PIE)
    assert np.allclose(de_pie[0, 2], [0, -5, 1])

    img = vista3d.foto(vista3d.decodificar(vista3d.codificar(res)), -35, 22, (200, 150))
    assert img.size == (200, 150) and img.getpixel((100, 75)) != vista3d.FONDO
