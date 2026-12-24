import numpy as np
import pandas as pd

from src.domain.ruptura import ParametrosRuptura, direccion_contra_ruptura, en_ventana

P = ParametrosRuptura(velas=5, horas=(20, 0), entrada_min=60, sl_atr=2.0, tp_atr=2.0)


def h4(cierres, desde="2026-01-05 00:00"):
    indice = pd.date_range(desde, periods=len(cierres), freq="4h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def t(texto):
    return pd.Timestamp(texto)


def test_la_ventana_abre_al_cierre_de_las_velas_de_las_20_y_las_0():
    assert en_ventana(t("2026-01-06 00:00"), P)          # cierra la vela de las 20
    assert en_ventana(t("2026-01-06 04:59"), P)          # cierra la de las 0, 59 minutos después
    assert not en_ventana(t("2026-01-06 05:00"), P)
    assert not en_ventana(t("2026-01-06 08:10"), P)      # cierra la de las 4: no cuenta
    assert not en_ventana(t("2026-01-05 23:59"), P)


def test_sin_horas_nunca_hay_ventana():
    sin = ParametrosRuptura(velas=5, horas=(), entrada_min=60, sl_atr=2.0, tp_atr=2.0)
    assert not en_ventana(t("2026-01-06 00:00"), sin)


# 6 velas planas y la séptima (la de las 0:00 del día 6, que cierra a las 4:00) rompe
PLANO = [1.1] * 6


def test_ruptura_al_alza_vende_y_a_la_baja_compra():
    assert direccion_contra_ruptura(h4(PLANO + [1.102]), t("2026-01-06 04:05"), P) == -1
    assert direccion_contra_ruptura(h4(PLANO + [1.098]), t("2026-01-06 04:05"), P) == 1


def test_sin_ruptura_no_hay_direccion():
    assert direccion_contra_ruptura(h4(PLANO + [1.1003]), t("2026-01-06 04:05"), P) == 0


def test_solo_cuenta_la_primera_vela_que_rompe():
    serie = [1.1] * 5 + [1.102, 1.104]          # la de las 20 ya rompió; la de las 0 sigue arriba
    assert direccion_contra_ruptura(h4(serie), t("2026-01-06 04:05"), P) == 0


def test_la_vela_en_formacion_no_cuenta():
    # la vela de las 4:00 del día 6 está en formación y rompe; la última cerrada (la de las 0) no
    serie = PLANO + [1.1, 1.2]
    assert direccion_contra_ruptura(h4(serie), t("2026-01-06 04:05"), P) == 0


def test_sin_la_vela_que_acaba_de_cerrar_no_hay_dato():
    # falta la vela de las 0:00 del día 6: la última cerrada es la de las 20
    assert direccion_contra_ruptura(h4(PLANO), t("2026-01-06 04:05"), P) is None


def test_sin_velas_suficientes_no_hay_dato():
    assert direccion_contra_ruptura(h4([1.1] * 3 + [1.102], "2026-01-05 12:00"), t("2026-01-06 04:05"), P) is None


def test_igual_con_un_par_jpy():
    serie = np.array(PLANO + [1.102]) * 136.0
    v = h4(serie)
    v["high"], v["low"] = v["close"] + 0.05, v["close"] - 0.05
    assert direccion_contra_ruptura(v, t("2026-01-06 04:05"), P) == -1
