"""Resumen de un día del bróker para el registro diario: equity, operaciones y PnL por par y estrategia, y la peor
caída a precio de mercado desde el máximo. Un dato que falta queda como None."""
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

SIN_ESTRATEGIA = "sin dato"         # cierres de legacy o sin la auditoría de su ciclo
DECIMALES = 2                       # céntimos de euro; centésimas de punto porcentual


@dataclass(frozen=True)
class CierreDia:
    simbolo: str
    pnl_eur: float
    estrategia: Optional[str]


@dataclass(frozen=True)
class ResumenEquity:
    final: float                    # última foto del día
    minima: float                   # peor foto del día
    maxima_hasta: float             # mejor foto hasta el final del día


def _por(cierres: Iterable[CierreDia], clave) -> dict:
    grupos: dict = {}
    for c in cierres:
        g = grupos.setdefault(clave(c), {"operaciones": 0, "pnl_eur": 0.0})
        g["operaciones"] += 1
        g["pnl_eur"] += c.pnl_eur
    return {k: {**g, "pnl_eur": round(g["pnl_eur"], DECIMALES)} for k, g in grupos.items()}


def _caida_pct(e: Optional[ResumenEquity]) -> Optional[float]:
    if e is None or e.maxima_hasta <= 0:
        return None
    return round((e.maxima_hasta - e.minima) / e.maxima_hasta * 100, DECIMALES)


def resumen_dia(dia: date, cierres: list[CierreDia], equity: Optional[ResumenEquity]) -> dict:
    return {
        "dia": dia.isoformat(),
        "equity_eur": None if equity is None else equity.final,
        "operaciones": len(cierres),
        "pnl_eur": round(sum(c.pnl_eur for c in cierres) + 0.0, DECIMALES),
        "ganadoras": sum(c.pnl_eur > 0 for c in cierres),
        "perdedoras": sum(c.pnl_eur < 0 for c in cierres),
        "por_par": _por(cierres, lambda c: c.simbolo),
        "por_estrategia": _por(cierres, lambda c: c.estrategia or SIN_ESTRATEGIA),
        "caida_desde_maximo_pct": _caida_pct(equity),
    }
