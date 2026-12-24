"""Límites de cuenta: cada uno que se incumple da un motivo; sin motivos, se puede abrir."""
from dataclasses import dataclass
from typing import Optional

from src.domain.riesgo import Par, valor_pip_eur


@dataclass(frozen=True)
class ParametrosCuenta:
    perdida_diaria_max_frac: float
    caida_max_frac: float
    max_posiciones_par: int
    max_posiciones_total: int
    max_misma_direccion: int
    riesgo_total_max_frac: float


@dataclass(frozen=True)
class EstadoCuenta:
    equity: float
    equity_inicio_dia: float
    equity_maxima: float
    abiertas_par: int
    abiertas_total: int
    abiertas_misma_direccion: int
    riesgo_abierto_eur: float


def motivos_cuenta(e: EstadoCuenta, p: ParametrosCuenta) -> list[str]:
    if min(e.equity, e.equity_inicio_dia, e.equity_maxima) <= 0:
        return ["sin equity válido: no se puede medir el riesgo de la cuenta"]
    motivos = []
    perdida = (e.equity_inicio_dia - e.equity) / e.equity_inicio_dia
    if perdida >= p.perdida_diaria_max_frac:
        motivos.append(f"pérdida diaria {perdida:.1%} >= {p.perdida_diaria_max_frac:.1%}")
    caida = (e.equity_maxima - e.equity) / e.equity_maxima
    if caida >= p.caida_max_frac:
        motivos.append(f"caída máxima {caida:.1%} >= {p.caida_max_frac:.1%}")
    if e.abiertas_par >= p.max_posiciones_par:
        motivos.append(f"cupo por par {p.max_posiciones_par} completo")
    if e.abiertas_total >= p.max_posiciones_total:
        motivos.append(f"cupo total {p.max_posiciones_total} completo")
    if e.abiertas_misma_direccion >= p.max_misma_direccion:
        motivos.append(f"cupo de misma dirección {p.max_misma_direccion} completo")
    presupuesto = e.equity * p.riesgo_total_max_frac
    if e.riesgo_abierto_eur >= presupuesto:
        motivos.append(f"riesgo agregado {e.riesgo_abierto_eur:.2f} >= {presupuesto:.2f} EUR")
    return motivos


def pnl_inverosimil(pnl_eur: float, equity_eur: float, max_frac_equity: float) -> bool:
    """Un cierre que mueve más de `max_frac_equity` del equity es un dato corrupto, no una operación."""
    return abs(pnl_eur) > max_frac_equity * equity_eur


@dataclass(frozen=True)
class Posicion:
    simbolo: str
    direccion: int             # 1 compra, -1 venta
    volumen: float
    precio: float
    sl: float                  # 0 = sin stop


def riesgo_posicion_eur(p: Posicion, par: Optional[Par], cambio: Optional[float], respaldo_eur: float) -> float:
    """Pérdida en euros si salta su stop. Sin stop, sin par configurado o sin cambio: `respaldo_eur` (el máximo que
    arriesga una operación)."""
    if par is None or cambio is None or p.sl <= 0:
        return respaldo_eur
    return p.volumen * abs(p.precio - p.sl) / par.pip_size * valor_pip_eur(par, cambio)
