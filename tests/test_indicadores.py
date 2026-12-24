import numpy as np
import pandas as pd
import pytest

from src.domain.indicadores import adx, atr, di, direccion_di, ema, macd_histograma, media_simple, rsi, wilder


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


def test_di_en_tendencia_alcista_y_bajista():
    sube = serie(np.arange(40, dtype=float))     # sube 1 por vela: +DM 1, rango verdadero 1,5 -> +DI 2/3, -DI 0
    mas, menos = di(sube + 0.5, sube - 0.5, sube, 14)
    assert mas[-1] == pytest.approx(2 / 3) and menos[-1] == 0.0
    mas, menos = di(-sube + 0.5, -sube - 0.5, -sube, 14)
    assert mas[-1] == 0.0 and menos[-1] == pytest.approx(2 / 3)


def test_di_no_tiene_valor_durante_el_calentamiento():
    sube = serie(np.arange(10, dtype=float))
    mas, menos = di(sube + 0.5, sube - 0.5, sube, 14)
    assert np.isnan(mas[-1]) and np.isnan(menos[-1])


def test_ema_coincide_con_pandas():
    c = serie(np.random.default_rng(1).normal(size=60).cumsum())
    assert ema(c.to_numpy(), 20) == pytest.approx(c.ewm(span=20, adjust=False).mean().to_numpy())


def test_con_memoria_da_exactamente_lo_mismo_que_calcular_entera():
    from src.domain.indicadores import con_memoria, ema, wilder
    rng = np.random.default_rng(7)
    cerradas = rng.normal(size=300)
    memoria = {}
    for ultima in (0.5, -1.25, 3.0):          # varias consultas de la misma vela: solo cambia la última
        serie = np.append(cerradas, ultima)
        sin = (wilder(serie, 14), ema(serie, 20))
        with con_memoria(memoria):
            con = (wilder(serie, 14), ema(serie, 20))
        assert all(np.array_equal(a, b, equal_nan=True) for a, b in zip(sin, con))
    assert memoria                            # se ha usado


def test_con_memoria_y_semilla_en_la_ultima_vela():
    from src.domain.indicadores import con_memoria, wilder
    serie = np.array([np.nan, 1.0, 2.0, 3.0])  # la semilla de periodo 3 cae justo en la última
    with con_memoria({}):
        assert np.array_equal(wilder(serie, 3), np.array([np.nan, np.nan, np.nan, 2.0]), equal_nan=True)


def test_histograma_del_macd_es_el_macd_menos_su_senal_en_precio():
    c = 1.1 + 0.001 * np.sin(np.arange(80) / 4)
    macd = ema(c, 12) - ema(c, 26)
    assert np.array_equal(macd_histograma(c, 12, 26, 9), macd - ema(macd, 9))
    assert np.allclose(macd_histograma(c * 136.0, 12, 26, 9), 136.0 * macd_histograma(c, 12, 26, 9))   # JPY: escala


def test_media_simple_de_los_valores_que_acaban_antes_de_fin():
    v = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert media_simple(v, 2, 5) == 4.5 and media_simple(v, 3, 3) == 2.0
    assert media_simple(v, 3, 2) is None                       # no hay tantos valores antes de `fin`


def test_adx_es_el_wilder_del_dx_en_0_a_1():
    c = serie(np.random.default_rng(3).normal(size=120).cumsum())
    h, l = c + 0.4, c - 0.4
    mas, menos = di(h, l, c, 14)
    dx = np.abs(mas - menos) / (mas + menos)
    assert adx(h, l, c, 14) == pytest.approx(wilder(dx, 14), nan_ok=True)
    assert 0.0 <= np.nanmin(adx(h, l, c, 14)) and np.nanmax(adx(h, l, c, 14)) <= 1.0


def test_adx_en_tendencia_limpia_es_1_y_sin_calentamiento_falta():
    sube = serie(np.arange(60, dtype=float))     # solo +DM: DX 1 en cada vela
    a = adx(sube + 0.5, sube - 0.5, sube, 14)
    assert a[-1] == pytest.approx(1.0)
    assert np.isnan(a[26]) and not np.isnan(a[27])   # DI desde la vela 14 y 14 DX para la semilla


def test_adx_sin_movimiento_direccional_es_0():
    plano = serie(np.ones(40))
    assert adx(plano + 0.5, plano - 0.5, plano, 14)[-1] == 0.0


def test_rsi_de_wilder_en_0_a_1():
    c = serie(np.random.default_rng(5).normal(size=80).cumsum())
    delta = c.diff()
    ganancia, perdida = wilder(delta.clip(lower=0).to_numpy(), 14), wilder((-delta).clip(lower=0).to_numpy(), 14)
    assert rsi(c, 14) == pytest.approx(ganancia / (ganancia + perdida), nan_ok=True)
    assert rsi(serie(np.arange(30.0)), 14)[-1] == 1.0 and rsi(serie(-np.arange(30.0)), 14)[-1] == 0.0


def test_rsi_sin_movimiento_o_sin_calentamiento_falta():
    assert np.isnan(rsi(serie(np.ones(30)), 14)[-1])
    assert np.isnan(rsi(serie(np.arange(14.0)), 14)[-1]) and not np.isnan(rsi(serie(np.arange(15.0)), 14)[-1])
