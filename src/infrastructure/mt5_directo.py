"""Adaptador de la librería MetaTrader5 (solo Windows, en el mismo equipo que el terminal). Misma interfaz que PuenteMt5Http.
Recibe el módulo ya importado e iniciado: aquí no se importa, para que el resto del código funcione sin MT5.
Las horas de las velas son las del bróker, en bruto."""
from typing import Any

import pandas as pd

from src.application.puertos import Posicion


class PuenteMt5Directo:
    def __init__(self, mt5: Any):
        self._mt5 = mt5

    def _error(self, que: str) -> RuntimeError:
        return RuntimeError(f"MT5 no devolvió {que}: {self._mt5.last_error()}")

    async def velas(self, simbolo: str, timeframe: str, cantidad: int) -> pd.DataFrame:
        marco = getattr(self._mt5, f"TIMEFRAME_{timeframe}", None)
        if marco is None:
            raise ValueError(f"timeframe desconocido: {timeframe}")
        crudas = self._mt5.copy_rates_from_pos(simbolo, marco, 0, cantidad)
        if crudas is None or len(crudas) == 0:
            raise self._error(f"velas de {simbolo} {timeframe}")
        df = pd.DataFrame(crudas)
        df.index = pd.to_datetime(df["time"], unit="s")
        return df[["high", "low", "close"]].astype(float).sort_index()

    async def cuenta(self) -> tuple[float, float]:
        info = self._mt5.account_info()
        if info is None:
            raise self._error("la cuenta")
        return float(info.equity), float(info.balance)

    async def posiciones(self) -> list[Posicion]:
        abiertas = self._mt5.positions_get()
        if abiertas is None:
            raise self._error("las posiciones")
        return [self._posicion(p) for p in abiertas]

    def _posicion(self, p: Any) -> Posicion:
        direcciones = {self._mt5.POSITION_TYPE_BUY: 1, self._mt5.POSITION_TYPE_SELL: -1}
        if p.type not in direcciones:
            raise ValueError(f"tipo de posición desconocido: {p.type}")
        return Posicion(p.symbol, direcciones[p.type], float(p.volume), float(p.price_open), float(p.sl))
