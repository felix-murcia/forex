import numpy as np
import pandas as pd

from src.domain.gatillo import direccion_gatillo


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def test_tendencia_alcista_da_compra():
    assert direccion_gatillo(h1(1.1 + np.arange(100) * 0.0005), 14) == 1


def test_tendencia_bajista_da_venta():
    assert direccion_gatillo(h1(1.1 - np.arange(100) * 0.0005), 14) == -1


def test_sin_historia_no_hay_gatillo():
    assert direccion_gatillo(h1([1.1, 1.1001]), 14) == 0
