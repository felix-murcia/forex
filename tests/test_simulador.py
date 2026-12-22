import numpy as np
import pytest

from src.domain.simulador import Orden, resumen, simular

PIP = 0.0001


def barras(filas, t0=0.0, paso=3600.0):
    """filas: (apertura, alto, bajo, cierre) por vela."""
    a = np.array(filas, dtype=float)
    return {"t": t0 + paso * np.arange(len(a)), "o": a[:, 0], "h": a[:, 1], "l": a[:, 2], "c": a[:, 3]}


def una_vez(orden):
    """decidir que solo abre en la vela 0."""
    return lambda i, apertura: orden if i == 0 else None


def simula(h1, orden, fino=None, spread=0.0, comision=0.0):
    return simular(h1, fino, una_vez(orden), pip=PIP, spread_pips=spread, comision_lote=comision, calentamiento=0, tolerancia_pips=0.0)


def test_compra_toca_tp():
    h1 = barras([(1.1000, 1.1000, 1.1000, 1.1000), (1.1000, 1.1030, 1.0995, 1.1020), (1.1020,) * 4])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0))
    assert [(o["razon"], o["pips"]) for o in ops] == [("TP", 25.0)]
    assert ops[0]["eur"] == pytest.approx(25 * 0.1 * 10.0)


def test_compra_toca_sl_y_entra_al_ask():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1005, 1.0970, 1.0980), (1.0980,) * 4])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0), spread=2.0)
    assert ops[0]["razon"] == "SL"
    assert ops[0]["pips"] == pytest.approx(-20.0)


def test_venta_ve_el_spread_en_el_stop_y_el_objetivo():
    # entrada al bid 1.1000; el stop (1.1020) se toca con el ask: alto + spread
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1019, 1.0990, 1.1000), (1.1000,) * 4])
    ops = simula(h1, Orden(-1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0), spread=2.0)
    assert ops[0]["razon"] == "SL"


def test_peor_caso_en_h1_sl_antes_que_tp():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0))
    assert ops[0]["razon"] == "SL" and ops[0]["resolucion"] == "H1"


def test_con_velas_finas_se_sabe_que_se_toco_primero():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4])
    # M1: primero sube a 1.1030 (TP) y despues baja
    fino = barras([(1.1000,) * 4, (1.1000, 1.1030, 1.1000, 1.1030), (1.1030, 1.1030, 1.0970, 1.0970)],
                  t0=3600.0, paso=60.0)
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0), fino=fino)
    assert ops[0]["razon"] == "TP" and ops[0]["resolucion"] == "M1"


def test_tocar_el_objetivo_justo_cuenta_aunque_el_float_baile():
    # 1.1000 + 13 pips da 1.1013000000000002 en float: un maximo exacto de 1.1013 no lo alcanza sin tolerancia
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1013, 1.1000, 1.1010), (1.1010,) * 4])
    orden = Orden(1, sl_pips=20, tp_pips=13, lotes=0.1, ppl_eur=10.0)

    def corre(tolerancia):
        return simular(h1, None, una_vez(orden), pip=PIP, spread_pips=0.0, comision_lote=0.0,
                       calentamiento=0, tolerancia_pips=tolerancia)[0]["razon"]
    assert corre(0.0) == "fin"
    assert corre(1e-6) == "TP"


def test_un_bloqueo_sube_el_stop_y_cierra_en_beneficio():
    # sube 12 pips (dispara el bloqueo, asegura 4), luego cae hasta el stop subido
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1012, 1.0999, 1.1010), (1.1010, 1.1011, 1.0990, 1.0995), (1.0995,) * 4])
    ordn = Orden(1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0, bloqueos=[(10.0, 4.0)])
    fino = None
    # dentro de la misma H1, con el peor caso, el stop original gana: se resuelve en la vela siguiente
    ops = simula(h1, ordn, fino)
    assert ops[0]["razon"] == "SL"
    assert ops[0]["pips"] == pytest.approx(4.0)


def test_el_bloqueo_no_baja_el_stop():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1012, 1.1000, 1.1010), (1.1010, 1.1011, 1.0990, 1.0995), (1.0995,) * 4])
    ordn = Orden(1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0, bloqueos=[(10.0, 6.0), (5.0, 2.0)])
    assert simula(h1, ordn)[0]["pips"] == pytest.approx(6.0)


def test_comision_se_descuenta_por_lote():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1030, 1.1000, 1.1020), (1.1020,) * 4])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=25, lotes=0.2, ppl_eur=10.0), comision=5.0)
    assert ops[0]["eur"] == pytest.approx(25 * 0.2 * 10.0 - 5.0 * 0.2)


def test_una_sola_posicion_a_la_vez():
    h1 = barras([(1.1000,) * 4] * 3 + [(1.1000, 1.1030, 1.1000, 1.1020)] + [(1.1020,) * 4] * 3)
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0)
    ops = simular(h1, None, lambda i, a: ordn, pip=PIP, spread_pips=0.0, comision_lote=0.0, calentamiento=0, tolerancia_pips=0.0)
    # la primera abre en la vela 1 y cierra en la 3; la siguiente decision es la de la vela 3 (no se decide con posicion)
    assert [o["i"] for o in ops] == [0, 3]


def test_sin_cierre_se_liquida_al_final():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1005, 1.0995, 1.1004), (1.1004, 1.1006, 1.1002, 1.1005)])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0))
    assert ops[0]["razon"] == "fin" and ops[0]["pips"] == pytest.approx(5.0)


def test_resumen_totales_y_caida():
    ops = [{"eur": 10.0, "direccion": 1}, {"eur": -30.0, "direccion": -1}, {"eur": 5.0, "direccion": 1}]
    r = resumen(ops)
    assert r["n"] == 3 and r["ganadoras"] == 2 and r["total"] == pytest.approx(-15.0)
    assert r["peor_caida"] == pytest.approx(-30.0)
    assert r["por_lado"]["BUY"]["n"] == 2 and r["por_lado"]["SELL"]["total"] == pytest.approx(-30.0)
