from dataclasses import replace

import pytest

from src.domain.niveles import Niveles
from src.domain.riesgo import (Cuenta, Distancias, Entrada, Par, ParametrosRiesgo, preparar, preparar_atr,
                                valor_pip_eur)

P = ParametrosRiesgo(nivel_margen_pips=3.0, comision_por_lote_eur=5.0, ganancia_min_eur=3.0,
                     sl_min_pips=10.0, sl_max_pips=50.0, sl_atr_tope=1.5,
                     nivel_min_pips=5.0, nivel_atr=0.75, ventana_niveles=120, swing_lado=2, spread_max_frac_sl=0.10,
                     ratio_tp_sl_min=1.0)
EURUSD = Par("EURUSD", pip_size=0.0001, tamano_contrato=100000, lote_paso=0.01, lote_max=0.5,
             riesgo_pct=0.01, bloqueo_min_eur=4.0)
USDJPY = Par("USDJPY", pip_size=0.01, tamano_contrato=100000, lote_paso=0.01, lote_max=0.5,
             riesgo_pct=0.01, bloqueo_min_eur=2.0)


def test_valor_del_pip_en_euros():
    assert valor_pip_eur(EURUSD, 1.10) == pytest.approx(10 / 1.10)
    assert valor_pip_eur(USDJPY, 160.0) == pytest.approx(1000 / 160.0)


def velas(precio=1.1000, arriba=1.1040, abajo=1.0980):
    # swing alto en `arriba` y swing bajo en `abajo`, más dos velas finales sin confirmar
    alto = [precio, precio + 0.0005, precio + 0.0010, arriba, precio + 0.0010, precio + 0.0003, precio, precio]
    bajo = [precio - 0.0020, precio - 0.0015, precio - 0.0010, precio, precio - 0.0010, abajo, precio - 0.0005, precio - 0.0003]
    return alto, bajo


def operar(direccion=1, equity=1000.0, atr=0.0020, par=EURUSD, eur=1.10, spread=0.5, **cambios):
    alto, bajo = velas()
    return preparar(par, replace(P, **cambios), Entrada(direccion, 1.1000, spread), Cuenta(equity, eur),
                    Niveles(atr, alto, bajo))


def test_una_compra_factible_cumple_los_tres_invariantes():
    op = operar(1)
    assert op.ok and op.motivo == ""
    ppl = 10 / 1.10
    assert op.riesgo_eur <= 1000 * 0.01 + 1e-9                       # I1
    assert op.riesgo_eur >= EURUSD.bloqueo_min_eur                   # I2
    assert op.ganancia_neta_eur >= max(P.ganancia_min_eur, EURUSD.bloqueo_min_eur)   # I3
    assert op.lotes == pytest.approx(0.04)                           # 10 € / (sl 23 * 9,09)
    assert op.sl_pips == pytest.approx(23.0)                         # soporte a 20 pips + 3 por detrás
    assert op.tp_pips == pytest.approx(37.0)                         # resistencia a 40 pips - 3 por delante
    assert op.riesgo_eur == pytest.approx(0.04 * 23 * ppl)


def test_los_precios_de_sl_y_tp_van_en_el_sentido_de_la_operacion():
    compra = operar(1)
    assert compra.precio_sl < 1.1000 < compra.precio_tp
    assert compra.precio_sl == pytest.approx(1.0977)                 # 3 pips bajo el soporte 1,0980
    assert compra.precio_tp == pytest.approx(1.1037)                 # 3 pips antes de la resistencia 1,1040


def test_sin_nivel_objetivo_no_se_abre():
    alto, bajo = velas()
    op = preparar(EURUSD, P, Entrada(-1, 1.1000, 0.5), Cuenta(1000.0, 1.10), Niveles(0.0020, alto, [b + 1 for b in bajo]))
    assert not op.ok and op.motivo == "sin_nivel_objetivo"


def test_si_ni_el_lote_minimo_cabe_en_el_riesgo_no_se_abre():
    op = operar(1, equity=50.0)
    assert not op.ok and op.motivo == "riesgo_no_cabe"


def test_si_el_riesgo_no_llega_al_bloqueo_no_se_abre():
    op = operar(1, equity=400.0)   # lote 0,01 -> 2,2 € < 4 €
    assert not op.ok and op.motivo == "bloqueo_no_cabe"


def test_un_objetivo_que_no_paga_la_ganancia_minima_no_se_abre():
    alto, bajo = velas()
    exigente = replace(P, ganancia_min_eur=100.0)
    op = preparar(EURUSD, exigente, Entrada(1, 1.1000, 0.5), Cuenta(1000.0, 1.10), Niveles(0.0020, alto, bajo))
    assert not op.ok and op.motivo == "tp_no_paga"


def test_un_nivel_dentro_de_la_banda_no_cuenta_como_objetivo():
    alto, bajo = velas(arriba=1.1007)    # a 7 pips, menos que 0,75 ATR (15 pips)
    op = preparar(EURUSD, P, Entrada(1, 1.1000, 0.5), Cuenta(1000.0, 1.10), Niveles(0.0020, alto, bajo))
    assert not op.ok and op.motivo == "sin_nivel_objetivo"


def test_un_par_jpy_usa_su_pip_y_su_conversion():
    # USDJPY a 160: pip 0,01; ATR 0,40 = 40 pips; niveles a 80 arriba y 40 abajo
    alto = [160.00, 160.10, 160.20, 160.80, 160.20, 160.05, 160.00, 160.00]
    bajo = [159.50, 159.60, 159.80, 160.00, 159.80, 159.60, 159.90, 159.95]
    op = preparar(USDJPY, P, Entrada(1, 160.00, 0.5), Cuenta(1000.0, 160.0), Niveles(0.40, alto, bajo))
    assert op.ok
    assert op.tp_pips == pytest.approx(77.0) and op.sl_pips == pytest.approx(43.0)
    assert op.precio_tp == pytest.approx(160.77) and op.precio_sl == pytest.approx(159.57)


def test_sin_soporte_por_detras_no_se_abre():
    alto, bajo = velas()
    sin_soporte = [b + 0.0030 if i == 5 else b for i, b in enumerate(bajo)]   # el swing bajo desaparece
    op = preparar(EURUSD, P, Entrada(1, 1.1000, 0.5), Cuenta(1000.0, 1.10), Niveles(0.0020, alto, sin_soporte))
    assert not op.ok and op.motivo == "sin_nivel_stop"


def test_un_stop_fuera_de_los_topes_no_se_abre():
    assert operar(1, sl_atr_tope=1.0).motivo == "stop_fuera_de_topes"     # 23 pips > 1,0 x ATR 20
    assert operar(1, sl_max_pips=20.0).motivo == "stop_fuera_de_topes"    # 23 pips > 20
    assert operar(1, sl_min_pips=30.0).motivo == "stop_fuera_de_topes"    # 23 pips < 30


def test_el_spread_no_puede_pasar_de_su_fraccion_del_sl():
    sl = operar(1).sl_pips                                              # 23 pips: hasta 2,3 pips de spread
    assert operar(1, spread=0.10 * sl).ok
    assert operar(1, spread=0.10 * sl + 0.01).motivo == "spread_caro"


def test_en_un_par_jpy_el_spread_tambien_se_compara_en_pips_con_el_sl():
    alto = [160.00, 160.10, 160.20, 160.80, 160.20, 160.05, 160.00, 160.00]
    bajo = [159.50, 159.60, 159.80, 160.00, 159.80, 159.60, 159.90, 159.95]
    assert preparar(USDJPY, P, Entrada(1, 160.00, 4.3), Cuenta(1000.0, 160.0), Niveles(0.40, alto, bajo)).ok          # SL 43 pips
    assert preparar(USDJPY, P, Entrada(1, 160.00, 4.4), Cuenta(1000.0, 160.0), Niveles(0.40, alto, bajo)).motivo == "spread_caro"


def test_sin_spread_no_se_abre_y_se_nombra():
    import math
    assert operar(1, spread=None).motivo == "sin dato: spread"
    assert operar(1, spread=math.nan).motivo == "sin dato: spread"


def test_un_tp_menor_que_el_sl_no_se_abre():
    alto, bajo = velas(arriba=1.1018)    # TP 18 - 3 = 15 pips frente a un SL de 20 + 3 = 23
    op = preparar(EURUSD, P, Entrada(1, 1.1000, 0.5), Cuenta(1000.0, 1.10), Niveles(0.0020, alto, bajo))
    assert not op.ok and op.motivo == "ratio_tp_sl_bajo"


def test_el_tp_debe_llegar_al_multiplo_minimo_del_sl():
    assert operar(1, ratio_tp_sl_min=1.6).ok                               # TP 37 >= 1,6 x SL 23 = 36,8
    assert operar(1, ratio_tp_sl_min=1.7).motivo == "ratio_tp_sl_bajo"     # TP 37 < 1,7 x SL 23 = 39,1


def test_con_ratio_cero_no_se_limita_el_tp_frente_al_sl():
    alto, bajo = velas(arriba=1.1018)
    op = preparar(EURUSD, replace(P, ratio_tp_sl_min=0.0), Entrada(1, 1.1000, 0.5), Cuenta(1000.0, 1.10),
                  Niveles(0.0020, alto, bajo))
    assert op.ok and op.tp_pips == pytest.approx(15.0) and op.sl_pips == pytest.approx(23.0)


def test_en_un_par_jpy_el_ratio_compara_pips_de_jpy():
    alto = [160.00, 160.10, 160.20, 160.80, 160.20, 160.05, 160.00, 160.00]   # TP 77 pips
    bajo = [159.50, 159.60, 159.80, 160.00, 159.80, 159.60, 159.90, 159.95]   # SL 43 pips
    jpy = lambda ratio: preparar(USDJPY, replace(P, ratio_tp_sl_min=ratio), Entrada(1, 160.00, 0.5),
                                 Cuenta(1000.0, 160.0), Niveles(0.40, alto, bajo))
    assert jpy(1.7).ok                                     # 77 >= 1,7 x 43 = 73,1
    assert jpy(1.8).motivo == "ratio_tp_sl_bajo"           # 77 < 1,8 x 43 = 77,4


def atr_fijo(direccion=1, equity=1000.0, atr=0.0020, par=EURUSD, eur=1.10, spread=0.5, precio=1.1000, **cambios):
    pips = 2.0 * atr / par.pip_size                               # quien llama pasa los múltiplos del ATR a pips
    return preparar_atr(par, replace(P, **cambios), Entrada(direccion, precio, spread), Cuenta(equity, eur),
                        Distancias(pips, pips))


def test_sl_y_tp_fijos_a_veces_el_atr():
    op = atr_fijo(atr=0.0030)                                      # 2 ATR = 60 pips: sin topes del SL por pips
    assert op.ok and op.sl_pips == pytest.approx(60) and op.tp_pips == pytest.approx(60)
    assert op.precio_sl == pytest.approx(1.0940) and op.precio_tp == pytest.approx(1.1060)
    assert op.lotes == pytest.approx(0.01 * 1000 / (60 * 10 / 1.10), abs=0.01) and op.riesgo_eur <= 10.0


def test_con_sl_y_tp_fijos_la_venta_va_al_reves():
    op = atr_fijo(direccion=-1)
    assert op.ok and op.precio_sl == pytest.approx(1.1040) and op.precio_tp == pytest.approx(1.0960)


def test_con_sl_y_tp_fijos_siguen_los_invariantes_de_dinero():
    assert atr_fijo(equity=10.0).motivo == "riesgo_no_cabe"
    assert atr_fijo(spread=4.5).motivo == "spread_caro"              # 10 % de 40 pips
    assert atr_fijo(spread=None).motivo == "sin dato: spread"
    assert atr_fijo(ganancia_min_eur=1000.0).motivo == "tp_no_paga"


def test_con_sl_y_tp_fijos_en_un_par_jpy():
    op = atr_fijo(par=USDJPY, atr=0.25, eur=160.0, precio=150.0)   # 2 ATR = 50 pips de 0,01
    assert op.ok and op.sl_pips == pytest.approx(50) and op.precio_sl == pytest.approx(149.5)
    assert op.riesgo_eur == pytest.approx(op.lotes * 50 * 1000 / 160.0)


def test_con_sl_y_tp_fijos_no_se_aplica_el_ratio_minimo():
    assert atr_fijo(ratio_tp_sl_min=2.0).ok     # la ruptura H4 trae su SL y su TP fijos del .env
