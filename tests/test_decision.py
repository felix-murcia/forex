import numpy as np
import pandas as pd

from src.application.decision import Configuracion, Mercado, decidir
from src.domain.cuenta import EstadoCuenta, ParametrosCuenta
from src.domain.filtros import ParametrosFiltros
from src.domain.lateral import ParametrosLateral
from src.domain.riesgo import ParametrosRiesgo, Par
from falsos import ONDAS   # bajada y subida con ondas: hay cruce de DI y máximos por encima del precio

PAR = Par("EURUSD", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
RIESGO = ParametrosRiesgo(3.0, 5.0, 3.0, 0.0, 1000.0, 100.0, 5.0, 0.75, 120, 2)   # topes del SL abiertos
ABIERTO = ParametrosFiltros(hora_desde=0, hora_hasta=24, spread_max_pips=100.0, rsi_max_compra=100.0,
                            rsi_min_venta=0.0, agotamiento_max_atr=100.0, adx_min=0.0)
CUENTA = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 1.0)
LATERAL = ParametrosLateral(14, 24, 1.5, 0.25, 20, 2.0, 0.8, 0.015, 12, 26, 9, 0.0002, 20, 0.5, 5)
SANA = EstadoCuenta(1000.0, 1000.0, 1000.0, 0, 0, 0, 0.0)


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def mercado(cierres, **cambios):
    cerradas = h1(cierres)
    base = dict(velas=cerradas, hora_broker=12, spread_pips=0.5, precio=cierres[-1],
                divisa_por_eur=1.10, estado=SANA)
    return Mercado(**{**base, **cambios})


def config(filtros=ABIERTO):
    return Configuracion(par=PAR, riesgo=RIESGO, filtros=filtros, cuenta=CUENTA, lateral=LATERAL,
                         periodo_wilder=14, ema_periodo=20,
                         gatillo_ventana_velas=1000,   # ventana amplia y sin DI mínimo: estos escenarios
                         gatillo_di_min=0.0)           # prueban la cadena, no el gatillo




def test_sin_gatillo_no_se_decide():
    d = decidir(mercado([1.1, 1.1001]), config())
    assert d.direccion == 0 and d.operacion is None and d.motivos == ["sin señal"]


def test_los_filtros_y_la_cuenta_se_acumulan_como_motivos():
    cerrado = ParametrosFiltros(hora_desde=9, hora_hasta=21, spread_max_pips=0.1, rsi_max_compra=100.0,
                                rsi_min_venta=0.0, agotamiento_max_atr=100.0, adx_min=0.0)
    sin_cupo = EstadoCuenta(1000.0, 1000.0, 1000.0, 1, 1, 0, 0.0)
    d = decidir(mercado(ONDAS, hora_broker=3, spread_pips=1.0, estado=sin_cupo), config(cerrado))
    assert d.operacion is None
    assert any("horario" in m for m in d.motivos)
    assert any("spread" in m for m in d.motivos)
    assert any("por par" in m for m in d.motivos)


def test_la_decision_no_cambia_con_una_sola_serie():
    import hashlib
    filas = []
    for n in range(60, 160):
        d = decidir(mercado(ONDAS[:n]), config())
        op = d.operacion
        filas.append((d.direccion, tuple(d.motivos),
                      None if op is None else (op.ok, op.lotes, round(op.sl_pips, 6), round(op.tp_pips, 6))))
    # huella recalculada el 2026-12-23: gatillo por cruce de DI con DI mínimo (aquí 0) y SL/TP en los niveles
    assert hashlib.sha1(repr(filas).encode()).hexdigest() == "7d6d36edc33ab5bd49cf620e8ba6f28f2c971a64"


def test_la_vela_en_formacion_tambien_da_el_gatillo():
    from dataclasses import replace
    rango = 1.1 + 0.0004 * np.sin(np.arange(80) / 2.0 + 3.5)     # lateral; la vela 80 rompe al alza
    ruptura = np.append(rango, rango[-1] + 0.001)
    corta = replace(config(), gatillo_ventana_velas=3)
    assert decidir(mercado(rango), corta).direccion == 0
    assert decidir(mercado(ruptura), corta).direccion == 1


def rsi_hasta(maximo):
    return ParametrosFiltros(hora_desde=0, hora_hasta=24, spread_max_pips=100.0, rsi_max_compra=maximo,
                             rsi_min_venta=0.0, agotamiento_max_atr=100.0, adx_min=0.0)


def test_el_adx_minimo_sale_de_las_velas_de_operar():
    from dataclasses import replace
    n = next(n for n in range(60, 160) if (d := decidir(mercado(ONDAS[:n]), config())).operacion and d.operacion.ok)
    exigente = replace(ABIERTO, adx_min=0.99)
    d = decidir(mercado(ONDAS[:n]), config(exigente))
    assert d.operacion is None and any("no supera el mínimo 0.99" in m for m in d.motivos)


def test_busca_una_vela_donde_todo_se_cumple_y_prepara_la_operacion():
    abiertas = [decidir(mercado(ONDAS[:n]), config()) for n in range(60, 160)]
    ok = [d for d in abiertas if d.operacion is not None and d.operacion.ok]
    assert ok, "ninguna vela de la serie produjo una operación"
    assert ok[0].direccion != 0 and ok[0].operacion.lotes >= 0.01
