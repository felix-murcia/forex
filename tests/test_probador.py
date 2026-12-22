import numpy as np
import pandas as pd
import pytest

from src.application.probador import a_barras, probar
from src.domain.simulador import Orden, Punto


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


VENTANA = 100


def serie_h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"open": c.shift(1).fillna(c.iloc[0]), "high": c + 0.0005, "low": c - 0.0005, "close": c})


def decisor(h1, cambio=1.10, adx=0.5, conf=None, equity=1000.0):
    from falsos import ONDAS  # noqa: F401  (tests/ está en el path)
    from src.application.probador import DecisorHistorico
    from src.domain.salidas import ParametrosSalida
    from falsos import configuracion

    return DecisorHistorico(h1, pd.Series(adx, index=h1.index), pd.Series(cambio, index=h1.index),
                            conf or configuracion(), ParametrosSalida(12.0, 0.75, 3.3, 0.25, 15.0),
                            velas_h1=VENTANA, spread_pips=0.5, equity_eur=equity)


def primera_orden(d, h1):
    for i in range(VENTANA - 1, len(h1) - 1):
        o = d(i, float(h1["open"].iloc[i + 1]))
        if o is not None:
            return i, o
    pytest.fail("ninguna vela de la serie produjo una orden")


def test_el_decisor_usa_solo_las_ultimas_velas_h1_de_la_operativa():
    from falsos import ONDAS
    h1 = serie_h1(ONDAS)
    i, orden = primera_orden(decisor(h1), h1)
    recortado = h1.iloc[i - VENTANA + 1:]  # lo que vería la operativa con velas_h1 = VENTANA
    mismo = decisor(recortado)(VENTANA - 1, float(recortado["open"].iloc[VENTANA]))
    assert mismo == orden and orden.direccion in (1, -1) and orden.lotes >= 0.01


def test_el_decisor_entra_con_el_spread_en_compra_y_a_bid_en_venta():
    from falsos import ONDAS
    h1 = serie_h1(ONDAS)
    i, orden = primera_orden(decisor(h1), h1)
    # la misma señal con spread mayor mueve el precio de entrada y, con él, el stop/lote: la orden cambia
    from src.application.probador import DecisorHistorico
    from src.domain.salidas import ParametrosSalida
    from falsos import configuracion
    ancho = DecisorHistorico(h1, pd.Series(0.5, index=h1.index), pd.Series(1.10, index=h1.index), configuracion(),
                             ParametrosSalida(12.0, 0.75, 3.3, 0.25, 15.0), velas_h1=VENTANA, spread_pips=40.0,
                             equity_eur=1000.0)
    assert ancho(i, float(h1["open"].iloc[i + 1])) != orden


def test_la_hora_es_la_de_la_vela_donde_se_entra():
    from dataclasses import replace
    from falsos import ONDAS, ABIERTO, configuracion
    h1 = serie_h1(ONDAS)
    i, _ = primera_orden(decisor(h1), h1)
    hora = h1.index[i + 1].hour
    cerrada = replace(configuracion(), filtros=replace(ABIERTO, hora_desde=0, hora_hasta=hora))  # excluye `hora`
    assert decisor(h1, conf=cerrada)(i, float(h1["open"].iloc[i + 1])) is None


def test_sin_tipo_eur_en_la_vela_no_abre_y_se_cuenta():
    from falsos import ONDAS
    h1 = serie_h1(ONDAS)
    i, _ = primera_orden(decisor(h1), h1)
    sin_cambio = decisor(h1, cambio=float("nan"))
    assert sin_cambio(i, float(h1["open"].iloc[i + 1])) is None
    assert sin_cambio.sin_dato["tipo_eur"] == 1


def test_sin_adx_h4_no_abre_porque_lateral_no_se_puede_decidir():
    from falsos import ONDAS
    h1 = serie_h1(ONDAS)
    i, _ = primera_orden(decisor(h1), h1)
    assert decisor(h1, adx=float("nan"))(i, float(h1["open"].iloc[i + 1])) is None


def test_el_decisor_no_acepta_velas_anteriores_a_su_ventana():
    from falsos import ONDAS
    h1 = serie_h1(ONDAS)
    with pytest.raises(ValueError, match="ventana"):
        decisor(h1)(VENTANA - 2, 1.1)


def mundo_intra():
    """M1 de 160 horas y la H1 hecha con ellas. Devuelve (h1, m1)."""
    from falsos import ONDAS
    minutos = pd.date_range("2026-01-05 00:00", periods=len(ONDAS) * 60, freq="1min")
    c = np.interp(np.arange(len(minutos)) / 60, np.arange(len(ONDAS)), ONDAS)
    m1 = pd.DataFrame({"open": c, "high": c + 0.00005, "low": c - 0.00005, "close": c}, index=minutos)
    h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    return h1, m1


def decisor_intra(h1, m1, variante):
    from dataclasses import replace
    from falsos import configuracion
    from src.application.probador import DecisorHistorico
    from src.domain.salidas import ParametrosSalida
    conf = replace(configuracion(), filtros=rsi_hasta(0.9))
    return DecisorHistorico(h1, pd.Series(0.5, index=h1.index), pd.Series(1.10, index=h1.index), conf,
                            ParametrosSalida(12.0, 0.75, 3.3, 0.25, 15.0), velas_h1=VENTANA, spread_pips=0.5,
                            equity_eur=1000.0, variante=variante, m1=m1)


def rsi_hasta(maximo):
    from falsos import ABIERTO
    from dataclasses import replace
    return replace(ABIERTO, rsi_max_compra=maximo)


def punto_h1(h1, i, minuto, m1):
    """Punto dentro de la hora i + 1: en el minuto :00 se decide al cierre y se entra en la apertura H1."""
    t = h1.index[i + 1] + pd.Timedelta(minutes=minuto)
    segundos = float(t.timestamp())
    apertura = float(h1["open"].iloc[i + 1] if minuto == 0 else m1.loc[t, "open"])
    return Punto(segundos, segundos, apertura, i)


def con_orden_en_a(h1, m1):
    a = decisor_intra(h1, m1, "A")
    for i in range(VENTANA - 1, len(h1) - 1):
        orden = a(i, float(h1["open"].iloc[i + 1]))
        if orden is not None:
            return i, orden
    pytest.fail("ninguna vela de la serie produjo una orden")


def test_una_variante_desconocida_o_sin_m1_no_se_construye():
    h1, m1 = mundo_intra()
    with pytest.raises(ValueError, match="variante"):
        decisor_intra(h1, m1, "D")
    with pytest.raises(ValueError, match="M1"):
        decisor_intra(h1, None, "B")


def test_en_el_minuto_cero_b_y_c_deciden_como_a():
    h1, m1 = mundo_intra()
    i, orden = con_orden_en_a(h1, m1)
    p = punto_h1(h1, i, 0, m1)
    assert decisor_intra(h1, m1, "B").en_punto(p) == orden == decisor_intra(h1, m1, "C").en_punto(p)


def test_un_salto_dentro_de_la_hora_lo_ven_b_y_c_y_no_a():
    h1, m1 = mundo_intra()
    i, orden = con_orden_en_a(h1, m1)
    hora = m1.index[(m1.index >= h1.index[i + 1]) & (m1.index < h1.index[i + 1] + pd.Timedelta(hours=1))]
    saltado = m1.copy()
    saltado.loc[hora, ["open", "high", "low", "close"]] += 0.5  # la vela en formación se dispara desde :00
    p = punto_h1(h1, i, 15, saltado)
    assert decisor_intra(h1, saltado, "A")(i, float(h1["open"].iloc[i + 1])) == orden  # A ignora la hora en curso
    assert decisor_intra(h1, saltado, "B").en_punto(p) is None
    assert decisor_intra(h1, saltado, "C").en_punto(p) is None


def test_sin_m1_en_la_hora_b_y_c_no_abren_y_lo_cuentan():
    h1, m1 = mundo_intra()
    i, _ = con_orden_en_a(h1, m1)
    hueco = m1.drop(m1.index[(m1.index >= h1.index[i + 1]) & (m1.index < h1.index[i + 1] + pd.Timedelta(minutes=15))])
    p = punto_h1(h1, i, 15, m1)
    for variante in ("B", "C"):
        d = decisor_intra(h1, hueco, variante)
        assert d.en_punto(p) is None and d.sin_dato["vela_parcial"] == 1


def test_probar_puntos_con_puntos_h1_da_lo_mismo_que_probar():
    from src.application.probador import probar_puntos
    from src.domain.simulador import puntos_h1
    h1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4], "2024-01-01 00:00", "1h")
    m1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.1000, 1.1030), (1.1030, 1.1030, 1.0970, 1.0970)],
               "2024-01-01 01:00", "1min")
    orden = Orden(1, sl_pips=20, tp_pips=13, lotes=0.1, ppl_eur=10.0)
    args = dict(pip=0.0001, spread_pips=0.0, comision_lote=0.0, tolerancia_pips=1e-6, tramos=2)
    a = probar(h1, m1, lambda i, ap: orden if i == 0 else None, calentamiento=0, **args)
    b = probar_puntos(h1, m1, puntos_h1(a_barras(h1), 0), lambda p: orden if p.i_h1 == 0 else None, **args)
    assert a["resumen"] == b["resumen"] and a["tramos"] == b["tramos"]


def h1_con_ondas(horas=300):
    indice = pd.date_range("2026-01-05 00:00", periods=horas, freq="1h")
    c = pd.Series(1.1 + 0.0003 * np.arange(horas) + 0.003 * np.sin(np.arange(horas) / 5), index=indice)
    return pd.DataFrame({"open": c, "high": c + 0.0005, "low": c - 0.0005, "close": c})


def adx_por_bloque(h1):
    """ADX de cada bloque H4, indexado por la hora en que el bloque empieza."""
    from src.domain.indicadores import adx
    h4 = h1.resample("4h").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    return pd.Series(adx(h4["high"], h4["low"], h4["close"], 14), index=h4.index)


def test_adx_h4_no_usa_la_h4_en_formacion():
    from src.application.probador import adx_h4_por_barra
    h1 = h1_con_ondas()
    serie, bloques = adx_h4_por_barra(h1, 14), adx_por_bloque(h1)
    assert len(serie) == len(h1)
    # la vela de las 06:00 cierra a las 07:00: la H4 de las 04:00 aún se está formando
    assert serie[pd.Timestamp("2026-01-12 06:00")] == bloques[pd.Timestamp("2026-01-12 00:00")]
    assert serie[pd.Timestamp("2026-01-12 04:00")] == serie[pd.Timestamp("2026-01-12 06:00")]


def test_adx_h4_cuenta_la_h4_que_cierra_justo_con_la_vela():
    from src.application.probador import adx_h4_por_barra
    h1 = h1_con_ondas()
    serie, bloques = adx_h4_por_barra(h1, 14), adx_por_bloque(h1)
    # la vela de las 07:00 cierra a las 08:00, a la vez que la H4 de las 04:00: la operativa ya la cuenta
    assert serie[pd.Timestamp("2026-01-12 07:00")] == bloques[pd.Timestamp("2026-01-12 04:00")]
    assert serie[pd.Timestamp("2026-01-12 07:00")] != serie[pd.Timestamp("2026-01-12 06:00")]
