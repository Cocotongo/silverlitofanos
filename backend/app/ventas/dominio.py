"""Reglas de venta, sin base de datos ni HTTP: folios, saldos y candados entre venta y taller.

Cada funcion motivo_* devuelve None si la accion se puede hacer, o el texto que se le muestra
a la persona explicando por que no.
"""
import os
from dataclasses import dataclass
from typing import Iterable, Optional

from ..nucleo.modelos import FASES_TALLER, Fase
from .modelos import EstadoOrden

# parte del total que debe estar pagada para que una partida entre a produccion (0.5 = 50 %)
ANTICIPO_MINIMO = float(os.environ.get("SILVER_ANTICIPO_MINIMO", "0.5"))
CENTAVO = 0.005


def folio(orden_id: int, estado: EstadoOrden) -> str:
    """COT-0012 mientras es cotizacion; OV-0012 (mismo numero) desde que el cliente la acepta."""
    estado = EstadoOrden(estado)
    return f"{'COT' if estado == EstadoOrden.cotizacion else 'OV'}-{orden_id:04d}"


@dataclass(frozen=True)
class Cuenta:
    total: float
    pagado: float
    anticipo_minimo: float = ANTICIPO_MINIMO

    @property
    def saldo(self) -> float:
        return round(self.total - self.pagado, 2)

    @property
    def anticipo_requerido(self) -> float:
        return round(self.total * self.anticipo_minimo, 2)

    @property
    def anticipo_cubierto(self) -> bool:
        return self.pagado + CENTAVO >= self.anticipo_requerido

    @property
    def liquidada(self) -> bool:
        return self.saldo <= CENTAVO


def cuenta(importes: Iterable[float], pagos: Iterable[float]) -> Cuenta:
    return Cuenta(total=round(sum(importes), 2), pagado=round(sum(pagos), 2))


def motivo_no_producir(estado: EstadoOrden, c: Cuenta) -> Optional[str]:
    """Candado de taller: orden aceptada y anticipo minimo pagado."""
    estado = EstadoOrden(estado)
    if estado == EstadoOrden.cotizacion:
        return "La orden sigue como cotización: acéptala antes de mandarla a producción."
    if estado == EstadoOrden.cancelada:
        return "La orden está cancelada."
    if not c.anticipo_cubierto:
        return (f"Falta anticipo: se requiere el {c.anticipo_minimo:.0%} (${c.anticipo_requerido:,.2f}) "
                f"y van ${c.pagado:,.2f} pagados.")
    return None


def motivo_no_cambiar_paso(estado: EstadoOrden, c: Cuenta, fase_actual: Fase, fase_nueva: Fase) -> Optional[str]:
    estado = EstadoOrden(estado)
    if estado in (EstadoOrden.entregada, EstadoOrden.cancelada) and fase_nueva != fase_actual:
        return f"La orden ya está {estado.value}."
    if fase_nueva in FASES_TALLER and fase_actual not in FASES_TALLER:
        return motivo_no_producir(estado, c)
    return None


def motivo_no_aceptar(estado: EstadoOrden, partidas_activas: int) -> Optional[str]:
    estado = EstadoOrden(estado)
    if estado != EstadoOrden.cotizacion:
        return "Solo se puede aceptar una cotización."
    if partidas_activas == 0:
        return "Agrega al menos un producto antes de aceptar la cotización."
    return None


def motivo_no_entregar(estado: EstadoOrden, c: Cuenta, fases: Iterable[Fase]) -> Optional[str]:
    estado = EstadoOrden(estado)
    if estado != EstadoOrden.aceptada:
        return "Solo se entrega una orden aceptada."
    pendientes = [f for f in fases if f not in (Fase.listo, Fase.entregado, Fase.cancelado)]
    if pendientes:
        return f"Hay {len(pendientes)} producto(s) que aún no están listos."
    if not c.liquidada:
        return f"Falta cobrar ${c.saldo:,.2f} antes de entregar."
    return None


def motivo_no_cancelar(estado: EstadoOrden) -> Optional[str]:
    estado = EstadoOrden(estado)
    if estado == EstadoOrden.entregada:
        return "La orden ya se entregó."
    if estado == EstadoOrden.cancelada:
        return "La orden ya está cancelada."
    return None


def motivo_no_editar(estado: EstadoOrden) -> Optional[str]:
    """Agregar, quitar o cambiar productos y precios."""
    estado = EstadoOrden(estado)
    if estado in (EstadoOrden.entregada, EstadoOrden.cancelada):
        return f"La orden ya está {estado.value}; no se puede modificar."
    return None
