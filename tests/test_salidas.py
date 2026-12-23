
from src.domain.salidas import ParametrosSalida, bloqueos_ea

P = ParametrosSalida(disparo_eur=12.0, temprano_frac=0.75, temprano_eur=3.3, trail_frac=0.25, trail_min_pips=15.0,
                     trail_atr_mult=2.0)


def test_bloqueo_por_euros_y_trailing_al_primer_riesgo():
    # 0,1 lotes en EURUSD-like: 1 EUR por pip. 12 EUR = 12 pips (antes de 1R = 20) y asegura 4 EUR = 4 pips.
    assert bloqueos_ea(P, sl_pips=20.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=0.0) == [(12.0, 4.0), (20.0, 15.0)]


def test_con_mas_lotes_los_pips_se_acortan():
    assert bloqueos_ea(P, sl_pips=20.0, euros_por_pip=2.0, bloqueo_eur=4.0, atr_pips=0.0) == [(6.0, 2.0), (20.0, 15.0)]


def test_el_bloqueo_temprano_gana_si_llega_antes():
    # 1R = 8 pips: el 75 % (6 pips) llega antes que 8 y que 12 euros; asegura 3,3 euros
    assert bloqueos_ea(P, sl_pips=8.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=0.0) == [(6.0, 3.3), (8.0, 15.0)]


def test_el_trailing_no_baja_del_bloqueo_si_este_es_mayor():
    # 5 EUR por pip: 4 EUR = 0,8 pips; trail = max(25 % de 40 = 10, 15, 0,8) = 15
    assert bloqueos_ea(P, sl_pips=40.0, euros_por_pip=5.0, bloqueo_eur=4.0, atr_pips=0.0)[-1] == (40.0, 15.0)
    # con riesgo grande en euros el 25 % supera al minimo en pips
    assert bloqueos_ea(P, sl_pips=80.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=0.0)[-1] == (80.0, 20.0)


def test_sin_trailing_si_el_riesgo_no_llega_al_bloqueo_minimo():
    # 3 pips x 1 EUR = 3 EUR de riesgo, menos que los 4 EUR a asegurar
    assert [b for b in bloqueos_ea(P, sl_pips=3.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=0.0) if b[0] == 3.0 and b[1] == 15.0] == []


def test_el_trailing_asegura_al_menos_el_multiplo_del_atr_como_el_ea():
    # EA: distancia mínima = mayor de TrailingMinPips y TrailingATRMult x ATR(14) del gráfico. ATR 12 pips: 24 pips
    assert bloqueos_ea(P, sl_pips=20.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=12.0)[-1] == (20.0, 24.0)
    # con ATR pequeño manda el mínimo en pips
    assert bloqueos_ea(P, sl_pips=20.0, euros_por_pip=1.0, bloqueo_eur=4.0, atr_pips=5.0)[-1] == (20.0, 15.0)
