from dataclasses import replace

import numpy as np
import pandas as pd

from src.domain.filtros import Contexto
from src.domain.lateral import FiltroLateral, SenalDesplazamiento, SenalMacdPlano, SenalSmaPlana
from src.domain.lectura import Lectura, ParametrosLectura, leer

LECTURA = ParametrosLectura(periodo_wilder=14, ema_periodo=20, macd_rapida=12, macd_lenta=26, macd_senal=9,
                            sma_periodo=200, ventana_horas=24)
SENALES = (SenalDesplazamiento(1.5), SenalMacdPlano(0.15), SenalSmaPlana(0.5))


def h1(cierres, ancho=0.0005):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + ancho, "low": c - ancho, "close": c})


def rango():
    return 1.1 + 0.0001 * np.sin(np.arange(300))


def lateral(velas, senales=SENALES, senales_min=2):
    return FiltroLateral(senales, senales_min).motivo(Contexto(leer(velas, LECTURA), 1, 12, 0.0))


def test_un_rango_estrecho_es_lateral():
    assert lateral(h1(rango())) == "mercado lateral"


def test_basta_con_las_senales_minimas():
    con_pendiente = (SENALES[0], SENALES[1], SenalSmaPlana(-1.0))     # la SMA deja de contar como plana: 2 de 3
    assert lateral(h1(rango()), con_pendiente) == "mercado lateral"
    assert lateral(h1(rango()), con_pendiente, senales_min=3) is None


def test_una_tendencia_limpia_no_es_lateral():
    # desplazamiento grande y SMA con pendiente: dos señales de tendencia; el MACD solo no basta
    assert lateral(h1(1.1 + np.arange(300) * 0.001)) is None


def test_el_histograma_del_macd_se_mide_en_atr_y_no_depende_del_nivel_del_precio():
    def solo_macd(umbral):                                          # desplazamiento y SMA ya son laterales
        return (SENALES[0], SenalMacdPlano(umbral), SENALES[2])
    assert lateral(h1(rango()), solo_macd(1e-9), 3) is None
    assert lateral(h1(rango()), solo_macd(10.0), 3) == "mercado lateral"
    for umbral in np.logspace(-8, 1, 46):                          # mismo rango a otro nivel de precio: mismo resultado
        assert lateral(h1(rango()), solo_macd(umbral), 3) == lateral(h1(rango() + 100.0), solo_macd(umbral), 3)


def test_par_jpy_las_senales_van_en_atr():
    for senales_min in (1, 2, 3):
        jpy = lateral(h1(rango() * 136.0, ancho=0.0005 * 136.0), senales_min=senales_min)
        assert jpy == lateral(h1(rango()), senales_min=senales_min)


def test_cada_senal_sin_su_dato_no_decide():
    base = leer(h1(rango()), LECTURA)
    assert SenalDesplazamiento(1.5).cumple(replace(base, cierre_referencia=None)) is None
    assert SenalMacdPlano(0.15).cumple(replace(base, macd_hist=None)) is None
    assert SenalSmaPlana(0.5).cumple(replace(base, sma_referencia=None)) is None
    assert all(s.cumple(replace(base, atr=None)) is None for s in SENALES)


def test_sin_historia_no_se_decide():
    assert lateral(h1(rango()[:10])) == "sin dato: lateral"
    assert lateral(h1(rango()[:210])) == "sin dato: lateral"           # sin historia para la SMA de hace 24 h


def test_lectura_de_prueba_construible():
    assert isinstance(leer(h1(rango()), LECTURA), Lectura)
