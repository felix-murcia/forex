import numpy as np
import pandas as pd

from src.domain.lateral import ParametrosLateral, es_lateral

P = ParametrosLateral(periodo_wilder=14, ventana_horas=24, desplazamiento_max_atr=1.5, adx_h4_tendencia_min=0.25,
                      bollinger_periodo=20, bollinger_desviaciones=2.0, bb_pos_max=0.8, atr_pct_max=0.015,
                      macd_rapida=12, macd_lenta=26, macd_senal=9, macd_hist_max=0.0002, sma_periodo=200,
                      sma_pendiente_max_atr=0.5, senales_min=4)


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def rango():
    return 1.1 + 0.0001 * np.sin(np.arange(300))


def test_un_rango_estrecho_con_h4_sin_tendencia_es_lateral():
    assert es_lateral(h1(rango()), 0.15, P) is True


def test_basta_con_las_senales_minimas_un_adx_alto_no_anula_a_las_otras_cuatro():
    from dataclasses import replace
    assert es_lateral(h1(rango()), 0.30, P) is True
    assert es_lateral(h1(rango()), 0.30, replace(P, senales_min=6)) is False


def test_una_tendencia_limpia_no_es_lateral():
    # ADX alto y desplazamiento grande: dos señales de tendencia; MACD plano, ATR bajo y Bollinger no bastan
    assert es_lateral(h1(1.1 + np.arange(300) * 0.001), 0.90, P) is False


def test_sin_adx_h4_o_sin_historia_no_se_decide():
    assert es_lateral(h1(rango()), None, P) is None
    assert es_lateral(h1(rango()[:10]), 0.15, P) is None


def test_la_sma200_plana_es_la_sexta_senal():
    from dataclasses import replace
    seis = replace(P, senales_min=6)
    assert es_lateral(h1(rango()), 0.15, seis) is True
    assert es_lateral(h1(rango()), 0.15, replace(seis, sma_pendiente_max_atr=-1.0)) is False


def test_sin_historia_para_la_sma_no_se_decide():
    assert es_lateral(h1(rango()[:210]), 0.15, P) is None
