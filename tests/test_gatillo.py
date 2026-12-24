import numpy as np
import pandas as pd

from src.domain.gatillo import direccion_gatillo

VENTANA = 3


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def gatillo(cierres):
    return direccion_gatillo(h1(cierres), 14, VENTANA)


def ruptura(fase):
    """Rango lateral (DI bajos) y ruptura al alza desde la vela 80."""
    base = 1.1 + 0.0004 * np.sin(np.arange(80) / 2.0 + fase)
    return np.concatenate([base, base[-1] + np.arange(1, 13) * 0.001])


GIRO = np.concatenate([1.1 - np.arange(80) * 0.0002, (1.1 - 79 * 0.0002) + np.arange(1, 21) * 0.0015])


def test_cruce_reciente_da_compra():
    c = ruptura(3.5)                         # +DI cruza por encima de -DI en la vela 80
    assert gatillo(c[:81]) == 1 and gatillo(c[:83]) == 1


def test_la_separacion_de_los_di_ya_no_es_del_gatillo():
    import inspect
    assert not {"di_min", "separacion_min"} & set(inspect.signature(direccion_gatillo).parameters)


def test_un_giro_de_tendencia_da_gatillo():
    assert gatillo(GIRO[:83]) == 1           # cruce en la vela 81; en la 82, +DI 0,25, -DI 0,13: separación 0,12


def test_cruce_mas_antiguo_que_la_ventana_no_es_gatillo():
    assert gatillo(ruptura(3.5)[:84]) == 0


def test_cruce_a_la_baja_da_venta():
    assert gatillo((2.2 - ruptura(3.5))[:83]) == -1


def test_una_tendencia_sin_cruce_no_es_gatillo():
    assert gatillo(1.1 + np.arange(100) * 0.0005) == 0


def test_sin_historia_no_hay_gatillo():
    assert gatillo([1.1, 1.1001]) == 0
