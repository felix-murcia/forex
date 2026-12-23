import numpy as np
import pandas as pd

from src.domain.gatillo import direccion_gatillo

VENTANA = 3


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def ruptura(fase):
    """Rango lateral (ADX bajo) y ruptura al alza desde la vela 80."""
    base = 1.1 + 0.0004 * np.sin(np.arange(80) / 2.0 + fase)
    return np.concatenate([base, base[-1] + np.arange(1, 13) * 0.001])


def test_cruce_reciente_con_adx_subiendo_da_compra():
    c = ruptura(3.5)                         # +DI cruza por encima de -DI en la vela 80, con el ADX subiendo
    assert direccion_gatillo(h1(c[:81]), 14, VENTANA) == 1          # cruce en la vela actual
    assert direccion_gatillo(h1(c[:83]), 14, VENTANA) == 1          # cruce hace dos velas: aún vale


def test_cruce_mas_antiguo_que_la_ventana_no_es_gatillo():
    assert direccion_gatillo(h1(ruptura(3.5)[:84]), 14, VENTANA) == 0


def test_cruce_reciente_con_adx_bajando_no_es_gatillo():
    c = ruptura(0.0)                         # cruce en la vela 76 con el ADX bajando
    assert direccion_gatillo(h1(c[:77]), 14, VENTANA) == 0


def test_cruce_a_la_baja_da_venta():
    espejo = 2.2 - ruptura(3.5)
    assert direccion_gatillo(h1(espejo[:81]), 14, VENTANA) == -1


def test_una_tendencia_sin_cruce_no_es_gatillo():
    assert direccion_gatillo(h1(1.1 + np.arange(100) * 0.0005), 14, VENTANA) == 0


def test_sin_historia_no_hay_gatillo():
    assert direccion_gatillo(h1([1.1, 1.1001]), 14, VENTANA) == 0
