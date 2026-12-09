import os
import tempfile

os.environ.setdefault("SILVER_DATOS", tempfile.mkdtemp())

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, delete  # noqa: E402

from app.acceso import servicio  # noqa: E402
from app.acceso.__main__ import main as cli  # noqa: E402
from app.acceso.modelos import Sesion, Usuario  # noqa: E402
from app.main import app  # noqa: E402
from app.nucleo.db import engine  # noqa: E402


@pytest.fixture
def cuenta():
    """Crea «ruben» y al final borra cuentas y sesiones: las demás pruebas corren sin login."""
    servicio.freno._fallas.clear()
    with Session(engine) as s:
        s.add(Usuario(usuario="ruben", nombre="Rubén", clave=servicio.cifrar("clave-segura")))
        s.commit()
    yield
    with Session(engine) as s:
        s.exec(delete(Sesion))
        s.exec(delete(Usuario))
        s.commit()
    servicio.freno._fallas.clear()


def test_sin_cuentas_sigue_abierto():
    c = TestClient(app)
    assert c.get("/api/auth/sesion").json() == {"requiere": False, "usuario": None}
    assert c.get("/api/ordenes").status_code == 200


def test_cifrado():
    h = servicio.cifrar("hola mundo")
    assert h.startswith("scrypt$") and "hola" not in h
    assert servicio.verificar("hola mundo", h) and not servicio.verificar("hola mundo!", h)
    assert not servicio.verificar("x", "basura")


def test_login_candado_y_salida(cuenta):
    c = TestClient(app)
    assert c.get("/api/auth/sesion").json() == {"requiere": True, "usuario": None}
    r = c.get("/api/ordenes")
    assert r.status_code == 401 and "sesión" in r.json()["detail"]
    # libres: liga pública, versión, entrada
    assert c.get("/api/version").status_code == 200
    assert c.get("/api/publico/diseno/no-existe").status_code == 404

    assert c.post("/api/auth/entrar", json={"usuario": "ruben", "clave": "otra"}).status_code == 401
    assert c.post("/api/auth/entrar", json={"usuario": "nadie", "clave": "x"}).status_code == 401
    r = c.post("/api/auth/entrar", json={"usuario": " Ruben ", "clave": "clave-segura"})
    assert r.status_code == 200 and r.json() == {"usuario": "ruben", "nombre": "Rubén"}
    galleta = r.headers["set-cookie"].lower()
    assert "httponly" in galleta and "samesite=lax" in galleta and "max-age=2592000" in galleta
    assert c.get("/api/ordenes").status_code == 200
    assert c.get("/api/auth/sesion").json()["usuario"]["nombre"] == "Rubén"

    otra = TestClient(app)  # otro dispositivo no hereda la sesión
    assert otra.get("/api/ordenes").status_code == 401

    assert c.post("/api/auth/salir").status_code == 204
    c.cookies.clear()
    assert c.get("/api/ordenes").status_code == 401


def test_sesion_vencida_y_renovacion(cuenta):
    from datetime import timedelta

    from sqlmodel import select

    c = TestClient(app)
    c.post("/api/auth/entrar", json={"usuario": "ruben", "clave": "clave-segura"})
    with Session(engine) as s:
        ses = s.exec(select(Sesion)).one()
        ses.expira = servicio.ahora() + timedelta(days=3)  # le queda poco: al usarla se alarga
        s.add(ses)
        s.commit()
    assert c.get("/api/ordenes").status_code == 200
    with Session(engine) as s:
        assert servicio._utc(s.exec(select(Sesion)).one().expira) > servicio.ahora() + timedelta(days=29)
        ses = s.exec(select(Sesion)).one()
        ses.expira = servicio.ahora() - timedelta(minutes=1)
        s.add(ses)
        s.commit()
    assert c.get("/api/ordenes").status_code == 401


def test_frena_intentos(cuenta):
    c = TestClient(app)
    for _ in range(servicio.INTENTOS_MAX):
        assert c.post("/api/auth/entrar", json={"usuario": "ruben", "clave": "mal"}).status_code == 401
    r = c.post("/api/auth/entrar", json={"usuario": "ruben", "clave": "clave-segura"})
    assert r.status_code == 429


def test_comando(cuenta, monkeypatch, capsys):
    claves = iter(["corta", "otra-clave-1", "otra-clave-1"])
    monkeypatch.setattr("getpass.getpass", lambda _: next(claves))
    cli(["crear", "Esposa", "--nombre", "Ana"])
    assert "puede entrar" in capsys.readouterr().out
    c = TestClient(app)
    assert c.post("/api/auth/entrar", json={"usuario": "esposa", "clave": "otra-clave-1"}).status_code == 200
    cli(["quitar", "esposa"])
    assert c.get("/api/ordenes").status_code == 401  # su sesión se cerró
    cli(["lista"])
    assert "quitada" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli(["clave", "nadie"])
