import numpy as np
import pandas as pd

from src.domain.indicadores import adx, atr, di, ema, macd_histograma, rsi
from src.domain.lectura import ParametrosLectura, leer

P = ParametrosLectura(periodo_wilder=14, ema_periodo=20, macd_rapida=12, macd_lenta=26, macd_senal=9,
                      sma_periodo=20, ventana_horas=24)


def h1(cierres, ancho=0.0005):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + ancho, "low": c - ancho, "close": c})


ONDA = 1.1 + 0.002 * np.sin(np.arange(120) / 5)


def test_la_lectura_es_la_ultima_vela_de_cada_indicador():
    v = h1(ONDA)
    h, l, c = (v[k].to_numpy(float) for k in ("high", "low", "close"))
    lectura = leer(v, P)
    mas, menos = di(h, l, c, 14)
    assert lectura.cierre == c[-1] and lectura.atr == float(atr(h, l, c, 14)[-1])
    assert (lectura.mas_di, lectura.menos_di) == (float(mas[-1]), float(menos[-1]))
    assert lectura.ema == float(ema(c, 20)[-1]) and lectura.macd_hist == float(macd_histograma(c, 12, 26, 9)[-1])


def test_las_referencias_son_las_de_hace_la_ventana():
    c = ONDA
    lectura = leer(h1(c), P)
    assert lectura.cierre_referencia == c[-25]                  # la última vela de hace 24 h o más
    assert lectura.sma == float(c[-20:].mean()) and lectura.sma_referencia == float(c[-44:-24].mean())


def test_sin_calentamiento_los_datos_faltan_y_no_se_rellenan():
    lectura = leer(h1(ONDA[:10]), P)
    assert lectura.atr is None and lectura.mas_di is None and lectura.menos_di is None
    assert lectura.macd_hist is None and lectura.sma is None
    assert lectura.sma_referencia is None and lectura.cierre_referencia is None


def test_un_atr_nulo_cuenta_como_dato_que_falta():
    assert leer(h1(np.full(60, 1.1), ancho=0.0), P).atr is None


def test_par_jpy_las_mismas_cuentas_a_otra_escala():
    lectura, jpy = leer(h1(ONDA), P), leer(h1(ONDA * 136.0, ancho=0.0005 * 136.0), P)
    assert np.isclose(jpy.atr, 136.0 * lectura.atr) and np.isclose(jpy.mas_di, lectura.mas_di)


def test_los_di_de_la_vela_cerrada_son_los_de_la_penultima():
    v = h1(ONDA)
    lectura, sin_ultima = leer(v, P), leer(v.iloc[:-1], P)
    assert (lectura.mas_di_cerrada, lectura.menos_di_cerrada) == (sin_ultima.mas_di, sin_ultima.menos_di)
    assert lectura.mas_di_cerrada != lectura.mas_di
    corta = leer(h1(ONDA[:15]), P)                       # el DI de la última ya existe, el de la cerrada aún no
    assert corta.mas_di is not None and corta.mas_di_cerrada is None


def test_la_lectura_trae_el_adx_de_la_ultima_vela():
    v = h1(ONDA)
    h, l, c = (v[k].to_numpy(float) for k in ("high", "low", "close"))
    assert leer(v, P).adx == float(adx(h, l, c, 14)[-1])
    assert leer(h1(ONDA[:20]), P).adx is None


def test_la_lectura_trae_el_rsi_de_la_ultima_vela():
    v = h1(ONDA)
    assert leer(v, P).rsi == float(rsi(v["close"].to_numpy(float), 14)[-1])
    assert leer(h1(ONDA[:10]), P).rsi is None
