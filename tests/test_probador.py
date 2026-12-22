import pandas as pd
import pytest

from src.application.probador import a_barras, probar
from src.domain.simulador import Orden


def velas(filas, inicio, freq):
    indice = pd.date_range(inicio, periods=len(filas), freq=freq)
    return pd.DataFrame(filas, index=indice, columns=["open", "high", "low", "close"])


def test_a_barras_da_segundos_y_arrays():
    b = a_barras(velas([(1.0, 1.2, 0.9, 1.1), (1.1, 1.3, 1.0, 1.2)], "2024-01-01 00:00", "1h"))
    assert list(b) == ["t", "o", "h", "l", "c"]
    assert b["t"][1] - b["t"][0] == 3600.0 and b["h"][1] == 1.3


def test_probar_resuelve_con_m1_y_ordena_por_tramos():
    h1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4], "2024-01-01 00:00", "1h")
    # primero sube al objetivo (13 pips) y luego baja al stop
    m1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.1000, 1.1030), (1.1030, 1.1030, 1.0970, 1.0970)],
               "2024-01-01 01:00", "1min")
    orden = Orden(1, sl_pips=20, tp_pips=13, lotes=0.1, ppl_eur=10.0)
    r = probar(h1, m1, lambda i, ap: orden if i == 0 else None, pip=0.0001, spread_pips=0.0,
               comision_lote=0.0, calentamiento=0, tolerancia_pips=1e-6, tramos=2)
    assert r["ops"][0]["razon"] == "TP" and r["ops"][0]["resolucion"] == "M1"
    assert r["resumen"]["total"] == pytest.approx(13.0)
    assert [t["n"] for t in r["tramos"]] == [0, 1]


def test_probar_sin_m1_usa_solo_h1():
    h1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4], "2024-01-01 00:00", "1h")
    r = probar(h1, None, lambda i, ap: Orden(1, 20, 13, 0.1, 10.0) if i == 0 else None, pip=0.0001,
               spread_pips=0.0, comision_lote=0.0, calentamiento=0, tolerancia_pips=1e-6, tramos=1)
    assert r["ops"][0]["resolucion"] == "H1"


def test_a_orden_traduce_la_operacion_con_los_bloqueos_del_ea():
    from src.application.probador import a_orden
    from src.domain.riesgo import Operacion
    from src.domain.salidas import ParametrosSalida

    p = ParametrosSalida(12.0, 0.75, 3.3, 0.25, 15.0)
    op = Operacion(True, "", lotes=0.2, sl_pips=20.0, tp_pips=40.0, riesgo_eur=0.0, ganancia_neta_eur=0.0)
    o = a_orden(1, op, ppl_eur=9.0, salida=p, bloqueo_eur=4.0)
    assert (o.direccion, o.sl_pips, o.tp_pips, o.lotes, o.ppl_eur) == (1, 20.0, 40.0, 0.2, 9.0)
    # euros por pip = 0,2 lotes x 9 = 1,8: el bloqueo de 12 EUR llega a 6,67 pips
    assert o.bloqueos[0][0] == pytest.approx(12.0 / 1.8)


def test_adx_h4_no_usa_la_h4_en_formacion():
    from src.application.probador import adx_h4_por_barra

    indice = pd.date_range("2026-01-05 00:00", periods=200, freq="1h")
    c = pd.Series(1.1 + 0.0003 * pd.RangeIndex(200), index=indice)
    h = pd.DataFrame({"open": c, "high": c + 0.0005, "low": c - 0.0005, "close": c})
    serie = adx_h4_por_barra(h, 14)
    assert len(serie) == 200
    # dentro de una misma H4 el valor no cambia: solo cuenta la H4 ya cerrada
    assert serie.iloc[149] == serie.iloc[150] == serie.iloc[151] and serie.iloc[149] == serie.iloc[149]
