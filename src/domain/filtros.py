"""Filtros de apertura. Solo impiden abrir; cerrar siempre está permitido. La hora es la del bróker."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ParametrosFiltros:
    hora_desde: int
    hora_hasta: int  # excluida
    spread_max_pips: float
    rsi_max_compra: float   # no se compra con el RSI (0 a 1) por encima
    rsi_min_venta: float    # no se vende con el RSI (0 a 1) por debajo
    agotamiento_max_atr: float
    adx_min: float          # se abre solo si el ADX (0 a 1) de las velas de operar lo supera


def _falta(valor: Optional[float]) -> bool:
    return valor is None or valor != valor


def extension_en_precio(extension_atr: float, direccion: int, ultimo_cierre: float, precio: float, atr: float) -> float:
    """Extensión (cierre − EMA) / ATR llevada al precio de entrada: solo crece si el precio avanza a favor."""
    avance = direccion * (precio - ultimo_cierre) / atr
    return extension_atr + direccion * max(avance, 0.0)


def motivos_bloqueo(
    direccion: int, hora_broker: int, spread_pips: Optional[float], extension_atr: Optional[float],
    rsi: Optional[float], adx: Optional[float], lateral: Optional[bool], p: ParametrosFiltros,
) -> list[str]:
    """Todos los motivos para no abrir en `direccion` (1 compra, -1 venta), de más a menos restrictivo.

    Un dato que falta bloquea y se nombra: nunca se rellena."""
    motivos = []
    if lateral is None:
        motivos.append("sin dato: lateral")
    elif lateral:
        motivos.append("mercado lateral")
    if _falta(adx):
        motivos.append("sin dato: adx")
    elif adx <= p.adx_min:
        motivos.append(f"ADX {adx:.2f} no supera el mínimo {p.adx_min}")
    if not p.hora_desde <= hora_broker < p.hora_hasta:
        motivos.append(f"fuera de horario: {hora_broker}h del bróker (se abre de {p.hora_desde} a {p.hora_hasta})")
    if _falta(spread_pips):
        motivos.append("sin dato: spread")
    elif spread_pips > p.spread_max_pips:
        motivos.append(f"spread {spread_pips:.1f} pips > {p.spread_max_pips}")
    if _falta(extension_atr):
        motivos.append("sin dato: extension")
    elif extension_atr * direccion > p.agotamiento_max_atr:
        motivos.append(f"agotamiento: {abs(extension_atr):.1f} ATR de la EMA (máx. {p.agotamiento_max_atr})")
    if _falta(rsi):
        motivos.append("sin dato: rsi")
    elif direccion == 1 and rsi > p.rsi_max_compra:
        motivos.append(f"RSI {rsi:.2f} por encima del máximo {p.rsi_max_compra} para compra")
    elif direccion == -1 and rsi < p.rsi_min_venta:
        motivos.append(f"RSI {rsi:.2f} por debajo del mínimo {p.rsi_min_venta} para venta")
    return motivos
