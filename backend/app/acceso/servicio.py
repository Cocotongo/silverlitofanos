"""Reglas de acceso: contraseñas, sesiones de 30 días que se renuevan con el uso y freno a intentos."""
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, func, select

from .modelos import Sesion, Usuario, ahora

COOKIE = "silver_sesion"
DIAS_SESION = int(os.environ.get("SILVER_DIAS_SESION", "30"))
# A partir de cuántos intentos fallidos por IP en la ventana se frena el login.
INTENTOS_MAX = 5
VENTANA_S = 300

_N, _R, _P = 2**14, 8, 1


def cifrar(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${h.hex()}"


def verificar(clave: str, guardada: str) -> bool:
    try:
        _, n, r, p, sal, h = guardada.split("$")
        calc = hashlib.scrypt(clave.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p),
                              dklen=len(bytes.fromhex(h)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc.hex(), h)


# Hash de relleno para que un usuario inexistente tarde lo mismo que una contraseña equivocada.
_RELLENO = cifrar(secrets.token_urlsafe(16))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # SQLite regresa fechas sin zona


def hay_usuarios(s: Session) -> bool:
    return bool(s.exec(select(func.count()).select_from(Usuario).where(Usuario.activo)).one())


def autenticar(s: Session, usuario: str, clave: str) -> Optional[Usuario]:
    u = s.exec(select(Usuario).where(Usuario.usuario == usuario.strip().lower())).first()
    ok = verificar(clave, u.clave if u else _RELLENO)
    return u if ok and u and u.activo else None


def abrir_sesion(s: Session, u: Usuario, dispositivo: str = "") -> str:
    token = secrets.token_urlsafe(32)
    s.add(Sesion(token_hash=_hash_token(token), usuario_id=u.id, dispositivo=dispositivo[:200],
                 expira=ahora() + timedelta(days=DIAS_SESION)))
    s.commit()
    return token


def usuario_de(s: Session, token: Optional[str]) -> Optional[Usuario]:
    """Usuario de una cookie válida. Si a la sesión le queda menos de la mitad, la alarga (la tablet
    del taller que se usa a diario no vuelve a pedir contraseña)."""
    if not token:
        return None
    ses = s.exec(select(Sesion).where(Sesion.token_hash == _hash_token(token))).first()
    if not ses:
        return None
    t = ahora()
    if _utc(ses.expira) <= t:
        s.delete(ses)
        s.commit()
        return None
    u = s.get(Usuario, ses.usuario_id)
    if not u or not u.activo:
        return None
    if _utc(ses.expira) - t < timedelta(days=DIAS_SESION / 2):
        ses.expira = t + timedelta(days=DIAS_SESION)
        s.add(ses)
        s.commit()
    return u


def cerrar_sesion(s: Session, token: Optional[str]) -> None:
    if token:
        ses = s.exec(select(Sesion).where(Sesion.token_hash == _hash_token(token))).first()
        if ses:
            s.delete(ses)
            s.commit()


def cerrar_todas(s: Session, usuario_id: int) -> int:
    sesiones = s.exec(select(Sesion).where(Sesion.usuario_id == usuario_id)).all()
    for x in sesiones:
        s.delete(x)
    s.commit()
    return len(sesiones)


class Freno:
    """Cuenta intentos fallidos por IP (en memoria: basta para un solo proceso del backend)."""

    def __init__(self, maximo: int = INTENTOS_MAX, ventana: float = VENTANA_S):
        self.maximo, self.ventana = maximo, ventana
        self._fallas: dict[str, deque] = defaultdict(deque)

    def _limpiar(self, ip: str) -> deque:
        q = self._fallas[ip]
        limite = time.monotonic() - self.ventana
        while q and q[0] < limite:
            q.popleft()
        return q

    def bloqueado(self, ip: str) -> bool:
        return len(self._limpiar(ip)) >= self.maximo

    def fallo(self, ip: str) -> None:
        self._limpiar(ip).append(time.monotonic())

    def exito(self, ip: str) -> None:
        self._fallas.pop(ip, None)


freno = Freno()
