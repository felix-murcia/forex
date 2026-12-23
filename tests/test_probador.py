import numpy as np
import pandas as pd
import pytest

from src.application.probador import a_barras, probar_puntos
from src.domain.simulador import Orden, Punto, puntos_h1
from src.domain.temporalidad import TEMPORALIDADES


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
    r = probar_puntos(h1, m1, puntos_h1(a_barras(h1), 0), lambda p: orden if p.i_h1 == 0 else None, pip=0.0001,
                      spread_pips=0.0, comision_lote=0.0, tolerancia_pips=1e-6, tramos=2)
    assert r["ops"][0]["razon"] == "TP" and r["ops"][0]["resolucion"] == "M1"
    assert r["resumen"]["total"] == pytest.approx(13.0)
    assert [t["n"] for t in r["tramos"]] == [0, 1]


def test_probar_sin_m1_usa_solo_h1():
    h1 = velas([(1.1000,) * 4, (1.1000, 1.1030, 1.0970, 1.1000), (1.1000,) * 4], "2024-01-01 00:00", "1h")
    r = probar_puntos(h1, None, puntos_h1(a_barras(h1), 0), lambda p: Orden(1, 20, 13, 0.1, 10.0) if p.i_h1 == 0
                      else None, pip=0.0001, spread_pips=0.0, comision_lote=0.0, tolerancia_pips=1e-6, tramos=1)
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
H1, H4 = TEMPORALIDADES["H1"], TEMPORALIDADES["H4"]
SALIDA_ARGS = (12.0, 0.75, 3.3, 0.25, 15.0)


def mundo(regla="1h", base=None):
    """M1 interpoladas entre los cierres de ONDAS (uno por vela de `regla`) y las velas hechas con ellas."""
    from falsos import ONDAS
    cierres = ONDAS if base is None else base
    por_vela = int(pd.Timedelta(regla) / pd.Timedelta("1min"))
    minutos = pd.date_range("2026-01-05 00:00", periods=len(cierres) * por_vela, freq="1min")
    c = np.interp(np.arange(len(minutos)) / por_vela, np.arange(len(cierres)), cierres)
    m1 = pd.DataFrame({"open": c, "high": c + 0.00005, "low": c - 0.00005, "close": c}, index=minutos)
    v = m1.resample(regla).agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    return v, m1


def decisor(v, m1, cambio=1.10, adx=0.5, conf=None, spread=0.5, temporalidad=H1):
    from dataclasses import replace
    from falsos import configuracion
    from src.application.probador import DecisorHistorico
    from src.domain.salidas import ParametrosSalida
    conf = conf or replace(configuracion(), filtros=rsi_hasta(0.9))
    return DecisorHistorico(v, pd.Series(adx, index=v.index), pd.Series(cambio, index=v.index), conf,
                            ParametrosSalida(*SALIDA_ARGS), n_velas=VENTANA, temporalidad=temporalidad,
                            spread_pips=spread, equity_eur=1000.0, m1=m1)


def rsi_hasta(maximo):
    from falsos import ABIERTO
    from dataclasses import replace
    return replace(ABIERTO, rsi_max_compra=maximo)


def punto(v, i, minuto, m1):
    """Punto `minuto` minutos después de abrir la vela i + 1."""
    t = v.index[i + 1] + pd.Timedelta(minutes=minuto)
    segundos = float(t.timestamp())
    apertura = float(v["open"].iloc[i + 1] if minuto == 0 else m1.loc[t, "open"])
    return Punto(segundos, segundos, apertura, i)


def primera_orden(d, v, m1, minuto=15, filtro=lambda i: True):
    for i in range(VENTANA - 1, len(v) - 1):
        if not filtro(i):
            continue
        orden = d(punto(v, i, minuto, m1))
        if orden is not None:
            return i, orden
    pytest.fail("ningún punto de la serie produjo una orden")


def test_el_decisor_decide_con_las_ultimas_n_velas_y_la_vela_en_formacion():
    from dataclasses import replace
    from falsos import configuracion
    from src.application.decision import Mercado, decidir
    from src.application.probador import a_orden
    from src.domain.cuenta import EstadoCuenta
    from src.domain.riesgo import valor_pip_eur
    from src.domain.salidas import ParametrosSalida
    from src.domain.vela_parcial import con_vela_en_formacion
    v, m1 = mundo()
    i, orden = primera_orden(decisor(v, m1), v, m1)
    p = punto(v, i, 15, m1)
    t = pd.Timestamp(p.t_decision, unit="s")
    velas = con_vela_en_formacion(v.iloc[i - VENTANA + 1:i + 1], m1, t, H1.duracion, p.precio_apertura).iloc[-VENTANA:]
    conf = replace(configuracion(), filtros=rsi_hasta(0.9))
    precio = p.precio_apertura + (0.5 * conf.par.pip_size if orden.direccion == 1 else 0.0)
    m = Mercado(velas, 0.5, t.hour, 0.5, precio, 1.10, EstadoCuenta(1000.0, 1000.0, 1000.0, 0, 0, 0, 0.0))
    d = decidir(m, conf)
    assert len(velas) == VENTANA and velas.index[-1] == v.index[i + 1]
    assert orden == a_orden(d.direccion, d.operacion, ppl_eur=valor_pip_eur(conf.par, 1.10),
                            salida=ParametrosSalida(*SALIDA_ARGS), bloqueo_eur=conf.par.bloqueo_min_eur)


def test_el_decisor_entra_con_el_spread_en_compra_y_a_bid_en_venta():
    v, m1 = mundo()
    i, orden = primera_orden(decisor(v, m1), v, m1)
    assert decisor(v, m1, spread=40.0)(punto(v, i, 15, m1)) != orden


def test_la_hora_del_broker_es_la_del_punto():
    from dataclasses import replace
    from falsos import configuracion
    v, m1 = mundo("4h")
    # vela H4 que empieza a las 12:00; el punto es a las 14:30
    abre_14 = replace(configuracion(), filtros=replace(rsi_hasta(0.9), hora_desde=14, hora_hasta=15))
    abre_13 = replace(configuracion(), filtros=replace(rsi_hasta(0.9), hora_desde=13, hora_hasta=14))
    a_las_12 = lambda i: v.index[i + 1].hour == 12
    i, _ = primera_orden(decisor(v, m1, conf=abre_14, temporalidad=H4), v, m1, minuto=150, filtro=a_las_12)
    assert decisor(v, m1, conf=abre_13, temporalidad=H4)(punto(v, i, 150, m1)) is None


def test_sin_tipo_eur_en_la_vela_no_abre_y_se_cuenta():
    v, m1 = mundo()
    i, _ = primera_orden(decisor(v, m1), v, m1)
    sin_cambio = decisor(v, m1, cambio=float("nan"))
    assert sin_cambio(punto(v, i, 15, m1)) is None and sin_cambio.sin_dato["tipo_eur"] == 1


def test_sin_adx_superior_no_abre_porque_lateral_no_se_puede_decidir():
    v, m1 = mundo()
    i, _ = primera_orden(decisor(v, m1), v, m1)
    assert decisor(v, m1, adx=float("nan"))(punto(v, i, 15, m1)) is None


def test_el_decisor_no_acepta_velas_anteriores_a_su_ventana():
    v, m1 = mundo()
    with pytest.raises(ValueError, match="ventana"):
        decisor(v, m1)(punto(v, VENTANA - 2, 15, m1))


def test_un_salto_dentro_de_la_vela_cambia_la_decision():
    v, m1 = mundo()
    i, orden = primera_orden(decisor(v, m1), v, m1, minuto=0)
    vela = (m1.index >= v.index[i + 1]) & (m1.index < v.index[i + 1] + pd.Timedelta(hours=1))
    saltado = m1.copy()
    saltado.loc[vela, ["open", "high", "low", "close"]] += 0.5
    assert decisor(v, saltado)(punto(v, i, 0, saltado)) == orden  # en :00 la vela recién abierta no ve el salto
    assert decisor(v, saltado)(punto(v, i, 15, saltado)) is None


def test_sin_m1_en_la_vela_no_abre_y_lo_cuenta():
    v, m1 = mundo()
    i, _ = primera_orden(decisor(v, m1), v, m1)
    hueco = m1.drop(m1.index[(m1.index >= v.index[i + 1]) & (m1.index < v.index[i + 1] + pd.Timedelta(minutes=15))])
    d = decisor(v, hueco)
    assert d(punto(v, i, 15, m1)) is None and d.sin_dato["vela_parcial"] == 1


def test_decisor_en_par_jpy():
    from dataclasses import replace
    from falsos import ONDAS, configuracion
    from src.domain.riesgo import Par
    jpy = replace(configuracion(Par("USDJPY", 0.01, 100000, 0.01, 0.5, 0.01, 4.0)), filtros=rsi_hasta(0.9))
    v, m1 = mundo(base=ONDAS * 136.0)
    _, orden = primera_orden(decisor(v, m1, cambio=160.0, conf=jpy), v, m1)
    assert 5 <= orden.sl_pips <= 500


def h1_con_ondas(horas=600):
    indice = pd.date_range("2026-01-05 00:00", periods=horas, freq="1h")
    c = pd.Series(1.1 + 0.0003 * np.arange(horas) + 0.003 * np.sin(np.arange(horas) / 5), index=indice)
    return pd.DataFrame({"open": c, "high": c + 0.0005, "low": c - 0.0005, "close": c})


def adx_por_bloque(velas, regla):
    """ADX de cada bloque de `regla`, indexado por la hora en que el bloque empieza."""
    from src.domain.indicadores import adx
    b = velas.resample(regla).agg({"high": "max", "low": "min", "close": "last"}).dropna()
    return pd.Series(adx(b["high"], b["low"], b["close"], 14), index=b.index)


def test_adx_superior_h1_no_usa_la_h4_en_formacion():
    from src.application.probador import adx_superior_por_barra
    h1 = h1_con_ondas()
    serie, bloques = adx_superior_por_barra(h1, 14, H1), adx_por_bloque(h1, "4h")
    assert len(serie) == len(h1)
    # la vela de las 06:00 cierra a las 07:00: la H4 de las 04:00 aún se está formando
    assert serie[pd.Timestamp("2026-01-12 06:00")] == bloques[pd.Timestamp("2026-01-12 00:00")]
    assert serie[pd.Timestamp("2026-01-12 04:00")] == serie[pd.Timestamp("2026-01-12 06:00")]


def test_adx_superior_h1_cuenta_la_h4_que_cierra_justo_con_la_vela():
    from src.application.probador import adx_superior_por_barra
    h1 = h1_con_ondas()
    serie, bloques = adx_superior_por_barra(h1, 14, H1), adx_por_bloque(h1, "4h")
    assert serie[pd.Timestamp("2026-01-12 07:00")] == bloques[pd.Timestamp("2026-01-12 04:00")]
    assert serie[pd.Timestamp("2026-01-12 07:00")] != serie[pd.Timestamp("2026-01-12 06:00")]


def test_adx_superior_h4_es_el_de_d1_cerrado():
    from src.application.probador import adx_superior_por_barra
    h4 = h1_con_ondas(24 * 60).resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    serie, dias = adx_superior_por_barra(h4, 14, H4), adx_por_bloque(h4, "1D")
    # la H4 de las 16:00 cierra a las 20:00: el día aún se forma; la de las 20:00 cierra con él
    assert serie[pd.Timestamp("2026-02-20 16:00")] == dias[pd.Timestamp("2026-02-19 00:00")]
    assert serie[pd.Timestamp("2026-02-20 20:00")] == dias[pd.Timestamp("2026-02-20 00:00")]
