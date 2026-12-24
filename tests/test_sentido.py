from dataclasses import replace

from src.domain.lectura import Lectura
from src.domain.sentido import sentido

BASE = Lectura(cierre=1.1, atr=0.001, mas_di=0.30, menos_di=0.10, ema=1.1, macd_hist=0.0, sma=1.1,
               sma_referencia=1.1, cierre_referencia=1.1, mas_di_cerrada=0.30, menos_di_cerrada=0.10, adx=0.25,
               rsi=0.5)


def test_el_sentido_es_el_del_di_dominante():
    assert sentido(BASE) == 1
    assert sentido(replace(BASE, mas_di=0.10, menos_di=0.30)) == -1


def test_sin_dominante_o_sin_di_no_hay_sentido():
    assert sentido(replace(BASE, mas_di=0.2, menos_di=0.2)) == 0
    assert sentido(replace(BASE, mas_di=None)) == 0 and sentido(replace(BASE, menos_di=None)) == 0
