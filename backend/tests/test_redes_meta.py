"""Publicar en Facebook e Instagram (portado de las pruebas de CutterIA, tests/test_meta_social.py)."""
import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from app.redes import cola as sq
from app.redes import meta as ms


class _Resp:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


class _Session:
    """Graph API de mentiras: responde según método y ruta, y guarda cada llamada."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def request(self, method, url, params=None, data=None, files=None, timeout=None, headers=None):
        path = url.split("/v24.0/", 1)[1]
        if "rupload" in url:
            path = "RUPLOAD/" + path
        self.calls.append((method, path, data or params, files))
        answer = self.routes.get((method, path))
        if callable(answer):
            answer = answer(data or params)
        if answer is None:
            raise AssertionError(f"llamada inesperada {method} {path}")
        return answer if isinstance(answer, _Resp) else _Resp(answer)

    def get(self, url, params=None, timeout=None):
        return self.request("GET", url, params=params)


CONFIG = ms.MetaConfig("PAGE", "TOKEN", "IG")


def _png(w=100, h=100, mode="RGBA"):
    out = io.BytesIO()
    Image.new(mode, (w, h), (255, 0, 0, 0) if mode == "RGBA" else (255, 0, 0)).save(out, "PNG")
    return out.getvalue()


def test_ligas_se_detectan_y_se_quitan_sin_tocar_correos():
    texto = ("Nuevos cortadores 🎄\n• Grinch — https://prettycutters.com.mx/products/grinch\n"
             "Pide el tuyo en prettycutters.com.mx\nEscríbenos a prettycutters19@gmail.com o www.facebook.com/x")
    links = ms.find_links(texto)
    assert "https://prettycutters.com.mx/products/grinch" in links
    assert "prettycutters.com.mx" in links and "www.facebook.com/x" in links
    assert not any("gmail" in link for link in links)
    limpio = ms.strip_links(texto)
    assert ms.find_links(limpio) == []
    assert "• Grinch" in limpio and "prettycutters19@gmail.com" in limpio
    assert "Pide el tuyo en" not in limpio


def test_texto_sin_ligas_no_tiene_problemas_y_instagram_cuenta_hashtags():
    assert ms.text_problems("Mándanos mensaje 💌 liga en la bio", "facebook") == []
    muchos = " ".join(f"#h{i}" for i in range(31))
    assert any("hashtags" in p for p in ms.text_problems(muchos, "instagram"))
    assert ms.text_problems(muchos, "facebook") == []


def test_prepare_image_jpeg_con_proporcion_de_instagram():
    alta = Image.open(io.BytesIO(ms.prepare_image(_png(100, 400))))
    assert alta.format == "JPEG" and alta.mode == "RGB"
    assert alta.size[0] / alta.size[1] == pytest.approx(0.8, abs=0.01)
    ancha = Image.open(io.BytesIO(ms.prepare_image(_png(4000, 1000, "RGB"))))
    assert max(ancha.size) == ms.IG_MAX_SIDE and ancha.size[0] / ancha.size[1] == pytest.approx(1.91, abs=0.01)
    assert Image.open(io.BytesIO(ms.prepare_image(_png(300, 300)))).getpixel((5, 5)) == (255, 255, 255)


def test_check_schedule():
    now = datetime(2026, 11, 13, 12, tzinfo=timezone.utc)
    assert ms.check_schedule(now + timedelta(minutes=5), now)
    assert ms.check_schedule(now + timedelta(days=40), now)
    assert ms.check_schedule(now + timedelta(hours=2), now) == ""


def test_facebook_una_foto_programada_va_a_photos():
    s = _Session({("POST", "PAGE/photos"): {"id": "PH", "post_id": "PAGE_1"}})
    when = datetime(2026, 11, 20, 16, tzinfo=timezone.utc)
    out = ms.MetaClient(CONFIG, s).publish_facebook("Hola", [b"jpg"], when)
    assert out == {"id": "PAGE_1", "url": "https://www.facebook.com/PAGE_1"}
    data = s.calls[0][2]
    assert data["published"] == "false" and data["scheduled_publish_time"] == str(int(when.timestamp()))
    assert data["caption"] == "Hola" and data["access_token"] == "TOKEN"


def test_facebook_varias_fotos_se_adjuntan_al_post():
    ids = iter(["A", "B"])
    s = _Session({("POST", "PAGE/photos"): lambda d: {"id": next(ids)}, ("POST", "PAGE/feed"): {"id": "PAGE_2"}})
    ms.MetaClient(CONFIG, s).publish_facebook("Hola", [b"1", b"2"])
    feed = s.calls[-1][2]
    assert json.loads(feed["attached_media[1]"]) == {"media_fbid": "B"}
    assert "scheduled_publish_time" not in feed
    assert all(c[2]["published"] == "false" for c in s.calls[:2])


def test_instagram_carrusel_espera_y_borra_las_fotos_de_apoyo():
    photos = iter(["P1", "P2"])
    children = iter(["C1", "C2", "CAR"])
    status = iter(["IN_PROGRESS", "FINISHED", "FINISHED", "FINISHED"])
    routes = {
        ("POST", "PAGE/photos"): lambda d: {"id": next(photos)},
        ("GET", "P1"): {"images": [{"width": 100, "source": "https://cdn/p1-small"},
                                   {"width": 1440, "source": "https://cdn/p1"}]},
        ("GET", "P2"): {"images": [{"width": 1440, "source": "https://cdn/p2"}]},
        ("POST", "IG/media"): lambda d: {"id": next(children)},
        ("GET", "C1"): lambda d: {"status_code": next(status)},
        ("GET", "C2"): lambda d: {"status_code": next(status)},
        ("GET", "CAR"): lambda d: {"status_code": next(status)},
        ("POST", "IG/media_publish"): {"id": "M1"},
        ("DELETE", "P1"): {"success": True},
        ("DELETE", "P2"): {"success": True},
        ("GET", "M1"): {"permalink": "https://www.instagram.com/p/xyz/"},
    }
    s = _Session(routes)
    out = ms.MetaClient(CONFIG, s, sleep=lambda _: None).publish_instagram("Post #galletas", [b"1", b"2"])
    assert out == {"id": "M1", "url": "https://www.instagram.com/p/xyz/"}
    media = [c[2] for c in s.calls if c[:2] == ("POST", "IG/media")]
    assert media[0]["image_url"] == "https://cdn/p1" and media[0]["is_carousel_item"] == "true"
    assert media[2]["media_type"] == "CAROUSEL" and media[2]["children"] == "C1,C2"
    assert media[2]["caption"] == "Post #galletas"
    assert {c[1] for c in s.calls if c[0] == "DELETE"} == {"P1", "P2"}


def test_token_caducado_se_explica():
    s = _Session({("GET", "PAGE"): _Resp({"error": {"code": 190, "message": "expired"}}, 400)})
    with pytest.raises(ms.MetaError, match="Conectar con Meta"):
        ms.MetaClient(CONFIG, s).check()


def test_connect_saca_token_de_pagina():
    s = _Session({
        ("GET", "oauth/access_token"): {"access_token": "LARGO"},
        ("GET", "me/accounts"): lambda p: {"data": [{"id": "PAGE", "name": "Pretty Cutters", "access_token": "PT",
                                                     "instagram_business_account": {"id": "IG",
                                                                                    "username": "prettycutters"}}]}
        if p["access_token"] == "LARGO" else None,
    })
    pages = ms.connect("app", "secret", "corto", session=s)
    assert pages == [{"id": "PAGE", "nombre": "Pretty Cutters", "token": "PT", "ig_user_id": "IG",
                      "instagram": "prettycutters"}]


# ------------------------------------------------------------------ cola


class _FakeClient:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def publish_facebook(self, text, images, when=None):
        self.calls.append(("facebook", text, len(images), when))
        if self.fail:
            raise ms.MetaError("falló")
        return {"id": "FB1", "url": "https://www.facebook.com/FB1"}

    def publish_instagram(self, text, images):
        self.calls.append(("instagram", text, len(images), None))
        return {"id": "IG1", "url": "https://www.instagram.com/p/1/"}

    def delete(self, object_id):
        self.calls.append(("delete", object_id, 0, None))


def test_programar_facebook_en_meta_e_instagram_en_cola(tmp_path):
    now = datetime(2026, 11, 13, 12, tzinfo=timezone.utc)
    when = now + timedelta(hours=3)
    post = sq.create_post(tmp_path, {"facebook": "FB", "instagram": "IG"}, [b"jpg"], when)
    client = _FakeClient()
    assert sq.send(tmp_path, post, "facebook", client, now)["estado"] == "programada"
    assert sq.send(tmp_path, post, "instagram", client, now)["estado"] == "pendiente"
    assert client.calls == [("facebook", "FB", 1, when)]

    assert sq.publish_due(tmp_path, client, now + timedelta(hours=1)) == 0
    assert sq.publish_due(tmp_path, client, when + timedelta(minutes=1)) == 1
    saved = sq.load_posts(tmp_path)[0]
    assert saved["redes"]["instagram"]["estado"] == "publicada"
    assert saved["redes"]["instagram"]["url"] == "https://www.instagram.com/p/1/"
    assert sq.effective_state(saved["redes"]["facebook"], saved, when + timedelta(minutes=1)) == "publicada"


def test_error_queda_guardado_y_cancelar_borra_en_meta(tmp_path):
    post = sq.create_post(tmp_path, {"facebook": "FB"}, [], None)
    assert sq.send(tmp_path, post, "facebook", _FakeClient(fail=True))["error"] == "falló"
    future = datetime.now(timezone.utc) + timedelta(days=1)
    post2 = sq.create_post(tmp_path, {"facebook": "FB"}, [b"x"], future)
    client = _FakeClient()
    sq.send(tmp_path, post2, "facebook", client)
    sq.cancel(tmp_path, post2["id"], "facebook", client)
    assert ("delete", "FB1", 0, None) in client.calls
    estados = [p["redes"]["facebook"]["estado"] for p in sq.load_posts(tmp_path)]
    assert estados == ["error", "cancelada"]
    sq.delete_post(tmp_path, post2["id"])
    assert len(sq.load_posts(tmp_path)) == 1
    assert not (tmp_path / sq.IMAGES_DIRNAME / post2["id"]).exists()


def test_connect_con_token_de_pagina_explica_que_falta_el_de_usuario():
    s = _Session({
        ("GET", "oauth/access_token"): {"access_token": "LARGO"},
        ("GET", "me/accounts"): _Resp({"error": {"code": 100, "message":
                                                 "(#100) Tried accessing nonexisting field (accounts)"}}, 400),
    })
    with pytest.raises(ms.MetaError, match="token de acceso de usuario"):
        ms.connect("app", "secret", "corto", session=s)


def test_formato_por_proporcion_y_historia_9_16():
    assert ms.image_format(_png(1080, 1080)) == "cuadrada"
    assert ms.image_format(_png(1080, 1350)) == "vertical"
    assert ms.image_format(_png(1080, 1920)) == "historia"
    hist = Image.open(io.BytesIO(ms.prepare_image(_png(1080, 1350), "story")))
    assert hist.size[0] / hist.size[1] == pytest.approx(9 / 16, abs=0.01) and hist.size[1] <= 1920
    assert Image.open(io.BytesIO(ms.prepare_image(_png(1080, 1920), "story"))).size == (1080, 1920)


def test_historias_de_instagram_y_facebook():
    routes = {
        ("POST", "PAGE/photos"): {"id": "P1"},
        ("GET", "P1"): {"images": [{"width": 1080, "source": "https://cdn/h"}]},
        ("POST", "IG/media"): {"id": "C1"},
        ("GET", "C1"): {"status_code": "FINISHED"},
        ("POST", "IG/media_publish"): {"id": "S1"},
        ("DELETE", "P1"): {"success": True},
        ("POST", "PAGE/photo_stories"): {"success": True, "post_id": "FS1"},
    }
    s = _Session(routes)
    client = ms.MetaClient(CONFIG, s, sleep=lambda _: None)
    assert client.publish_instagram_story(b"h")["id"] == "S1"
    media = next(c[2] for c in s.calls if c[:2] == ("POST", "IG/media"))
    assert media["media_type"] == "STORIES" and "caption" not in media
    assert client.publish_facebook_story(b"h")["id"] == "FS1"
    assert s.calls[-1][2]["photo_id"] == "P1"


class _StoryClient(_FakeClient):
    def publish_instagram_story(self, image):
        self.calls.append(("instagram_historia", image, 1, None))
        return {"id": "IS", "url": "u"}

    def publish_facebook_story(self, image):
        self.calls.append(("facebook_historia", image, 1, None))
        return {"id": "FS", "url": "u"}

    def publish_instagram(self, text, images):
        self.calls.append(("instagram", images[0], len(images), None))
        return {"id": "IG1", "url": "u"}


def test_una_imagen_por_formato_y_historias_en_cola(tmp_path):
    now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    when = now + timedelta(hours=2)
    post = sq.create_post(tmp_path, {"facebook": "T", "instagram": "T"}, [], when, {
        "facebook": [b"vertical"], "instagram": [b"cuadrada"],
        "instagram_historia": [b"historia"], "facebook_historia": [b"historia"]})
    client = _StoryClient()
    for red in ("facebook", "instagram", "instagram_historia", "facebook_historia"):
        sq.send(tmp_path, post, red, client, now)
    assert client.calls == [("facebook", "T", 1, when)]
    assert sq.images_of(tmp_path, post, "facebook") == [b"vertical"]
    assert sq.publish_due(tmp_path, client, when) == 3
    assert ("instagram", b"cuadrada", 1, None) in client.calls
    assert ("instagram_historia", b"historia", 1, None) in client.calls
    assert ("facebook_historia", b"historia", 1, None) in client.calls
    saved = sq.load_posts(tmp_path)[0]
    assert saved["redes"]["instagram_historia"]["texto"] == ""


def test_reels_y_video_historias():
    status = iter(["IN_PROGRESS", "FINISHED", "FINISHED"])
    routes = {
        ("POST", "IG/media"): lambda d: {"id": "C" + d["media_type"]},
        ("POST", "RUPLOAD/CREELS"): {"success": True},
        ("POST", "RUPLOAD/CSTORIES"): {"success": True},
        ("GET", "CREELS"): lambda d: {"status_code": next(status)},
        ("GET", "CSTORIES"): lambda d: {"status_code": next(status)},
        ("POST", "IG/media_publish"): lambda d: {"id": "M_" + d["creation_id"]},
        ("GET", "M_CREELS"): {"permalink": "https://www.instagram.com/reel/x/"},
        ("POST", "PAGE/video_reels"): lambda d: {"video_id": "V1"} if d["upload_phase"] == "start" else {"success": True},
        ("POST", "RUPLOAD/V1"): {"success": True},
        ("POST", "PAGE/video_stories"): lambda d: ({"video_id": "V2", "upload_url": "https://rupload.facebook.com/video-upload/v24.0/V2"}
                                                    if d["upload_phase"] == "start" else {"success": True, "post_id": "FS2"}),
        ("POST", "RUPLOAD/V2"): {"success": True},
    }
    s = _Session(routes)
    client = ms.MetaClient(CONFIG, s, sleep=lambda _: None)
    assert client.publish_instagram_reel("Hola", b"mp4")["url"] == "https://www.instagram.com/reel/x/"
    ig = next(c[2] for c in s.calls if c[:2] == ("POST", "IG/media"))
    assert ig["upload_type"] == "resumable" and ig["caption"] == "Hola"
    assert client.publish_instagram_video_story(b"mp4")["id"] == "M_CSTORIES"
    when = datetime(2026, 12, 5, 19, tzinfo=timezone.utc)
    assert client.publish_facebook_reel("Hola", b"mp4", when)["id"] == "V1"
    fin = [c[2] for c in s.calls if c[:2] == ("POST", "PAGE/video_reels")][-1]
    assert fin["video_state"] == "SCHEDULED" and fin["scheduled_publish_time"] == str(int(when.timestamp()))
    assert fin["description"] == "Hola"
    assert client.publish_facebook_video_story(b"mp4")["id"] == "FS2"
    assert ("POST", "RUPLOAD/V2") in [c[:2] for c in s.calls]


class _VideoClient(_StoryClient):
    def publish_facebook_reel(self, text, video, when=None):
        self.calls.append(("facebook_reel", video, 1, when))
        return {"id": "R", "url": "u"}

    def publish_instagram_reel(self, text, video):
        self.calls.append(("instagram_reel", video, 1, None))
        return {"id": "R", "url": "u"}

    def publish_facebook_video_story(self, video):
        self.calls.append(("facebook_video_story", video, 1, None))
        return {"id": "S", "url": "u"}

    def publish_instagram_video_story(self, video):
        self.calls.append(("instagram_video_story", video, 1, None))
        return {"id": "S", "url": "u"}


def test_video_en_publicacion_e_historia_se_guarda_una_vez(tmp_path):
    reel, hist = (b"reel", "mp4"), (b"hist", "mov")
    post = sq.create_post(tmp_path, {"facebook": "T", "instagram": "T"}, [], None, None, {
        "facebook": reel, "instagram": reel, "facebook_historia": hist, "instagram_historia": hist})
    assert sorted(p.name for p in (tmp_path / sq.IMAGES_DIRNAME / post["id"]).iterdir()) == ["video_1.mp4",
                                                                                          "video_2.mov"]
    client = _VideoClient()
    for red in ("facebook", "instagram", "facebook_historia", "instagram_historia"):
        assert sq.send(tmp_path, post, red, client)["estado"] == "publicada"
    assert [c[0] for c in client.calls] == ["facebook_reel", "instagram_reel", "facebook_video_story",
                                            "instagram_video_story"]
    assert client.calls[0][1] == b"reel" and client.calls[2][1] == b"hist"


def test_comment_va_a_comments_de_la_publicacion():
    session = _Session({("POST", "FB1/comments"): {"id": "C1"}})
    assert ms.MetaClient(CONFIG, session=session).comment("FB1", "liga") == "C1"
    assert session.calls[0][2]["message"] == "liga"


class _CommentClient(_FakeClient):
    def __init__(self, comment_fails=0):
        super().__init__()
        self.comment_fails = comment_fails

    def comment(self, object_id, text):
        self.calls.append(("comment", object_id, text, None))
        if self.comment_fails:
            self.comment_fails -= 1
            raise ms.MetaError("todavía no")
        return "C1"


def test_comentario_con_liga_al_publicar_y_al_salir_lo_programado(tmp_path):
    client = _CommentClient()
    post = sq.create_post(tmp_path, {"facebook": "FB", "instagram": "IG"}, [b"x"], None, comentario="liga ")
    assert "comentario" not in post["redes"]["instagram"]
    sq.send(tmp_path, post, "facebook", client)
    fb = sq.load_posts(tmp_path)[0]["redes"]["facebook"]
    assert (fb["comentario_estado"], fb["comentario_id"]) == ("puesto", "C1")
    assert ("comment", "FB1", "liga", None) in client.calls

    now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    when = now + timedelta(hours=2)
    post2 = sq.create_post(tmp_path, {"facebook": "FB"}, [b"x"], when, comentario="liga")
    client2 = _CommentClient(comment_fails=1)
    assert sq.send(tmp_path, post2, "facebook", client2, now)["estado"] == "programada"
    assert sq.comments_due(tmp_path, now) == []                      # todavía no sale
    due = sq.comments_due(tmp_path, when + timedelta(minutes=1))
    assert [p["id"] for p in due] == [post2["id"]]
    sq.comment(tmp_path, due[0], client2)                             # Meta aún no deja: se reintenta
    fb2 = sq.load_posts(tmp_path)[1]["redes"]["facebook"]
    assert (fb2["comentario_estado"], fb2["comentario_intentos"]) == ("pendiente", 1)
    sq.comment(tmp_path, sq.comments_due(tmp_path, when + timedelta(minutes=2))[0], client2)
    assert sq.load_posts(tmp_path)[1]["redes"]["facebook"]["comentario_estado"] == "puesto"
    assert sq.comments_due(tmp_path, when + timedelta(minutes=3)) == []


def test_comentario_sin_permiso_no_reintenta_y_dice_como_arreglarlo(tmp_path):
    class _SinPermiso(_CommentClient):
        def comment(self, object_id, text):
            raise ms.MetaError("(#200) The permission(s) pages_manage_engagement are not available")

    post = sq.create_post(tmp_path, {"facebook": "FB"}, [b"x"], None, comentario="liga")
    sq.send(tmp_path, post, "facebook", _SinPermiso())
    fb = sq.load_posts(tmp_path)[0]["redes"]["facebook"]
    assert fb["comentario_estado"] == "error"
    assert "pages_manage_engagement" in fb["comentario_error"]
    assert sq.comments_due(tmp_path) == []
    assert "pages_manage_engagement" in ms.PERMISOS


def test_texto_de_facebook_avisa_del_comentario_una_vez():
    assert ms.with_comment_hint("Hola  \n") == "Hola\n\n👇 Liga en el primer comentario"
    assert ms.with_comment_hint("") == ms.COMMENT_HINT
    ya = "Hola\n👇 liga en el Primer comentario"
    assert ms.with_comment_hint(ya) == ya
    assert ms.text_problems(ms.with_comment_hint("Hola"), "facebook") == []
