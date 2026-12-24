"""Rutas de Redes: conexión con Meta, publicar o programar, fotos de un producto, textos con IA y asistente."""
import io
import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("SILVER_DATOS", tempfile.mkdtemp())
os.environ.setdefault("SILVER_REDES_TRABAJADOR", "0")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app  # noqa: E402
from app.redes import api, cola, ia  # noqa: E402
from app.redes import meta as ms  # noqa: E402
from ayuda import nueva_partida  # noqa: E402

cliente = TestClient(app)


def _png(w=400, h=400):
    out = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def meta(monkeypatch):
    """Conecta Silver con una página de mentiras y guarda lo que se le manda a Meta."""
    llamadas = []
    monkeypatch.setattr(ms.MetaClient, "check",
                        lambda self: {"pagina": "Silver 3D Print", "instagram": "silverprints3d", "ig_user_id": "IG"})

    def fb(self, text, images, when=None):
        llamadas.append(("facebook", text, len(images), when))
        return {"id": "PAGE_1", "url": "https://www.facebook.com/PAGE_1"}

    def ig(self, text, images):
        llamadas.append(("instagram", text, len(images), None))
        return {"id": "IG_1", "url": "https://www.instagram.com/p/x"}

    monkeypatch.setattr(ms.MetaClient, "publish_facebook", fb)
    monkeypatch.setattr(ms.MetaClient, "publish_instagram", ig)
    monkeypatch.setattr(ms.MetaClient, "delete", lambda self, object_id: llamadas.append(("delete", object_id)))
    ms.save_meta_config("PAGE", "TOKEN", "IG")
    api._cuenta_cache.clear()
    yield llamadas
    ms.forget_meta_config()
    api._cuenta_cache.clear()
    for p in cola.load_posts(api.CARPETA):
        cola.delete_post(api.CARPETA, p["id"])


def test_sin_conexion_no_publica():
    ms.forget_meta_config()
    api._cuenta_cache.clear()
    e = cliente.get("/api/redes/estado").json()
    assert e["conectado"] is False
    r = cliente.post("/api/redes/publicaciones", data={"texto_facebook": "Hola"})
    assert r.status_code == 409 and "Conectar con Meta" in r.json()["detail"]


def test_conectar_guarda_la_pagina_elegida_sin_mandar_tokens(monkeypatch):
    paginas = [{"id": "1", "nombre": "Ruben LIVE", "token": "T1", "ig_user_id": "", "instagram": ""},
               {"id": "2", "nombre": "Silver 3D Print", "token": "T2", "ig_user_id": "IG2", "instagram": "silverprints3d"}]
    monkeypatch.setattr(ms, "connect", lambda *a, **k: paginas)
    monkeypatch.setattr(ms.MetaClient, "check",
                        lambda self: {"pagina": "Silver 3D Print", "instagram": "silverprints3d", "ig_user_id": "IG2"})
    r = cliente.post("/api/redes/conectar", json={"app_id": "a", "app_secret": "b", "token": "c"})
    assert r.status_code == 200
    assert r.json()[0]["nombre"] == "Silver 3D Print" and "token" not in r.json()[0]
    e = cliente.post("/api/redes/conectar/guardar", json={"page_id": "2"}).json()
    assert e["conectado"] and e["instagram"] == "silverprints3d" and e["con_instagram"]
    config = ms.load_meta_config()
    assert (config.page_id, config.page_token, config.ig_user_id) == ("2", "T2", "IG2")
    assert cliente.post("/api/redes/conectar/guardar", json={"page_id": "2"}).status_code == 409
    assert cliente.delete("/api/redes/conexion").status_code == 204
    assert ms.load_meta_config() is None


def test_publicar_ahora_en_las_dos_redes(meta):
    r = cliente.post("/api/redes/publicaciones",
                     data={"redes": "facebook,instagram", "texto_facebook": "Un letrero con tu nombre ✨"},
                     files=[("archivos", ("a.png", _png(), "image/png")), ("archivos", ("b.png", _png(), "image/png"))])
    assert r.status_code == 201, r.text
    post = r.json()
    assert {red: i["estado"] for red, i in post["redes"].items()} == {"facebook": "publicada", "instagram": "publicada"}
    assert [c[0] for c in meta] == ["facebook", "instagram"] and meta[1][1] == "Un letrero con tu nombre ✨"
    assert cliente.get(f"/api/redes/publicaciones/{post['id']}/imagen/01.jpg").status_code == 200
    assert cliente.get(f"/api/redes/publicaciones/{post['id']}/imagen/..%2Fpublicaciones.json").status_code == 404
    assert cliente.get("/api/redes/publicaciones").json()[0]["id"] == post["id"]
    assert cliente.delete(f"/api/redes/publicaciones/{post['id']}").status_code == 204
    assert cliente.get("/api/redes/publicaciones").json() == []


def test_programar_facebook_en_meta_e_instagram_queda_pendiente(meta):
    when = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    r = cliente.post("/api/redes/publicaciones",
                     data={"texto_facebook": "FB", "texto_instagram": "IG #silver", "cuando": when},
                     files=[("archivos", ("a.png", _png(), "image/png"))])
    post = r.json()
    assert post["redes"]["facebook"]["estado"] == "programada" and meta[0][3] is not None
    assert post["redes"]["instagram"]["estado"] == "pendiente" and post["redes"]["instagram"]["texto"] == "IG #silver"
    assert cliente.delete(f"/api/redes/publicaciones/{post['id']}").status_code == 409
    post = cliente.post(f"/api/redes/publicaciones/{post['id']}/facebook/cancelar").json()
    assert post["redes"]["facebook"]["estado"] == "cancelada" and ("delete", "PAGE_1") in meta
    post = cliente.post(f"/api/redes/publicaciones/{post['id']}/instagram/cancelar").json()
    assert post["redes"]["instagram"]["estado"] == "cancelada"


def test_reglas_antes_de_mandar(meta):
    con_liga = cliente.post("/api/redes/publicaciones", data={"texto_facebook": "Visita silver3d.com"},
                            files=[("archivos", ("a.png", _png(), "image/png"))])
    assert con_liga.status_code == 422 and "ligas" in con_liga.json()["detail"]
    sin_foto = cliente.post("/api/redes/publicaciones", data={"redes": "instagram", "texto_facebook": "Hola"})
    assert sin_foto.status_code == 422 and "Instagram necesita" in sin_foto.json()["detail"]
    pronto = (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat()
    r = cliente.post("/api/redes/publicaciones", data={"redes": "facebook", "texto_facebook": "x", "cuando": pronto})
    assert r.status_code == 422 and "10 minutos" in r.json()["detail"]
    assert meta == []
    rev = cliente.post("/api/redes/revisar", json={"texto": "Ve a www.silver.mx ya", "redes": ["facebook"]}).json()
    assert rev["tiene_ligas"] and "silver.mx" not in rev["sin_ligas"]


def test_publicar_las_fotos_de_un_producto(meta):
    r = nueva_partida(cliente, data={"cliente": "Redes", "linea": "luna", "producto": "luna-100"})
    pid = r.json()["id"]
    assert cliente.post(f"/api/partidas/{pid}/generar").status_code == 200
    assert cliente.post(f"/api/partidas/{pid}/versiones").status_code == 201
    fotos = cliente.get(f"/api/redes/partidas/{pid}/fotos").json()
    nombres = [f["nombre"] for f in fotos]
    assert nombres[0] == "previa.png"
    assert cliente.get(f"/api/redes/partidas/{pid}/fotos/{nombres[0]}").status_code == 200
    assert cliente.get(f"/api/redes/partidas/{pid}/fotos/../../pedidos.db").status_code == 404
    post = cliente.post("/api/redes/publicaciones", data={
        "redes": "facebook", "texto_facebook": "Luna lista 🌙", "partida_id": str(pid),
        "fotos_partida": ",".join(nombres[:2])}).json()
    assert post["origen"]["partida_id"] == pid and post["origen"]["folio"].startswith("OV-")
    assert meta[0][2] == min(2, len(nombres))
    mala = cliente.post("/api/redes/publicaciones", data={
        "redes": "facebook", "texto_facebook": "x", "partida_id": str(pid), "fotos_partida": "../secreto.png"})
    assert mala.status_code == 422


def test_textos_sin_key_dan_el_pedido_para_claude(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = cliente.post("/api/redes/textos", data={"idea": "Lunas para regalar en Navidad", "linea": "luna"}).json()
    assert "Lunas para regalar en Navidad" in r["pedido"] and "Silver" in r["pedido"]
    assert "@silverprints3d" in r["pedido"]


def test_asistente_datos_y_pedido_con_precios(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert "Silver 3D Print" in cliente.get("/api/redes/asistente").json()["datos"]
    assert cliente.put("/api/redes/asistente", json={"datos": "  "}).status_code == 422
    assert cliente.put("/api/redes/asistente", json={"datos": "Entregas en Monterrey: $60"}).status_code == 200
    r = cliente.post("/api/redes/asistente/responder", data={"conversacion": "Cliente: ¿cuánto cuesta la luna?"})
    pedido = r.json()["pedido"]
    assert "Entregas en Monterrey: $60" in pedido and "¿cuánto cuesta la luna?" in pedido
    assert "$" in pedido.split("Productos y precios")[1]


class _Claude:
    """Cliente de Anthropic de mentiras: devuelve el JSON que se le da y guarda el pedido."""

    def __init__(self, texto, stop="end_turn"):
        self.pedidos = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.texto, self.stop = texto, stop

    def _create(self, **kw):
        self.pedidos.append(kw)
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.texto)])


def test_redactar_post_y_responder_con_claude():
    c = _Claude('{"facebook": " FB ", "instagram": "IG"}')
    assert ia.redactar_post("Letrero para tu negocio", "Letreros", fotos=[_png()], client=c) == {
        "facebook": "FB", "instagram": "IG"}
    pedido = c.pedidos[0]
    assert pedido["model"] == ia.modelo() and pedido["fallbacks"] == "default"
    assert pedido["messages"][0]["content"][0]["type"] == "image"
    c = _Claude('{"respuesta": "¡Hola!", "productos": ["Luna 10 cm"], "pasar_a_humano": false, "motivo": "", '
                '"nota": "pide precio"}')
    r = ia.responder("# Base", "Cliente: hola", client=c)
    assert r["respuesta"] == "¡Hola!" and r["pasar_a_humano"] is False
    assert c.pedidos[0]["system"][1]["cache_control"] == {"type": "ephemeral"}
    with pytest.raises(ia.IAError):
        ia.responder("# Base", "hola", client=_Claude("", stop="refusal"))
    with pytest.raises(ia.IAError):
        ia.redactar_post("", client=c)
