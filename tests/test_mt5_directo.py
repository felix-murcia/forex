import asyncio
from types import SimpleNamespace

import numpy as np
import pytest

from src.application.puertos import Posicion
from src.infrastructure.mt5_directo import PuenteMt5Directo

TIPO_VELA = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"), ("tick_volume", "u8")]


class Mt5Falso:
    """Lo mínimo de la librería MetaTrader5 que usa el adaptador."""
    TIMEFRAME_H1, TIMEFRAME_H4 = 16385, 16388
    POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1

    def __init__(self, velas=None, cuenta=None, posiciones=()):
        self.velas_, self.cuenta_, self.posiciones_, self.llamadas = velas, cuenta, posiciones, []

    def copy_rates_from_pos(self, simbolo, timeframe, inicio, cantidad):
        self.llamadas.append((simbolo, timeframe, inicio, cantidad))
        return self.velas_

    def account_info(self):
        return self.cuenta_

    def positions_get(self):
        return self.posiciones_

    def last_error(self):
        return (-1, "fallo simulado")


def correr(corrutina):
    return asyncio.run(corrutina)


def velas(*filas):
    return np.array(list(filas), dtype=TIPO_VELA)


def posicion(**campos):
    base = dict(symbol="EURUSD", type=0, volume=0.1, price_open=1.1, sl=1.09)
    return SimpleNamespace(**{**base, **campos})


def test_las_velas_vienen_ordenadas_con_la_hora_del_broker_en_bruto():
    mt5 = Mt5Falso(velas=velas((1767578400, 1.1, 1.2, 1.0, 1.15, 5), (1767574800, 1.0, 1.1, 0.9, 1.05, 4)))
    df = correr(PuenteMt5Directo(mt5).velas("EURUSD", "H1", 2))
    assert list(df.columns) == ["high", "low", "close"] and df["close"].tolist() == [1.05, 1.15]
    assert df.index.is_monotonic_increasing and df.index.tz is None
    assert str(df.index[0]) == "2026-01-05 01:00:00"
    assert mt5.llamadas == [("EURUSD", Mt5Falso.TIMEFRAME_H1, 0, 2)]


def test_el_timeframe_h4_se_traduce():
    mt5 = Mt5Falso(velas=velas((1767574800, 1.0, 1.1, 0.9, 1.05, 4)))
    correr(PuenteMt5Directo(mt5).velas("EURUSD", "H4", 1))
    assert mt5.llamadas[0][1] == Mt5Falso.TIMEFRAME_H4


def test_un_timeframe_desconocido_falla_en_voz_alta():
    with pytest.raises(ValueError, match="timeframe"):
        correr(PuenteMt5Directo(Mt5Falso()).velas("EURUSD", "X9", 1))


def test_sin_velas_falla_con_el_error_de_mt5():
    with pytest.raises(RuntimeError, match="fallo simulado"):
        correr(PuenteMt5Directo(Mt5Falso(velas=None)).velas("EURUSD", "H1", 1))


def test_la_cuenta_devuelve_equity_y_balance():
    mt5 = Mt5Falso(cuenta=SimpleNamespace(equity=1010.5, balance=1000.0))
    assert correr(PuenteMt5Directo(mt5).cuenta()) == (1010.5, 1000.0)


def test_sin_cuenta_falla_con_el_error_de_mt5():
    with pytest.raises(RuntimeError, match="fallo simulado"):
        correr(PuenteMt5Directo(Mt5Falso(cuenta=None)).cuenta())


def test_las_posiciones_se_traducen_con_direccion_y_stop():
    mt5 = Mt5Falso(posiciones=(posicion(), posicion(symbol="USDJPY", type=1, volume=0.06, price_open=150.0, sl=0.0)))
    assert correr(PuenteMt5Directo(mt5).posiciones()) == [
        Posicion("EURUSD", 1, 0.1, 1.1, 1.09), Posicion("USDJPY", -1, 0.06, 150.0, 0.0)]


def test_sin_posiciones_devuelve_lista_vacia():
    assert correr(PuenteMt5Directo(Mt5Falso(posiciones=())).posiciones()) == []


def test_posiciones_none_falla_con_el_error_de_mt5():
    with pytest.raises(RuntimeError, match="fallo simulado"):
        correr(PuenteMt5Directo(Mt5Falso(posiciones=None)).posiciones())


def test_un_tipo_de_posicion_desconocido_falla_en_voz_alta():
    with pytest.raises(ValueError, match="tipo"):
        correr(PuenteMt5Directo(Mt5Falso(posiciones=(posicion(type=2),))).posiciones())
