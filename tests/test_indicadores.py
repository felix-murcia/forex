import numpy as np
import pandas as pd
import pytest

from src.domain.indicadores import adx, atr, direccion_di, ema, rsi, wilder


def serie(valores):
    return pd.Series(valores, dtype=float)


def test_wilder_siembra_con_la_media_y_luego_suaviza():
    salida = wilder(np.array([2.0, 4.0, 6.0, 12.0]), 3)
    assert np.isnan(salida[:2]).all()
    assert salida[2] == 4.0
    assert salida[3] == pytest.approx(4.0 + (12.0 - 4.0) / 3)


def test_wilder_ignora_el_primer_hueco():
    salida = wilder(np.array([np.nan, 2.0, 4.0, 6.0]), 3)
    assert salida[3] == 4.0


def test_atr_de_un_rango_constante_es_ese_rango():
    c = serie([10.0] * 30)
    assert atr(c + 1, c - 1, c, 14)[-1] == pytest.approx(2.0)


def test_atr_no_tiene_valor_durante_el_calentamiento():
    c = serie([10.0] * 30)
    assert np.isnan(atr(c + 1, c - 1, c, 14)[:14]).all()


def test_direccion_di_sigue_la_tendencia():
    sube = serie(np.arange(40, dtype=float))
    assert direccion_di(sube + 0.5, sube - 0.5, sube, 14)[-1] == 1
    assert direccion_di(-sube + 0.5, -sube - 0.5, -sube, 14)[-1] == -1


def test_direccion_di_es_cero_sin_calentamiento_o_en_empate():
    plano = serie([5.0] * 40)
    assert direccion_di(plano, plano, plano, 14)[-1] == 0
    assert direccion_di(plano[:5], plano[:5], plano[:5], 14)[-1] == 0


def test_rsi_en_los_extremos_y_en_equilibrio():
    assert rsi(serie(np.arange(40, dtype=float)), 14)[-1] == 1.0
    assert rsi(serie(-np.arange(40, dtype=float)), 14)[-1] == 0.0
    assert rsi(serie([1.0, 2.0] * 20), 14)[-1] == pytest.approx(0.5, abs=0.05)


def test_rsi_sin_movimiento_es_nan():
    assert np.isnan(rsi(serie([1.1] * 30), 14)[-1])


def test_ema_coincide_con_pandas():
    c = serie(np.random.default_rng(1).normal(size=60).cumsum())
    assert ema(c.to_numpy(), 20) == pytest.approx(c.ewm(span=20, adjust=False).mean().to_numpy())


def test_adx_esta_entre_cero_y_uno_y_es_alto_en_tendencia():
    sube = serie(np.arange(80, dtype=float))
    valor = adx(sube + 0.5, sube - 0.5, sube, 14)[-1]
    assert 0.9 < valor <= 1.0
