"""Curva de equity y registro diario: una foto de la cuenta en cada vuelta y, al cambiar el día del bróker, la línea
del día anterior (los días de mercado cerrado no tienen línea)."""
from datetime import date, timedelta
from typing import Callable, Optional, Protocol

import pandas as pd

from src.application.alertas import Nivel
from src.application.puertos import Alertas, PuenteMercado, Repositorio
from src.domain.registro_diario import resumen_dia
from src.domain.reloj import HORAS_DIA, hora_broker, mercado_cerrado, utc_de_broker


async def foto_equity(puente: PuenteMercado, repo: Repositorio) -> None:
    equity, balance = await puente.cuenta()
    await repo.foto_equity(equity, balance, equity - balance)


class DestinoRegistro(Protocol):
    def ultimo_dia(self) -> Optional[date]: ...
    def anadir(self, linea: dict) -> None: ...


class RegistroDiario:
    def __init__(self, repo: Repositorio, destino: DestinoRegistro, alertas: Alertas,
                 mercado: tuple[tuple[int, int], tuple[int, int]], reloj_utc: Callable[[], float]):
        self._repo, self._destino, self._alertas, self._reloj_utc = repo, destino, alertas, reloj_utc
        self._cierre, self._apertura = mercado          # (día, hora) del bróker

    async def __call__(self) -> None:
        desfase = await self._repo.leer_offset_reloj()
        if desfase is None:
            self._alertas.avisar(Nivel.ERROR, "registro", "sin desfase del reloj no se sabe qué día es en el bróker")
            return
        ayer = hora_broker(self._reloj_utc(), desfase).date() - timedelta(days=1)
        if self._hecho_o_cerrado(ayer):
            return
        desde = utc_de_broker(pd.Timestamp(ayer), desfase)
        hasta = desde + pd.Timedelta(days=1).total_seconds()
        cierres, equity = await self._repo.cierres_dia(ayer), await self._repo.equity_dia(desde, hasta)
        self._destino.anadir(resumen_dia(ayer, cierres, equity))

    def _hecho_o_cerrado(self, dia: date) -> bool:
        ultimo = self._destino.ultimo_dia()
        mediodia = pd.Timestamp(dia) + pd.Timedelta(hours=HORAS_DIA // 2)
        return (ultimo is not None and ultimo >= dia) or mercado_cerrado(mediodia, self._cierre, self._apertura)
