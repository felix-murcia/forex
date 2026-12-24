import numpy as np
import pytest

from falsos import puntos_al_cierre
from src.domain.simulador import Costes, Orden, Punto, resumen, simular_puntos

PIP = 0.0001


def barras(filas, t0=0.0, paso=3600.0):
    """filas: (apertura, alto, bajo, cierre) por vela."""
    a = np.array(filas, dtype=float)
    return {"t": t0 + paso * np.arange(len(a)), "o": a[:, 0], "h": a[:, 1], "l": a[:, 2], "c": a[:, 3]}


def una_vez(orden):
    """decidir que solo abre en la vela 0."""
    return lambda p: orden if p.i_h1 == 0 else None


def simula(h1, orden, fino=None, spread=0.0, comision=0.0):
    return simular_puntos(puntos_al_cierre(h1), h1, fino, una_vez(orden), Costes(PIP, spread, comision, 0.0))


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
        return simular_puntos(puntos_al_cierre(h1), h1, None, una_vez(orden), Costes(PIP, 0.0, 0.0, tolerancia))[0]["razon"]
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
    ops = simular_puntos(puntos_al_cierre(h1), h1, None, lambda p: ordn, Costes(PIP, 0.0, 0.0, 0.0))
    # la primera abre en la vela 1 y cierra en la 3; la siguiente decision es la de la vela 3 (no se decide con posicion)
    assert [o["i"] for o in ops] == [0, 3]


def test_sin_cierre_se_liquida_al_final():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1005, 1.0995, 1.1004), (1.1004, 1.1006, 1.1002, 1.1005)])
    ops = simula(h1, Orden(1, sl_pips=20, tp_pips=40, lotes=0.1, ppl_eur=10.0))
    assert ops[0]["razon"] == "fin" and ops[0]["pips"] == pytest.approx(5.0)


def fino_con_subida(base, pip, minuto_subida, subida_pips):
    """M1 de tres horas, planos en `base`; en el minuto absoluto `minuto_subida` el máximo sube `subida_pips` y se queda ahí."""
    filas = [(base,) * 4] * 180
    arriba = base + subida_pips * pip
    filas[minuto_subida] = (base, arriba, base, arriba)
    filas[minuto_subida + 1:] = [(arriba,) * 4] * (180 - minuto_subida - 1)
    return barras(filas, t0=0.0, paso=60.0)


def h1_de(fino):
    """H1 coherente con un fino de tres horas."""
    filas = [(fino["o"][h * 60], fino["h"][h * 60:(h + 1) * 60].max(), fino["l"][h * 60:(h + 1) * 60].min(),
              fino["c"][(h + 1) * 60 - 1]) for h in range(3)]
    return barras(filas)


def punto_en(fino, minuto, i_h1=0):
    t = float(fino["t"][minuto])
    return Punto(t_decision=t, t_entrada=t, precio_apertura=float(fino["o"][minuto]), i_h1=i_h1)


def test_al_cierre_de_la_vela_se_decide_y_se_entra_en_la_apertura_siguiente():
    h1 = barras([(1.1000,) * 4, (1.1000, 1.1030, 1.0995, 1.1020), (1.1020,) * 4])
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0)
    ops = simular_puntos(puntos_al_cierre(h1), h1, None, una_vez(ordn), Costes(PIP, 1.0, 0.0, 0.0))
    assert ops[0]["t_decision"] == 3600.0 and ops[0]["apertura"] == 3600.0


def test_un_punto_dentro_de_la_hora_entra_en_su_minuto():
    fino = fino_con_subida(1.1000, PIP, minuto_subida=76, subida_pips=30)
    h1 = h1_de(fino)
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0)
    puntos = [punto_en(fino, m) for m in (60, 75, 90)]  # :00, :15 y :30 de la hora 1
    ops = simular_puntos(puntos, h1, fino, lambda p: ordn if p.t_decision == 4500.0 else None,
                         Costes(PIP, 0.0, 0.0, 0.0))
    assert len(ops) == 1
    assert (ops[0]["apertura"], ops[0]["t_decision"], ops[0]["razon"], ops[0]["resolucion"]) == (4500.0, 4500.0, "TP", "M1")
    assert ops[0]["pips"] == pytest.approx(25.0)


def test_una_sola_posicion_y_no_se_reentra_hasta_que_cierra():
    fino = fino_con_subida(1.1000, PIP, minuto_subida=76, subida_pips=30)
    h1 = h1_de(fino)
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0)
    puntos = [punto_en(fino, m) for m in (60, 75, 90)]
    ops = simular_puntos(puntos, h1, fino, lambda p: ordn, Costes(PIP, 0.0, 0.0, 0.0))
    # abre en :00 y cierra en el minuto 16; el punto de :15 cae dentro y se salta, el de :30 vuelve a entrar
    assert [o["t_decision"] for o in ops] == [3600.0, 5400.0]
    assert ops[1]["t_decision"] >= ops[0]["cierre"]


def test_un_punto_dentro_de_la_hora_no_se_resuelve_con_velas_h1_anteriores_a_su_entrada():
    # sin M1 que cubra el punto, la H1 de la hora donde se entra ya tiene datos previos a la entrada: se usa la siguiente
    fino = fino_con_subida(1.1000, PIP, minuto_subida=76, subida_pips=30)
    h1 = h1_de(fino)
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0)
    ops = simular_puntos([punto_en(fino, 90)], h1, None, lambda p: ordn, Costes(PIP, 0.0, 0.0, 0.0))
    assert ops[0]["resolucion"] == "H1" and ops[0]["cierre"] == 3 * 3600.0 and ops[0]["razon"] == "fin"


def test_par_jpy_con_pip_de_un_centesimo():
    pip = 0.01
    fino = fino_con_subida(160.00, pip, minuto_subida=76, subida_pips=30)
    h1 = h1_de(fino)
    ordn = Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=6.0)
    ops = simular_puntos([punto_en(fino, 75)], h1, fino, lambda p: ordn, Costes(pip, 0.0, 0.0, 0.0))
    assert (ops[0]["razon"], ops[0]["resolucion"]) == ("TP", "M1")
    assert ops[0]["pips"] == pytest.approx(25.0) and ops[0]["eur"] == pytest.approx(25 * 0.1 * 6.0)


def test_resumen_totales_y_caida():
    ops = [{"eur": 10.0, "direccion": 1}, {"eur": -30.0, "direccion": -1}, {"eur": 5.0, "direccion": 1}]
    r = resumen(ops)
    assert r["n"] == 3 and r["ganadoras"] == 2 and r["total"] == pytest.approx(-15.0)
    assert r["peor_caida"] == pytest.approx(-30.0)
    assert r["por_lado"]["BUY"]["n"] == 2 and r["por_lado"]["SELL"]["total"] == pytest.approx(-30.0)


def test_resumen_ganancia_y_perdida_medias_y_factor_de_beneficio():
    r = resumen([{"eur": 10.0, "direccion": 1}, {"eur": -30.0, "direccion": -1}, {"eur": 5.0, "direccion": 1}])
    assert r["ganancia_media"] == pytest.approx(7.5) and r["perdida_media"] == pytest.approx(-30.0)
    assert r["factor_beneficio"] == pytest.approx(15.0 / 30.0)
    solo_ganadoras = resumen([{"eur": 4.0, "direccion": 1}])
    assert solo_ganadoras["perdida_media"] is None and solo_ganadoras["factor_beneficio"] is None
    assert resumen([])["ganancia_media"] is None


def test_el_simulador_avisa_al_decisor_de_cada_operacion_cerrada():
    class Decisor:
        def __init__(self):
            self.cerradas = []

        def __call__(self, p):
            return Orden(1, sl_pips=20, tp_pips=25, lotes=0.1, ppl_eur=10.0) if p.i_h1 == 0 else None

        def cerrada(self, op):
            self.cerradas.append(op)

    h1 = barras([(1.1000, 1.1000, 1.1000, 1.1000), (1.1000, 1.1030, 1.0995, 1.1020), (1.1020,) * 4])
    d = Decisor()
    ops = simular_puntos(puntos_al_cierre(h1), h1, None, d, Costes(PIP, 0.0, 0.0, 0.0))
    assert len(ops) == 1 and d.cerradas == ops
