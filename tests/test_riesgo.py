from dataclasses import replace

import pytest

from src.domain.riesgo import Par, ParametrosRiesgo, preparar, sl_geometrico_pips, valor_pip_eur

P = ParametrosRiesgo(buffer_spread_pips=2.0, comision_por_lote_eur=5.0, ganancia_min_eur=3.0,
                     sl_min_pips=10.0, sl_max_pips=50.0, sl_atr_fallback=1.5, sl_atr_tope=1.5,
                     nivel_min_pips=5.0, nivel_atr=0.75, ventana_niveles=120, swing_lado=2, max_candidatos=6)
EURUSD = Par("EURUSD", pip_size=0.0001, tamano_contrato=100000, lote_paso=0.01, lote_max=0.5,
             riesgo_pct=0.01, bloqueo_min_eur=4.0)
USDJPY = Par("USDJPY", pip_size=0.01, tamano_contrato=100000, lote_paso=0.01, lote_max=0.5,
             riesgo_pct=0.01, bloqueo_min_eur=2.0)


def test_valor_del_pip_en_euros():
    assert valor_pip_eur(EURUSD, 1.10) == pytest.approx(10 / 1.10)
    assert valor_pip_eur(USDJPY, 160.0) == pytest.approx(1000 / 160.0)


def test_sl_sin_nivel_usa_el_atr_acotado():
    # 1,5 x 20 = 30 pips, recortado por el tope de ATR (1,5 x 20 - 2 de buffer = 28)
    assert sl_geometrico_pips(EURUSD, P, 1, 1.1000, 20.0, None) == 28.0
    assert sl_geometrico_pips(EURUSD, P, 1, 1.1000, 4.0, None) == 10.0   # suelo
    assert sl_geometrico_pips(EURUSD, P, 1, 1.1000, 40.0, None) == 50.0  # techo


def test_sl_en_el_nivel_con_el_buffer_por_fuera():
    # compra, suelo 12 pips por debajo + 2 de buffer = 14; ATR 20 pips: tope 1,5*20-2 = 28
    assert sl_geometrico_pips(EURUSD, P, 1, 1.1000, 20.0, 1.0988) == pytest.approx(14.0)
    # venta: techo 12 pips por encima
    assert sl_geometrico_pips(EURUSD, P, -1, 1.1000, 20.0, 1.1012) == pytest.approx(14.0)


def test_el_tope_de_atr_recorta_un_nivel_lejano():
    # nivel a 40 pips, ATR 20: tope 1,5*20 - 2 = 28
    assert sl_geometrico_pips(EURUSD, P, 1, 1.1000, 20.0, 1.0960) == pytest.approx(28.0)


def velas(precio=1.1000, arriba=1.1040, abajo=1.0980):
    # swing alto en `arriba` y swing bajo en `abajo`, más dos velas finales sin confirmar
    alto = [precio, precio + 0.0005, precio + 0.0010, arriba, precio + 0.0010, precio + 0.0003, precio, precio]
    bajo = [precio - 0.0020, precio - 0.0015, precio - 0.0010, precio, precio - 0.0010, abajo, precio - 0.0005, precio - 0.0003]
    return alto, bajo


def operar(direccion=1, equity=1000.0, atr=0.0020, par=EURUSD, eur=1.10, **cambios):
    alto, bajo = velas()
    return preparar(par, P, direccion, 1.1000, equity, atr, alto, bajo, eur)


def test_una_compra_factible_cumple_los_tres_invariantes():
    op = operar(1)
    assert op.ok and op.motivo == ""
    ppl = 10 / 1.10
    assert op.riesgo_eur <= 1000 * 0.01 + 1e-9                       # I1
    assert op.riesgo_eur >= EURUSD.bloqueo_min_eur                   # I2
    assert op.ganancia_neta_eur >= max(P.ganancia_min_eur, EURUSD.bloqueo_min_eur)   # I3
    assert op.lotes == pytest.approx(0.04)                           # 10 € / (sl 24 * 9,09)
    assert op.sl_pips == pytest.approx(24.0)                         # nivel 20 + buffer 2 + buffer 2
    assert op.tp_pips == pytest.approx(40.0)
    assert op.riesgo_eur == pytest.approx(0.04 * 24 * ppl)


def test_los_precios_de_sl_y_tp_van_en_el_sentido_de_la_operacion():
    compra = operar(1)
    assert compra.precio_sl < 1.1000 < compra.precio_tp
    assert compra.precio_sl == pytest.approx(1.1000 - 24 * 0.0001)


def test_sin_nivel_objetivo_no_se_abre():
    alto, bajo = velas()
    op = preparar(EURUSD, P, -1, 1.1000, 1000.0, 0.0020, alto, [b + 1 for b in bajo], 1.10)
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
    op = preparar(EURUSD, exigente, 1, 1.1000, 1000.0, 0.0020, alto, bajo, 1.10)
    assert not op.ok and op.motivo == "tp_no_paga"


def test_un_nivel_dentro_de_la_banda_no_cuenta_como_objetivo():
    alto, bajo = velas(arriba=1.1007)    # a 7 pips, menos que 0,75 ATR (15 pips)
    op = preparar(EURUSD, P, 1, 1.1000, 1000.0, 0.0020, alto, bajo, 1.10)
    assert not op.ok and op.motivo == "sin_nivel_objetivo"


def test_un_par_jpy_usa_su_pip_y_su_conversion():
    # USDJPY a 160: pip 0,01; ATR 0,40 = 40 pips; niveles a 80 arriba y 40 abajo
    alto = [160.00, 160.10, 160.20, 160.80, 160.20, 160.05, 160.00, 160.00]
    bajo = [159.50, 159.60, 159.80, 160.00, 159.80, 159.60, 159.90, 159.95]
    op = preparar(USDJPY, P, 1, 160.00, 1000.0, 0.40, alto, bajo, 160.0)
    assert op.ok
    assert op.tp_pips == pytest.approx(80.0)
    assert op.precio_tp == pytest.approx(160.80)
