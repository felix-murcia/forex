"""Filtros de apertura. Solo impiden abrir; cerrar siempre está permitido. La hora es la del bróker."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ParametrosFiltros:
    hora_desde: int
    hora_hasta: int  # excluida
    spread_max_pips: float
    rsi_min_compra: float
    rsi_max_compra: float
    rsi_min_venta: float
    rsi_max_venta: float
    agotamiento_max_atr: float
    adx_min: float   # ADX (0 a 1) de las velas de operar por debajo del cual no se abre


def _falta(valor: Optional[float]) -> bool:
    return valor is None or valor != valor


def extension_en_precio(extension_atr: float, direccion: int, ultimo_cierre: float, precio: float, atr: float) -> float:
    """Extensión (cierre − EMA) / ATR llevada al precio de entrada: solo crece si el precio avanza a favor."""
    avance = direccion * (precio - ultimo_cierre) / atr
    return extension_atr + direccion * max(avance, 0.0)


def motivos_bloqueo(
    direccion: int, hora_broker: int, spread_pips: Optional[float], extension_atr: Optional[float],
    rsi: Optional[float], rsi_previo: Optional[float], adx: Optional[float], lateral: Optional[bool],
    p: ParametrosFiltros,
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
    elif adx < p.adx_min:
        motivos.append(f"ADX {adx:.2f} por debajo del mínimo {p.adx_min}")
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
    elif _falta(rsi_previo):
        motivos.append("sin dato: rsi previo")
    else:
        minimo, maximo = (p.rsi_min_compra, p.rsi_max_compra) if direccion == 1 else (p.rsi_min_venta, p.rsi_max_venta)
        lado = "compra" if direccion == 1 else "venta"
        if rsi > maximo:
            motivos.append(f"RSI {rsi:.2f} por encima del rango {minimo}–{maximo} para {lado}")
        elif rsi < minimo:
            motivos.append(f"RSI {rsi:.2f} por debajo del rango {minimo}–{maximo} para {lado}")
        if direccion * (rsi - rsi_previo) <= 0:
            verbo = "sube" if direccion == 1 else "baja"
            motivos.append(f"RSI {rsi:.2f}: no {verbo} (anterior {rsi_previo:.2f})")
    return motivos
