"""Aseguramientos del EA expresados como (disparo_pips, asegura_pips) para el simulador.

Replica `LockReached` (bloqueo) y `ManageTrailingStop` (trailing al primer riesgo) del EA.
El trailing asegura el mayor de: `trail_frac` de 1R, `trail_min_pips`, `trail_atr_mult` x ATR(14) del gráfico del
EA (`iATR(PERIOD_CURRENT)`) y el bloqueo mínimo. El simulador usa el ATR del momento de decidir; el EA, el del
momento de mover el SL. No modela el swap.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ParametrosSalida:
    disparo_eur: float      # ganancia que dispara el bloqueo (si llega antes de 1R)
    temprano_frac: float    # fracción de 1R que dispara el bloqueo temprano
    temprano_eur: float     # euros que asegura el bloqueo temprano
    trail_frac: float       # fracción de 1R que el trailing deja a favor
    trail_min_pips: float   # distancia mínima del trailing
    trail_atr_mult: float   # el trailing asegura al menos este múltiplo del ATR del gráfico


def bloqueos_ea(p: ParametrosSalida, *, sl_pips: float, euros_por_pip: float, bloqueo_eur: float,
               atr_pips: float) -> list:
    """Lista [(disparo, asegura)] en pips. `euros_por_pip` = valor del pip por lote x lotes."""
    disparo, asegura_eur = sl_pips, bloqueo_eur
    if p.disparo_eur > bloqueo_eur:
        disparo = min(sl_pips, p.disparo_eur / euros_por_pip)
    temprano = p.temprano_frac * sl_pips
    if temprano < disparo and temprano > p.temprano_eur / euros_por_pip:
        disparo, asegura_eur = temprano, p.temprano_eur
    salidas = [(disparo, asegura_eur / euros_por_pip)]
    if sl_pips * euros_por_pip >= bloqueo_eur:
        salidas.append((sl_pips, max(p.trail_frac * sl_pips, p.trail_min_pips, p.trail_atr_mult * atr_pips,
                                         bloqueo_eur / euros_por_pip)))
    return salidas
