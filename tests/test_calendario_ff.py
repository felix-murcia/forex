import asyncio
import json

import httpx
import pytest

from src.application.puertos import CalendarioNoDisponible
from src.domain.noticias import Evento
from src.infrastructure.calendario_ff import CalendarioFF

URL = "https://calendario.test/semana.json"
PCE = {"title": "Core PCE Price Index m/m", "country": "USD", "date": "2026-12-23T08:30:00-05:00", "impact": "High",
       "forecast": "0.2%", "previous": "0.2%"}


def leer(respuesta):
    def manejar(peticion):
        assert str(peticion.url) == URL
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta
    return asyncio.run(CalendarioFF(URL, 5.0, httpx.MockTransport(manejar)).eventos())


def test_cada_evento_con_su_hora_en_utc():
    assert leer(httpx.Response(200, json=[PCE])) == [Evento(1_798_032_600.0, "USD", "High", "Core PCE Price Index m/m")]


@pytest.mark.parametrize("respuesta", [
    httpx.Response(503, text="caído"),
    httpx.Response(200, text="<html>no es json</html>"),
    httpx.Response(200, json={"no": "es una lista"}),
    httpx.Response(200, json=[{**PCE, "date": "2026-12-23T08:30:00"}]),       # sin zona: no se adivina
    httpx.Response(200, json=[{k: v for k, v in PCE.items() if k != "impact"}]),
    httpx.ConnectError("sin red"),
])
def test_un_calendario_ilegible_no_se_rellena(respuesta):
    with pytest.raises(CalendarioNoDisponible):
        leer(respuesta)
