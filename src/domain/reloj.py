"""Reloj del bróker frente a UTC: el único módulo de conversión de V3. El desfase se detecta, nunca se fija.

`trade_outcomes` guarda la hora del bróker en bruto (convenio de legacy, decisión de Félix del 2026-12-24)."""
from typing import Optional

import pandas as pd

HORA_S = pd.Timedelta(hours=1).total_seconds()
HORAS_DIA = int(pd.Timedelta(days=1) / pd.Timedelta(hours=1))
MINUTOS_HORA = pd.Timedelta(hours=1) / pd.Timedelta(minutes=1)
DESFASE_MAX_H = HORAS_DIA // 2                                    # ningún huso pasa de ±12 h


def desfase_horas(hora_broker_s: float, ahora_utc_s: float, tolerancia_min: float) -> Optional[int]:
    """Horas enteras que el reloj del bróker va por delante de UTC. None si lo que sobra de la hora entera pasa de
    `tolerancia_min` (la hora del bróker es vieja: no mide su reloj) o si el desfase no es creíble."""
    diferencia = hora_broker_s - ahora_utc_s
    horas = round(diferencia / HORA_S)
    sobra_s = diferencia - horas * HORA_S
    if abs(horas) > DESFASE_MAX_H or abs(sobra_s) > pd.Timedelta(minutes=tolerancia_min).total_seconds():
        return None
    return horas


def hora_broker(ahora_utc_s: float, desfase_h: int) -> pd.Timestamp:
    """La hora del bróker (sin zona) a partir de UTC y del desfase detectado."""
    return pd.Timestamp(ahora_utc_s + desfase_h * HORA_S, unit="s")


def utc_de_broker(hora_broker_ts: pd.Timestamp, desfase_h: int) -> float:
    """Los segundos UTC de una hora del bróker (sin zona): lo inverso de `hora_broker`."""
    return hora_broker_ts.tz_localize("UTC").timestamp() - desfase_h * HORA_S


def _hora_semana(dia: int, hora: float) -> float:
    return dia * HORAS_DIA + hora


def mercado_cerrado(hora_broker_ts: pd.Timestamp, cierre: tuple[int, int], apertura: tuple[int, int]) -> bool:
    """Si la hora del bróker cae entre el cierre y la apertura, dados como (día 0 = lunes, hora) del bróker."""
    h = _hora_semana(hora_broker_ts.day_of_week, hora_broker_ts.hour + hora_broker_ts.minute / MINUTOS_HORA)
    desde, hasta = _hora_semana(*cierre), _hora_semana(*apertura)
    if desde <= hasta:
        return desde <= h < hasta
    return h >= desde or h < hasta
