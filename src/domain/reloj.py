"""Reloj del bróker frente a UTC: el único módulo de conversión de V3. El desfase se detecta, nunca se fija.

`trade_outcomes` guarda la hora del bróker en bruto (convenio de legacy, decisión de Félix del 2026-12-24)."""
from typing import Optional

import pandas as pd

HORA_S = pd.Timedelta(hours=1).total_seconds()
DESFASE_MAX_H = int(pd.Timedelta(days=1) / pd.Timedelta(hours=1)) // 2   # ningún huso pasa de ±12 h


def desfase_horas(hora_broker_s: float, ahora_utc_s: float, tolerancia_min: float) -> Optional[int]:
    """Horas enteras que el reloj del bróker va por delante de UTC. None si lo que sobra de la hora entera pasa de
    `tolerancia_min` (la hora del bróker es vieja: no mide su reloj) o si el desfase no es creíble."""
    diferencia = hora_broker_s - ahora_utc_s
    horas = round(diferencia / HORA_S)
    sobra_s = diferencia - horas * HORA_S
    if abs(horas) > DESFASE_MAX_H or abs(sobra_s) > pd.Timedelta(minutes=tolerancia_min).total_seconds():
        return None
    return horas
