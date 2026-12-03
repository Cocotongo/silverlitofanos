import os
import tempfile

os.environ["SILVER_DATOS"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.ventas import dominio  # noqa: E402
from app.ventas.modelos import EstadoOrden  # noqa: E402

cliente = TestClient(app)


def orden(**extra):
    r = cliente.post("/api/ordenes", json={"cliente": {"nombre": " Café Luna ", "telefono": "81 1111 2222"}, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def luna(orden_id, **data):
    r = cliente.post(f"/api/ordenes/{orden_id}/partidas", data={"linea": "luna", "producto": "luna-100", **data})
    assert r.status_code == 201, r.text
    return r.json()


def test_dominio():
    assert dominio.folio(12, EstadoOrden.cotizacion) == "COT-0012"
    assert dominio.folio(12, "aceptada") == "OV-0012"
    c = dominio.cuenta([500, 499], [499.5])
    assert c.total == 999 and c.saldo == 499.5 and c.anticipo_requerido == 499.5 and c.anticipo_cubierto
    assert not dominio.cuenta([1000], [499]).anticipo_cubierto
    assert "cotización" in dominio.motivo_no_producir(EstadoOrden.cotizacion, c)
    assert dominio.motivo_no_producir(EstadoOrden.aceptada, c) is None
    assert "Falta anticipo" in dominio.motivo_no_producir("aceptada", dominio.cuenta([1000], [0]))
    assert dominio.motivo_no_aceptar(EstadoOrden.cotizacion, 0)
    assert dominio.motivo_no_entregar(EstadoOrden.aceptada, c, ["listo"]).startswith("Falta cobrar")


def test_cotizacion_a_entrega():
    o = orden()
    assert o["folio"] == f"COT-{o['id']:04d}" and o["estado"] == "cotizacion" and o["cliente"]["nombre"] == "Café Luna"
    assert o["vigencia"] and o["total"] == 0
    assert cliente.post(f"/api/ordenes/{o['id']}/aceptar").status_code == 409  # sin productos

    p1 = luna(o["id"], cantidad="2")
    p2 = luna(o["id"], precio="350")
    assert p1["importe"] == 998 and p1["folio"] == o["folio"] and p1["cliente"] == "Café Luna"
    assert p1["bloqueo_produccion"] and "cotización" in p1["bloqueo_produccion"]
    # candado: cotizacion no entra a taller
    r = cliente.patch(f"/api/partidas/{p1['id']}", json={"estado": "imprimiendo"})
    assert r.status_code == 409 and "cotización" in r.json()["detail"]

    a = cliente.post(f"/api/ordenes/{o['id']}/aceptar").json()
    assert a["estado"] == "aceptada" and a["folio"] == f"OV-{o['id']:04d}" and a["total"] == 1348
    assert a["anticipo_requerido"] == 674 and not a["anticipo_cubierto"]
    r = cliente.patch(f"/api/partidas/{p1['id']}", json={"estado": "imprimiendo"})
    assert r.status_code == 409 and "Falta anticipo" in r.json()["detail"]

    # pagos: no mas que el saldo
    assert cliente.post(f"/api/ordenes/{o['id']}/pagos", json={"monto": 5000}).status_code == 409
    assert cliente.post(f"/api/ordenes/{o['id']}/pagos", json={"monto": 0}).status_code == 422
    b = cliente.post(f"/api/ordenes/{o['id']}/pagos", json={"monto": 674, "metodo": "Transferencia"}).json()
    assert b["pagado"] == 674 and b["saldo"] == 674 and b["anticipo_cubierto"] and b["bloqueo_produccion"] is None
    assert b["pagos"][0]["metodo"] == "Transferencia"

    assert cliente.patch(f"/api/partidas/{p1['id']}", json={"estado": "imprimiendo"}).json()["fase"] == "produccion"
    # no se entrega con productos pendientes ni con saldo
    r = cliente.post(f"/api/ordenes/{o['id']}/entregar")
    assert r.status_code == 409 and "listos" in r.json()["detail"]
    for p in (p1, p2):
        assert cliente.patch(f"/api/partidas/{p['id']}", json={"estado": "listo"}).status_code == 200
    r = cliente.post(f"/api/ordenes/{o['id']}/entregar")
    assert r.status_code == 409 and "Falta cobrar" in r.json()["detail"]
    cliente.post(f"/api/ordenes/{o['id']}/pagos", json={"monto": 674})
    e = cliente.post(f"/api/ordenes/{o['id']}/entregar").json()
    assert e["estado"] == "entregada" and e["saldo"] == 0 and {p["fase"] for p in e["partidas"]} == {"entregado"}
    # entregada: ya no se modifica
    assert cliente.post(f"/api/ordenes/{o['id']}/partidas", data={"linea": "luna", "producto": "luna-100"}).status_code == 409
    assert cliente.patch(f"/api/partidas/{p1['id']}", json={"precio": 1}).status_code == 409
    assert cliente.post(f"/api/ordenes/{o['id']}/cancelar").status_code == 409
    assert cliente.delete(f"/api/ordenes/{o['id']}").status_code == 409


def test_cancelar_y_borrar():
    o = orden()
    p = luna(o["id"])
    cliente.post(f"/api/ordenes/{o['id']}/aceptar")
    c = cliente.post(f"/api/ordenes/{o['id']}/cancelar").json()
    assert c["estado"] == "cancelada" and c["partidas"][0]["fase"] == "cancelado" and c["total"] == 0
    assert cliente.delete(f"/api/ordenes/{o['id']}").status_code == 204
    assert cliente.get(f"/api/partidas/{p['id']}").status_code == 404


def test_clientes_y_busqueda():
    o = orden()
    cid = o["cliente"]["id"]
    assert any(c["id"] == cid for c in cliente.get("/api/clientes", params={"q": "café"}).json())
    assert any(c["id"] == cid for c in cliente.get("/api/clientes", params={"q": "1111"}).json())
    otra = cliente.post("/api/ordenes", json={"cliente_id": cid}).json()
    assert otra["cliente"]["id"] == cid
    assert cliente.post("/api/ordenes", json={}).status_code == 422
    assert cliente.post("/api/ordenes", json={"cliente": {"nombre": "   "}}).status_code == 422
    assert cliente.post("/api/ordenes", json={"cliente_id": 99999}).status_code == 404
    cambio = cliente.patch(f"/api/clientes/{cid}", json={"negocio": "Cafetería"}).json()
    assert cambio["negocio"] == "Cafetería"
    folio = cliente.get("/api/ordenes", params={"q": f"COT-{otra['id']}"}).json()
    assert [x["id"] for x in folio] == [otra["id"]]
    assert all(x["cliente"]["id"] == cid for x in cliente.get("/api/ordenes", params={"cliente_id": cid}).json())
    assert all(x["estado"] == "cotizacion" for x in cliente.get("/api/ordenes", params={"estado": "cotizacion"}).json())
    f = cliente.patch(f"/api/ordenes/{otra['id']}", json={"fecha_compromiso": "2026-12-24", "notas": "Navidad"}).json()
    assert f["fecha_compromiso"] == "2026-12-24" and f["notas"] == "Navidad"
