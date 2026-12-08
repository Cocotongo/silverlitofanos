"""Migraciones contra PostgreSQL. Solo corren si SILVER_DB_PRUEBA apunta a una base de pruebas
(en GitHub Actions la pone pruebas.yml); la base se vacía en cada prueba."""
import os
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import text

URL = os.environ.get("SILVER_DB_PRUEBA")
pytestmark = pytest.mark.skipif(not URL, reason="sin SILVER_DB_PRUEBA (PostgreSQL de pruebas)")


@pytest.fixture
def pg(monkeypatch):
    from app.nucleo import migracion
    from app.nucleo.db import crear_engine

    # que iniciar() no copie (y renombre) la base SQLite que usan las demás pruebas de la sesión
    monkeypatch.setattr(migracion, "SQLITE", Path(tempfile.mkdtemp()) / "no-existe.db")

    e = crear_engine(URL)
    with e.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    yield e
    e.dispose()


def test_base_vacia_llega_a_la_ultima(pg, monkeypatch, tmp_path):
    from app.nucleo import migracion

    # sin esto copiaria (y renombraria) la base SQLite de las otras pruebas y las que siguen fallarian
    monkeypatch.setattr(migracion, "SQLITE", tmp_path / "no-existe.db")
    migracion.iniciar(pg)
    migracion.iniciar(pg)  # otra vez no hace nada
    with pg.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar()


def test_copia_la_base_sqlite_anterior(pg, monkeypatch):
    from app.nucleo import migracion
    from app.nucleo.db import crear_engine

    archivo = Path(tempfile.mkdtemp()) / "pedidos.db"
    sq = crear_engine(f"sqlite:///{archivo}")
    migracion.subir(sq, migracion.BASE)
    with sq.begin() as c:
        c.execute(text(
            "INSERT INTO pedido (id, linea, cliente, telefono, canal, producto, precio, anticipo, estado, notas, "
            "creado, carpeta, archivo, archivos, config, generado, resumen) VALUES (5, 'litofano', 'Ana', '81', "
            "'WhatsApp', 'panel-100', 399, 100, 'aprobado', 'n', '2026-11-01 10:00:00', 'abc', 'f.jpg', "
            "'[\"f.jpg\"]', '{\"forma\": \"panel\"}', 1, '{\"gramos\": 3}')"))
        c.execute(text("INSERT INTO perfil_led (id, nombre, proveedor) VALUES (3, 'Tira', 'x')"))
    sq.dispose()
    monkeypatch.setattr(migracion, "SQLITE", archivo)

    migracion.iniciar(pg)
    assert not archivo.exists() and archivo.with_name("pedidos.db.migrado-a-postgres").exists()
    assert list(archivo.parent.glob("pedidos.respaldo-*.db"))
    with pg.begin() as c:
        assert c.execute(text("SELECT nombre, pared FROM perfil_led")).one() == ("Tira", 9.2)
        nuevo = c.execute(text("INSERT INTO perfil_led (nombre, proveedor) VALUES ('b', '') RETURNING id")).scalar()
        assert nuevo == 4  # la secuencia sigue después de los ids copiados
        # 0002: el pedido quedó como orden 5 con su partida, su cliente y el anticipo como pago
        assert c.execute(text("SELECT orden_id, precio, estado FROM partida")).one() == (5, 399, "aprobado")
        assert c.execute(text("SELECT estado FROM orden WHERE id = 5")).scalar() == "aceptada"
        assert c.execute(text("SELECT monto FROM pago WHERE orden_id = 5")).scalar() == 100
        assert c.execute(text("SELECT nombre FROM cliente")).scalar() == "Ana"
        cli = c.execute(text("SELECT id FROM cliente")).scalar()
        otra = c.execute(text(f"INSERT INTO orden (cliente_id, estado, notas, creado) VALUES ({cli}, 'cotizacion', '', "
                              "now()) RETURNING id")).scalar()
        assert otra == 6
