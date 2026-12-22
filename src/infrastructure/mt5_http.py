"""Adaptador del puente HTTP de MT5 (el mismo que usa legacy). Las horas de las velas son las del bróker, en bruto."""
from typing import Any, Optional

import httpx
import pandas as pd

from src.application.puertos import Posicion

DIRECCIONES = {"BUY": 1, "SELL": -1}


def _primero(datos: dict, *claves: str) -> Any:
    for clave in claves:
        if clave in datos:
            return datos[clave]
    raise KeyError(f"falta {' / '.join(claves)} en {sorted(datos)}")


def _posicion(p: dict) -> Posicion:
    tipo = str(p["type"]).upper()
    if tipo not in DIRECCIONES:
        raise ValueError(f"tipo de posición desconocido: {p['type']}")
    return Posicion(p["symbol"], DIRECCIONES[tipo], float(p["volume"]),
                    float(_primero(p, "open", "price_open", "price")), float(_primero(p, "stop_loss", "sl")))


class PuenteMt5Http:
    def __init__(self, url: str, timeout_s: float, transporte: Optional[httpx.AsyncBaseTransport] = None):
        self._url, self._timeout, self._transporte = url, timeout_s, transporte

    async def _get(self, ruta: str, params: Optional[dict] = None) -> Any:
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transporte) as c:
            r = await c.get(self._url + ruta, params=params)
            r.raise_for_status()
            return r.json()

    async def velas(self, simbolo: str, timeframe: str, cantidad: int) -> pd.DataFrame:
        datos = await self._get("/api/v1/market/candles/latest",
                                {"symbol_name": simbolo, "timeframe": timeframe, "count": cantidad})
        crudas = datos if isinstance(datos, list) else datos["candles"]
        df = pd.DataFrame(crudas)
        df.index = pd.to_datetime(df["time"], utc=True, unit="s" if pd.api.types.is_numeric_dtype(df["time"]) else None
                                  ).dt.tz_localize(None)
        return df[["high", "low", "close"]].astype(float).sort_index()

    async def cuenta(self) -> tuple[float, float]:
        d = await self._get("/api/v1/account/info")
        return float(d["equity"]), float(d["balance"])

    async def posiciones(self) -> list[Posicion]:
        return [_posicion(p) for p in await self._get("/api/v1/positions")]
