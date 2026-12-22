import asyncio

import httpx
import pytest

from src.application.puertos import Posicion
from src.infrastructure.mt5_http import PuenteMt5Http


def puente(respuestas: dict, visto: list | None = None):
    def manejar(peticion: httpx.Request) -> httpx.Response:
        if visto is not None:
            visto.append((peticion.url.path, dict(peticion.url.params)))
        cuerpo = respuestas[peticion.url.path]
        return httpx.Response(cuerpo, json=[]) if isinstance(cuerpo, int) else httpx.Response(200, json=cuerpo)
    return PuenteMt5Http("http://mt5", 5.0, httpx.MockTransport(manejar))


def correr(corrutina):
    return asyncio.run(corrutina)


VELAS = [{"time": 1767578400, "open": 1.1, "high": 1.2, "low": 1.0, "close": 1.15, "tick_volume": 5},
         {"time": 1767574800, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.05, "tick_volume": 4}]


def test_las_velas_vienen_ordenadas_con_la_hora_del_broker_en_bruto():
    visto = []
    df = correr(puente({"/api/v1/market/candles/latest": VELAS}, visto).velas("EURUSD", "H1", 2))
    assert list(df.columns) == ["high", "low", "close"] and df["close"].tolist() == [1.05, 1.15]
    assert df.index.is_monotonic_increasing and df.index.tz is None
    assert str(df.index[0]) == "2026-01-05 01:00:00"
    assert visto == [("/api/v1/market/candles/latest", {"symbol_name": "EURUSD", "timeframe": "H1", "count": "2"})]


def test_las_velas_aceptan_la_lista_dentro_de_candles_y_sellos_iso():
    iso = [{**v, "time": t} for v, t in zip(VELAS, ["2026-01-05T02:00:00Z", "2026-01-05T01:00:00Z"])]
    df = correr(puente({"/api/v1/market/candles/latest": {"candles": iso}}).velas("EURUSD", "H1", 2))
    assert [str(i) for i in df.index] == ["2026-01-05 01:00:00", "2026-01-05 02:00:00"]


def test_la_cuenta_devuelve_equity_y_balance():
    assert correr(puente({"/api/v1/account/info": {"equity": 1010.5, "balance": 1000.0}}).cuenta()) == (1010.5, 1000.0)


def test_una_cuenta_sin_equity_falla_en_voz_alta():
    with pytest.raises(KeyError):
        correr(puente({"/api/v1/account/info": {"balance": 1000.0}}).cuenta())


def test_las_posiciones_se_traducen_a_direccion_y_precio():
    crudas = [{"id": 1, "symbol": "EURUSD", "type": "BUY", "volume": 0.2, "open": 1.1, "stop_loss": 1.09},
              {"id": 2, "symbol": "USDJPY", "type": "sell", "volume": 0.1, "price_open": 150.0, "sl": 0}]
    assert correr(puente({"/api/v1/positions": crudas}).posiciones()) == [
        Posicion("EURUSD", 1, 0.2, 1.1, 1.09), Posicion("USDJPY", -1, 0.1, 150.0, 0.0)]


def test_un_tipo_de_posicion_desconocido_no_se_adivina():
    crudas = [{"id": 1, "symbol": "EURUSD", "type": "BUY_LIMIT", "volume": 0.2, "open": 1.1, "sl": 1.0}]
    with pytest.raises(ValueError):
        correr(puente({"/api/v1/positions": crudas}).posiciones())


def test_un_error_http_se_propaga():
    with pytest.raises(httpx.HTTPStatusError):
        correr(puente({"/api/v1/account/info": 500}).cuenta())
