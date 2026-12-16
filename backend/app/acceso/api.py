"""Rutas de acceso y el candado de la API.

Mientras no exista ningún usuario, SilVer sigue abierto (así un despliegue no los deja fuera);
en cuanto se crea el primero con `python -m app.acceso crear`, toda la API pide sesión salvo
la liga pública de aprobación, la versión y estas rutas de entrada.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlmodel import Session

from ..nucleo.db import engine, sesion
from . import servicio
from .servicio import COOKIE, freno

router = APIRouter(prefix="/api/auth", tags=["acceso"])

LIBRES = ("/api/auth/", "/api/publico/", "/api/version")


class Credenciales(BaseModel):
    usuario: str
    clave: str


class Quien(BaseModel):
    usuario: str
    nombre: str


class EstadoSesion(BaseModel):
    requiere: bool  # ya hay cuentas: hace falta entrar
    usuario: Optional[Quien] = None


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


@router.get("/sesion", response_model=EstadoSesion)
def ver_sesion(request: Request, s: Session = Depends(sesion)):
    u = servicio.usuario_de(s, request.cookies.get(COOKIE))
    return EstadoSesion(requiere=servicio.hay_usuarios(s),
                        usuario=Quien(usuario=u.usuario, nombre=u.nombre or u.usuario) if u else None)


@router.post("/entrar", response_model=Quien)
def entrar(datos: Credenciales, request: Request, response: Response, s: Session = Depends(sesion)):
    ip = _ip(request)
    if freno.bloqueado(ip):
        raise HTTPException(429, "Demasiados intentos. Espera unos minutos y vuelve a intentar.")
    u = servicio.autenticar(s, datos.usuario, datos.clave)
    if not u:
        freno.fallo(ip)
        raise HTTPException(401, "Usuario o contraseña incorrectos.")
    freno.exito(ip)
    token = servicio.abrir_sesion(s, u, request.headers.get("user-agent", ""))
    response.set_cookie(COOKIE, token, max_age=servicio.DIAS_SESION * 86400, httponly=True, samesite="lax",
                        secure=_https(request), path="/")
    return Quien(usuario=u.usuario, nombre=u.nombre or u.usuario)


@router.post("/salir", status_code=204)
def salir(request: Request, response: Response, s: Session = Depends(sesion)):
    servicio.cerrar_sesion(s, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")


async def candado(request: Request, call_next):
    """Middleware: la API (salvo LIBRES) responde 401 sin sesión válida, si ya hay cuentas."""
    ruta = request.url.path
    if request.method == "OPTIONS" or not ruta.startswith("/api/") or ruta.startswith(LIBRES):
        return await call_next(request)
    with Session(engine) as s:
        if servicio.hay_usuarios(s) and not servicio.usuario_de(s, request.cookies.get(COOKIE)):
            return JSONResponse({"detail": "Inicia sesión para continuar."}, status_code=401)
    return await call_next(request)
