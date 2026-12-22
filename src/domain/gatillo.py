"""Gatillo: quién da la dirección. 1 compra, -1 venta, 0 sin señal. Los filtros deciden después si se abre."""
import pandas as pd

from src.domain.indicadores import direccion_di


def direccion_gatillo(h1: pd.DataFrame, periodo_wilder: int) -> int:
    """Compra si +DI > -DI en la última vela, venta si -DI > +DI. `h1` lleva high, low, close."""
    return int(direccion_di(h1["high"], h1["low"], h1["close"], periodo_wilder)[-1])
