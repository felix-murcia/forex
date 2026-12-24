"""Filtros de apertura. Solo impiden abrir; cerrar siempre está permitido. La hora es la del bróker."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ParametrosFiltros:
    hora_desde: int
    hora_hasta: int  # excluida
    spread_max_pips: float
    agotamiento_max_atr: float
    di_separacion_min: float   # el DI del sentido debe superar al contrario en más de esto (0 a 1)


def _falta(valor: Optional[float]) -> bool:
    return valor is None or valor != valor


def extension_en_precio(extension_atr: float, direccion: int, ultimo_cierre: float, precio: float, atr: float) -> float:
    """Extensión (cierre − EMA) / ATR llevada al precio de entrada: solo crece si el precio avanza a favor."""
    avance = direccion * (precio - ultimo_cierre) / atr
    return extension_atr + direccion * max(avance, 0.0)


def motivos_bloqueo(
    direccion: int, hora_broker: int, spread_pips: Optional[float], extension_atr: Optional[float],
    separacion_di: Optional[float], lateral: Optional[bool], p: ParametrosFiltros,
) -> list[str]:
    """Todos los motivos para no abrir en `direccion` (1 compra, -1 venta), de más a menos restrictivo.
    `separacion_di`: DI del sentido menos el contrario (+DI − −DI en compra, −DI − +DI en venta).

    Un dato que falta bloquea y se nombra: nunca se rellena."""
    motivos = []
    if lateral is None:
        motivos.append("sin dato: lateral")
    elif lateral:
        motivos.append("mercado lateral")
    if _falta(separacion_di):
        motivos.append("sin dato: separación DI")
    elif separacion_di <= p.di_separacion_min:
        motivos.append(f"separación DI {separacion_di:.2f} <= {p.di_separacion_min}")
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
    return motivos
