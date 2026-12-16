"""Usuarios y sesiones. La contraseña se guarda con scrypt; la sesión, solo como hash del token."""
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class Usuario(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    usuario: str = Field(max_length=40, unique=True, index=True)  # en minúsculas
    nombre: str = Field(default="", max_length=80)
    clave: str = Field(max_length=200)  # scrypt$n$r$p$sal$hash
    activo: bool = True
    creado: datetime = Field(default_factory=ahora)


class Sesion(SQLModel, table=True):
    """Un dispositivo con sesión abierta. El token viaja en una cookie HttpOnly; aquí solo su sha256."""
    id: Optional[int] = Field(default=None, primary_key=True)
    token_hash: str = Field(max_length=64, unique=True, index=True)
    usuario_id: int = Field(foreign_key="usuario.id", index=True)
    creado: datetime = Field(default_factory=ahora)
    expira: datetime
    dispositivo: str = Field(default="", max_length=200)  # user-agent, para reconocerla
