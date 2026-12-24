import numpy as np
import pandas as pd

from src.domain.lateral import ParametrosLateral, es_lateral

P = ParametrosLateral(periodo_wilder=14, ventana_horas=24, desplazamiento_max_atr=1.5,
                      macd_rapida=12, macd_lenta=26, macd_senal=9, macd_hist_max_atr=0.15, sma_periodo=200,
                      sma_pendiente_max_atr=0.5, senales_min=2)


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def rango():
    return 1.1 + 0.0001 * np.sin(np.arange(300))


def test_un_rango_estrecho_es_lateral():
    assert es_lateral(h1(rango()), P) is True


def test_basta_con_las_senales_minimas():
    from dataclasses import replace
    con_pendiente = replace(P, sma_pendiente_max_atr=-1.0)       # la SMA deja de contar como plana: 2 de 3
    assert es_lateral(h1(rango()), con_pendiente) is True
    assert es_lateral(h1(rango()), replace(con_pendiente, senales_min=3)) is False


def test_una_tendencia_limpia_no_es_lateral():
    # desplazamiento grande y SMA con pendiente: dos señales de tendencia; el MACD solo no basta
    assert es_lateral(h1(1.1 + np.arange(300) * 0.001), P) is False


def test_el_histograma_del_macd_se_mide_en_atr_y_no_depende_del_nivel_del_precio():
    from dataclasses import replace
    solo_macd = replace(P, senales_min=3)                     # en el rango, desplazamiento y SMA ya son laterales
    assert es_lateral(h1(rango()), replace(solo_macd, macd_hist_max_atr=1e-9)) is False
    assert es_lateral(h1(rango()), replace(solo_macd, macd_hist_max_atr=10.0)) is True
    for umbral in np.logspace(-8, 1, 46):                      # mismo rango a otro nivel de precio: mismo resultado
        p = replace(solo_macd, macd_hist_max_atr=umbral)
        assert es_lateral(h1(rango()), p) == es_lateral(h1(rango() + 100.0), p)
    assert not hasattr(P, "macd_hist_max")


def test_bollinger_ya_no_es_senal_del_lateral():
    assert not {"bollinger_periodo", "bollinger_desviaciones", "bb_pos_max"} & set(ParametrosLateral.__dataclass_fields__)


def test_el_adx_ya_no_es_senal_del_lateral():
    import inspect
    assert "adx_velas" not in inspect.signature(es_lateral).parameters and not hasattr(P, "adx_max")


def test_sin_historia_no_se_decide():
    assert es_lateral(h1(rango()[:10]), P) is None
    assert es_lateral(h1(rango()[:210]), P) is None             # sin historia para la SMA
