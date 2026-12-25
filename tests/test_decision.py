import numpy as np
import pandas as pd

from src.application.decision import Configuracion, Mercado, decidir, decidir_ruptura
from src.domain.bloqueo_perdida import BloqueoPerdida
from src.domain.cuenta import EstadoCuenta, ParametrosCuenta
from src.domain.lectura import leer
from src.domain.riesgo import ParametrosRiesgo, Par
from falsos import ABIERTO, LECTURA, filtros
from falsos import ONDAS   # bajada y subida con ondas: hay cruce de DI y máximos por encima del precio

PAR = Par("EURUSD", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
RIESGO = ParametrosRiesgo(3.0, 5.0, 3.0, 0.0, 1000.0, 100.0, 5.0, 0.75, 120, 2, 100.0, 0.0)   # topes del SL, del spread y del ratio TP/SL abiertos
CUENTA = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 1.0)
SANA = EstadoCuenta(1000.0, 1000.0, 1000.0, 0, 0, 0, 0.0)


def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def mercado(cierres, **cambios):
    cerradas = h1(cierres)
    base = dict(velas=cerradas, lectura=leer(cerradas, LECTURA), ahora=pd.Timestamp("2026-01-05 12:00"),
                spread_pips=0.5, precio=cierres[-1], divisa_por_eur=1.10, estado=SANA, ultima_perdida=None)
    return Mercado(**{**base, **cambios})


def config(lista=ABIERTO, bloqueo=None):
    return Configuracion(par=PAR, riesgo=RIESGO, filtros=lista, cuenta=CUENTA, lectura=LECTURA,
                         bloqueo_perdida=bloqueo)




def test_sin_sentido_no_se_decide():
    d = decidir(mercado([1.1, 1.1001]), config())                 # sin calentamiento de los DI
    assert d.direccion == 0 and d.operacion is None and d.motivos == ["sin dirección"]


def test_los_filtros_y_la_cuenta_se_acumulan_como_motivos():
    cerrado = filtros(desde=9, hasta=21, di_separacion_min=1.0)
    sin_cupo = EstadoCuenta(1000.0, 1000.0, 1000.0, 1, 1, 0, 0.0)
    d = decidir(mercado(ONDAS, ahora=pd.Timestamp("2026-01-05 03:00"), estado=sin_cupo), config(cerrado))
    assert d.operacion is None
    assert any("horario" in m for m in d.motivos)
    assert any("separación DI" in m for m in d.motivos)
    assert any("por par" in m for m in d.motivos)


def test_el_spread_se_compara_con_el_sl_de_la_operacion():
    from dataclasses import replace
    estricta = replace(config(), riesgo=replace(RIESGO, spread_max_frac_sl=0.10))
    abiertas = [(n, decidir(mercado(ONDAS[:n]), estricta)) for n in range(60, 160)]
    n, d = next((n, d) for n, d in abiertas if d.operacion is not None and d.operacion.ok)
    sl = d.operacion.sl_pips
    assert decidir(mercado(ONDAS[:n], spread_pips=0.10 * sl - 0.01), estricta).operacion.ok
    assert decidir(mercado(ONDAS[:n], spread_pips=0.10 * sl + 0.01), estricta).motivos == ["spread_caro"]


def test_la_decision_no_cambia_con_una_sola_serie():
    import hashlib
    filas = []
    for n in range(60, 160):
        d = decidir(mercado(ONDAS[:n]), config())
        op = d.operacion
        filas.append((d.direccion, tuple(d.motivos),
                      None if op is None else (op.ok, op.lotes, round(op.sl_pips, 6), round(op.tp_pips, 6))))
    # huella recalculada el 2026-12-23 tras quitar el ADX del lateral (3 de 4 señales)
    assert hashlib.sha1(repr(filas).encode()).hexdigest() == "5269828eb0340c4f7748b4b974cda4ccba600513"


RANGO = 1.1 + 0.0004 * np.sin(np.arange(80) / 2.0 + 3.5)     # lateral; una vela 80 al alza da el cruce de DI
RUPTURA = np.append(RANGO, RANGO[-1] + 0.001)


def test_el_sentido_lo_da_el_di_dominante_de_la_ultima_vela_sin_esperar_a_un_cruce():
    assert decidir(mercado(RANGO), config()).direccion == -1      # −DI domina al final del rango
    assert decidir(mercado(RUPTURA), config()).direccion == 1     # la última vela (la de formación) gira los DI
    subida = 1.1 + 0.0005 * np.arange(100)                         # tendencia sin cruce reciente
    assert decidir(mercado(subida), config()).direccion == 1
    assert decidir(mercado(2.2 - subida), config()).direccion == -1


def test_mercado_ya_no_distingue_velas_cerradas():
    assert "cerradas" not in Mercado.__dataclass_fields__


def test_la_separacion_de_los_di_es_un_filtro():
    exigente = config(filtros(di_separacion_min=1.0))   # los DI nunca se separan tanto
    decisiones = [decidir(mercado(ONDAS[:n]), exigente) for n in range(60, 160)]
    con_sentido = [d for d in decisiones if d.direccion != 0]
    assert con_sentido and all(any("separación DI" in m for m in d.motivos) for d in con_sentido)


def test_busca_una_vela_donde_todo_se_cumple_y_prepara_la_operacion():
    abiertas = [decidir(mercado(ONDAS[:n]), config()) for n in range(60, 160)]
    ok = [d for d in abiertas if d.operacion is not None and d.operacion.ok]
    assert ok, "ninguna vela de la serie produjo una operación"
    assert ok[0].direccion != 0 and ok[0].operacion.lotes >= 0.01


def test_la_caida_de_la_separacion_llega_a_los_motivos_de_la_decision():
    motivos = [m for n in range(60, 160) for m in decidir(mercado(ONDAS[:n]), config(filtros(di_caida_max=0.0))).motivos]
    assert any(m.startswith("separación DI cayendo") for m in motivos)


def test_el_adx_minimo_llega_a_los_motivos_de_la_decision():
    motivos = [m for n in range(60, 160) for m in decidir(mercado(ONDAS[:n]), config(filtros(adx_min=1.0))).motivos]
    assert any(m.startswith("ADX ") for m in motivos)


def test_el_rsi_llega_a_los_motivos_de_la_decision():
    estricto = config(filtros(rsi_max_compra=0.0, rsi_min_venta=1.0))
    motivos = [m for n in range(60, 160) for m in decidir(mercado(ONDAS[:n]), estricto).motivos]
    assert any(m.startswith("RSI ") for m in motivos)


def test_decidir_no_calcula_usa_la_lectura_del_mercado():
    from dataclasses import replace
    m = mercado(ONDAS[:120])
    al_reves = replace(m.lectura, mas_di=m.lectura.menos_di, menos_di=m.lectura.mas_di)
    d, girada = decidir(m, config()), decidir(replace(m, lectura=al_reves), config())
    assert d.direccion != 0 and girada.direccion == -d.direccion


def test_la_decision_lleva_el_atr_de_la_lectura():
    m = mercado(ONDAS[:120])
    assert decidir(m, config()).atr == m.lectura.atr
    assert decidir(mercado(ONDAS[:10]), config()).atr is None             # sin calentamiento: sin dirección ni ATR


def test_la_ruptura_toma_el_atr_de_su_lectura_y_sin_el_no_abre():
    from dataclasses import replace
    from src.domain.ruptura import ParametrosRuptura
    r = ParametrosRuptura(velas=2, horas=(0,), entrada_min=1, sl_atr=1.0, tp_atr=1.0)
    m = mercado(ONDAS[:120])
    assert decidir_ruptura(m, 1, config(), r).atr == m.lectura.atr
    sin_atr = replace(m, lectura=replace(m.lectura, atr=None))
    assert decidir_ruptura(sin_atr, 1, config(), r).motivos == ["sin dato: ATR H4"]


BLOQUEO = BloqueoPerdida(2, pd.Timedelta("1h"))
RECIENTE = pd.Timestamp("2026-01-05 11:40")     # vela de las 11: bloquea hasta las 14:00


def primera_que_abre():
    for n in range(60, 160):
        op = decidir(mercado(ONDAS[:n]), config()).operacion
        if op is not None and op.ok:
            return n
    raise AssertionError("ninguna serie abre")


def test_tras_una_perdida_reciente_no_se_abre_y_se_dice_por_que():
    n = primera_que_abre()
    d = decidir(mercado(ONDAS[:n], ultima_perdida=RECIENTE), config(bloqueo=BLOQUEO))
    assert d.operacion is None and any(m.startswith("pérdida reciente") for m in d.motivos)


def test_una_perdida_antigua_o_el_bloqueo_apagado_no_cambian_la_decision():
    n = primera_que_abre()
    antigua = pd.Timestamp("2026-01-05 08:59")
    assert decidir(mercado(ONDAS[:n], ultima_perdida=antigua), config(bloqueo=BLOQUEO)).operacion.ok
    assert decidir(mercado(ONDAS[:n], ultima_perdida=RECIENTE), config()).operacion.ok


def test_la_perdida_reciente_tambien_bloquea_la_ruptura():
    from src.domain.ruptura import ParametrosRuptura
    r = ParametrosRuptura(velas=2, horas=(0,), entrada_min=1, sl_atr=1.0, tp_atr=1.0)
    d = decidir_ruptura(mercado(ONDAS[:120], ultima_perdida=RECIENTE), 1, config(bloqueo=BLOQUEO), r)
    assert d.operacion is None and any(m.startswith("pérdida reciente") for m in d.motivos)
