"""Puerta de noticias del ciclo: antes de cualquier estrategia, una noticia cercana de una divisa del par es HOLD.
Sin calendario se opera sin él (decisión de Félix, 2026-12-24: una API externa no para la operativa); se alerta."""
import asyncio
from dataclasses import dataclass
from typing import Callable, Optional

import pandas as pd

from src.application.alertas import Nivel
from src.application.puertos import Alertas, Calendario, CalendarioNoDisponible
from src.domain.noticias import Evento, cubre, divisas_par, noticia_cercana

@dataclass(frozen=True)
class ParametrosNoticias:
    impactos: tuple[str, ...]
    ventana_min: float         # antes y después de la noticia
    cache_min: float           # entre descargas buenas
    reintento_min: float       # tras una descarga fallida


class VigiaNoticias:
    def __init__(self, calendario: Calendario, alertas: Alertas, p: ParametrosNoticias,
                 reloj_utc: Callable[[], float]):
        self._calendario, self._alertas, self._p, self._reloj_utc = calendario, alertas, p, reloj_utc
        self._ventana_s = pd.Timedelta(minutes=p.ventana_min).total_seconds()
        self._cache_s = pd.Timedelta(minutes=p.cache_min).total_seconds()
        self._reintento_s = pd.Timedelta(minutes=p.reintento_min).total_seconds()
        self._eventos: Optional[list[Evento]] = None      # última descarga buena
        self._fresco = False                              # la última descarga funcionó
        self._intento_s: Optional[float] = None
        self._cerrojo = asyncio.Lock()                    # los pares llegan a la vez: una sola descarga

    async def __call__(self, simbolo: str) -> Optional[str]:
        """El motivo para no abrir, o None (también si no hay calendario)."""
        ahora = self._reloj_utc()
        eventos = await self._vigentes(ahora)
        e = None if eventos is None else noticia_cercana(eventos, divisas_par(simbolo), self._p.impactos, ahora, self._ventana_s)
        return None if e is None else f"noticia: {e.titulo}"

    async def _vigentes(self, ahora: float) -> Optional[list[Evento]]:
        """La descarga de ahora; si falló, la última buena mientras cubra este momento; si no, None (sin calendario)."""
        async with self._cerrojo:
            if self._toca_descargar(ahora):
                await self._descargar(ahora)
        if self._fresco or (self._eventos is not None and cubre(self._eventos, ahora)):
            return self._eventos
        return None

    def _toca_descargar(self, ahora: float) -> bool:
        espera = self._cache_s if self._fresco else self._reintento_s
        return self._intento_s is None or ahora - self._intento_s >= espera

    async def _descargar(self, ahora: float) -> None:
        self._intento_s = ahora
        try:
            self._eventos, self._fresco = await self._calendario.eventos(), True
        except CalendarioNoDisponible as fallo:
            self._fresco = False
            self._alertas.avisar(Nivel.ERROR, "noticias", f"no se pudo leer el calendario: {fallo}")
