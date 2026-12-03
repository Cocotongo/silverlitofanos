"""Atajos para las pruebas: crear una orden con una partida en un solo paso."""


def nueva_partida(cliente, data, files=None, aceptar_y_pagar=True):
    """Crea cliente + orden y le agrega la partida. Devuelve la respuesta del POST de la partida.

    Con aceptar_y_pagar (por defecto) la orden queda aceptada y pagada, para que la partida pueda
    avanzar a produccion sin toparse con el candado de anticipo.
    """
    data = dict(data)
    datos_cliente = {"nombre": data.pop("cliente", "Cliente"), "telefono": data.pop("telefono", ""),
                     "canal": data.pop("canal", "WhatsApp")}
    for k in ("anticipo", "fecha_entrega"):
        data.pop(k, None)
    o = cliente.post("/api/ordenes", json={"cliente": datos_cliente})
    assert o.status_code == 201, o.text
    orden_id = o.json()["id"]
    r = cliente.post(f"/api/ordenes/{orden_id}/partidas", data=data, files=files)
    if r.status_code == 201 and aceptar_y_pagar:
        assert cliente.post(f"/api/ordenes/{orden_id}/aceptar").status_code == 200
        if r.json()["importe"] > 0:
            assert cliente.post(f"/api/ordenes/{orden_id}/pagos", json={"monto": r.json()["importe"]}).status_code == 201
    return r


def aprobar_diseno(cliente, partida_id):
    """Manda la version actual al cliente y la aprueba en el taller (genera antes si hace falta)."""
    if not cliente.get(f"/api/partidas/{partida_id}").json()["generado"]:
        assert cliente.post(f"/api/partidas/{partida_id}/generar").status_code == 200
    v = cliente.post(f"/api/partidas/{partida_id}/versiones")
    assert v.status_code == 201, v.text
    r = cliente.post(f"/api/partidas/{partida_id}/versiones/{v.json()['numero']}/aprobar")
    assert r.status_code == 200, r.text
    return r.json()
