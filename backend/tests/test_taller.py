import os
import tempfile

os.environ["SILVER_DATOS"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from ayuda import nueva_partida  # noqa: E402

cliente = TestClient(app)


def luna(nombre="Taller", **data):
    r = nueva_partida(cliente, data={"cliente": nombre, "linea": "luna", "producto": "luna-100", **data})
    assert r.status_code == 201, r.text
    return r.json()


def tarjeta(pid):
    return next(t for t in cliente.get("/api/taller/tablero").json()["tarjetas"] if t["partida_id"] == pid)


def test_impresoras_iniciales():
    imps = cliente.get("/api/impresoras").json()
    assert [i["nombre"] for i in imps][:2] == ["Ender-3 V3 KE", "Bambu Lab P2S Combo"]
    assert imps[1]["multicolor"] and not imps[0]["multicolor"]
    assert cliente.patch(f"/api/impresoras/{imps[0]['id']}", json={"gramos_hora": 0}).status_code == 422
    assert cliente.patch(f"/api/impresoras/{imps[0]['id']}", json={"gramos_hora": 15}).json()["gramos_hora"] == 15
    assert cliente.post("/api/impresoras", json={"nombre": "Prueba", "activa": False}).status_code == 201


def test_ruta_completa_de_una_luna():
    p = luna()
    pid = p["id"]
    cliente.post(f"/api/partidas/{pid}/generar")
    t = tarjeta(pid)
    assert t["columna"] == "por_iniciar" and t["bloqueo"] is None and t["tarea"] is None

    t = cliente.post(f"/api/partidas/{pid}/producir").json()
    assert [r["estacion"] for r in t["ruta"]] == ["impresion", "electrico", "calidad", "empaque"]
    assert t["columna"] == "impresion" and t["tarea"]["impresora"] and t["tarea"]["minutos_estimados"] > 0
    assert cliente.post(f"/api/partidas/{pid}/producir").status_code == 409
    assert cliente.get(f"/api/partidas/{pid}").json()["estado"] == "imprimiendo"

    imp = t["tarea"]
    # no se salta estaciones
    assert cliente.post(f"/api/tareas/{t['ruta'][1]['id']}/iniciar").status_code == 409
    a = cliente.post(f"/api/tareas/{imp['id']}/iniciar").json()
    assert a["tarea"]["estado"] == "en_curso" and a["tarea"]["inicio"]
    # no se cambia de impresora a media impresion
    otra = next(i for i in cliente.get("/api/impresoras").json() if i["id"] != imp["impresora_id"] and i["activa"])
    assert cliente.patch(f"/api/tareas/{imp['id']}", json={"impresora_id": otra["id"]}).status_code == 409

    f = cliente.post(f"/api/tareas/{imp['id']}/fallo", json={"motivo": "Se despegó"}).json()
    assert f["tarea"]["estado"] == "pendiente" and f["tarea"]["intentos"] == 2 and f["tarea"]["problema"] == "Se despegó"
    c = cliente.patch(f"/api/tareas/{imp['id']}", json={"impresora_id": otra["id"]}).json()
    assert c["tarea"]["impresora_id"] == otra["id"]
    cola = cliente.get("/api/taller/cola").json()
    assert any(x["partida_id"] == pid for g in cola if g["impresora"] and g["impresora"]["id"] == otra["id"]
               for x in g["tareas"])

    cliente.post(f"/api/tareas/{imp['id']}/iniciar")
    b = cliente.post(f"/api/tareas/{imp['id']}/terminar", json={"gramos": 61.5}).json()
    assert b["columna"] == "electrico" and b["ruta"][0]["gramos_reales"] == 61.5
    for r in b["ruta"][1:]:
        cliente.post(f"/api/tareas/{r['id']}/iniciar")
        cliente.post(f"/api/tareas/{r['id']}/pausar", json={"motivo": "Falta cable"})
        x = cliente.post(f"/api/tareas/{r['id']}/terminar").json()
    assert x["tarea"] is None
    assert cliente.get(f"/api/partidas/{pid}").json()["estado"] == "listo"
    assert not any(t["partida_id"] == pid for t in cliente.get("/api/taller/tablero").json()["tarjetas"])


def test_candados_y_una_impresion_por_maquina():
    # sin anticipo no entra
    r = nueva_partida(cliente, data={"cliente": "Sin pago", "linea": "luna", "producto": "luna-100"},
                      aceptar_y_pagar=False)
    pid = r.json()["id"]
    orden = r.json()["orden_id"]
    cliente.post(f"/api/ordenes/{orden}/aceptar")
    assert "anticipo" in tarjeta(pid)["bloqueo"]
    assert cliente.post(f"/api/partidas/{pid}/producir").status_code == 409

    # una maquina no imprime dos cosas a la vez
    imps = [i for i in cliente.get("/api/impresoras").json() if i["activa"]]
    a, b = luna("A"), luna("B")
    ta = cliente.post(f"/api/partidas/{a['id']}/producir").json()["tarea"]
    tb = cliente.post(f"/api/partidas/{b['id']}/producir").json()["tarea"]
    cliente.patch(f"/api/tareas/{ta['id']}", json={"impresora_id": imps[0]["id"]})
    cliente.patch(f"/api/tareas/{tb['id']}", json={"impresora_id": imps[0]["id"]})
    assert cliente.post(f"/api/tareas/{ta['id']}/iniciar").status_code == 200
    r = cliente.post(f"/api/tareas/{tb['id']}/iniciar")
    assert r.status_code == 409 and "ya está imprimiendo" in r.json()["detail"]

    # al cancelar la orden sale del taller
    assert cliente.post(f"/api/ordenes/{a['orden_id']}/cancelar").status_code == 200
    assert not any(t["partida_id"] == a["id"] for t in cliente.get("/api/taller/tablero").json()["tarjetas"])
    assert cliente.post(f"/api/tareas/{tb['id']}/iniciar").status_code == 200


def test_reparte_entre_impresoras_por_carga():
    def carga():
        return {g["impresora"]["id"]: g["minutos"] for g in cliente.get("/api/taller/cola").json() if g["impresora"]}

    luna("C1"), luna("C2")
    for nombre in ("R1", "R2"):
        p = luna(nombre)
        cliente.post(f"/api/partidas/{p['id']}/generar")
        antes = carga()
        imp = cliente.post(f"/api/partidas/{p['id']}/producir").json()["tarea"]["impresora_id"]
        assert antes[imp] == min(antes.values())  # va a la que tiene menos horas en cola


def test_pasar_a_produccion_desde_el_estado_crea_la_ruta():
    p = luna("Manual")
    t = cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "imprimiendo"}).json()
    assert t["fase"] == "produccion"
    assert tarjeta(p["id"])["columna"] == "impresion"
    cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "nuevo"})
    assert tarjeta(p["id"])["columna"] == "por_iniciar"
