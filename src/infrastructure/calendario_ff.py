"""Adaptador del puerto `Calendario`: el calendario semanal de Forex Factory (espejo de faireconomy, como legacy).
Un calendario que no se puede leer entero no se usa a medias: `CalendarioNoDisponible`."""
from datetime import datetime
from typing import Optional

import httpx

from src.application.puertos import CalendarioNoDisponible
from src.domain.noticias import Evento


def _evento(e: dict) -> Evento:
    hora = datetime.fromisoformat(e["date"])
    if hora.tzinfo is None:
        raise ValueError(f"hora sin zona: {e['date']}")
    return Evento(hora.timestamp(), e["country"], e["impact"], e["title"])


class CalendarioFF:
    def __init__(self, url: str, timeout_s: float, transporte: Optional[httpx.AsyncBaseTransport] = None):
        self._url, self._timeout_s, self._transporte = url, timeout_s, transporte

    async def eventos(self) -> list[Evento]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s, transport=self._transporte) as cliente:
                r = await cliente.get(self._url)
                r.raise_for_status()
                datos = r.json()
            if not isinstance(datos, list):
                raise ValueError("el calendario no es una lista de eventos")
            return [_evento(e) for e in datos]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as fallo:
            raise CalendarioNoDisponible(repr(fallo)) from fallo
