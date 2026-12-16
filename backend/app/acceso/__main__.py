"""Cuentas desde la terminal del servidor (no hay pantalla de alta):

    docker compose exec backend python -m app.acceso crear ruben --nombre "Rubén"
    docker compose exec backend python -m app.acceso clave ruben      # cambiar contraseña
    docker compose exec backend python -m app.acceso lista
    docker compose exec backend python -m app.acceso quitar ruben     # desactiva y cierra sus sesiones
    docker compose exec backend python -m app.acceso cerrar ruben     # cierra sus sesiones (p. ej. tablet perdida)
"""
import argparse
import getpass
import sys

from sqlmodel import Session, select

from ..nucleo.db import engine
from ..nucleo.migracion import iniciar
from . import servicio
from .modelos import Usuario

MINIMO = 8


def _pedir_clave() -> str:
    while True:
        c1 = getpass.getpass("Contraseña nueva: ")
        if len(c1) < MINIMO:
            print(f"Usa al menos {MINIMO} caracteres.")
            continue
        if c1 != getpass.getpass("Repítela: "):
            print("No coinciden, otra vez.")
            continue
        return c1


def _buscar(s: Session, usuario: str) -> Usuario:
    u = s.exec(select(Usuario).where(Usuario.usuario == usuario.lower())).first()
    if not u:
        sys.exit(f"No existe el usuario «{usuario}».")
    return u


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.acceso", description="Cuentas de SilVer")
    sub = p.add_subparsers(dest="accion", required=True)
    c = sub.add_parser("crear", help="crea una cuenta (o reactiva una quitada)")
    c.add_argument("usuario")
    c.add_argument("--nombre", default="")
    for nombre, ayuda in (("clave", "cambia la contraseña"), ("quitar", "desactiva la cuenta"),
                          ("cerrar", "cierra todas sus sesiones")):
        sub.add_parser(nombre, help=ayuda).add_argument("usuario")
    sub.add_parser("lista", help="muestra las cuentas")
    a = p.parse_args(argv)

    iniciar(engine)
    with Session(engine) as s:
        if a.accion == "lista":
            for u in s.exec(select(Usuario).order_by(Usuario.usuario)):
                print(f"{u.usuario:20} {u.nombre:25} {'activa' if u.activo else 'quitada'}")
            return
        if a.accion == "crear":
            usuario = a.usuario.strip().lower()
            if not usuario.replace(".", "").replace("_", "").replace("-", "").isalnum():
                sys.exit("El usuario solo lleva letras, números, punto, guion o guion bajo.")
            u = s.exec(select(Usuario).where(Usuario.usuario == usuario)).first()
            if u and u.activo:
                sys.exit(f"«{usuario}» ya existe. Para cambiar su contraseña: python -m app.acceso clave {usuario}")
            clave = _pedir_clave()
            if u:
                u.activo, u.clave, u.nombre = True, servicio.cifrar(clave), a.nombre or u.nombre
            else:
                u = Usuario(usuario=usuario, nombre=a.nombre, clave=servicio.cifrar(clave))
            s.add(u)
            s.commit()
            print(f"Listo: «{usuario}» puede entrar a SilVer.")
            return
        u = _buscar(s, a.usuario)
        if a.accion == "clave":
            u.clave = servicio.cifrar(_pedir_clave())
            s.add(u)
            s.commit()
            n = servicio.cerrar_todas(s, u.id)
            print(f"Contraseña cambiada; se cerraron {n} sesiones abiertas.")
        elif a.accion == "quitar":
            u.activo = False
            s.add(u)
            s.commit()
            servicio.cerrar_todas(s, u.id)
            print(f"«{u.usuario}» ya no puede entrar.")
        elif a.accion == "cerrar":
            print(f"Se cerraron {servicio.cerrar_todas(s, u.id)} sesiones de «{u.usuario}».")


if __name__ == "__main__":
    main()
