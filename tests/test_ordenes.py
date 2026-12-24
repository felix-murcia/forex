import asyncio
from datetime import date, datetime, timezone

import pytest

from falsos import ONDAS, AlertasFalsas, PuenteFalso, RepoFalso, pares
from src.application.alertas import Nivel
from src.application.ordenes import (Cierre, DecisionEa, ParametrosCierre, ParametrosOrden, SolicitudOrden, aprobar_orden,
                                     registrar_cierre, registrar_decision_ea)
from src.application.puertos import Cotizacion
from src.domain.cuenta import Posicion
from src.domain.cuenta import ParametrosCuenta


COMISION = 5.0
CIERRE = ParametrosCierre(comision_por_lote_eur=COMISION, pnl_max_frac_equity=0.2,
                          pip_precio={"EURUSD": 0.0001, "USDJPY": 0.01})


def pedir(**cambios):
    base = dict(ciclo="c1", simbolo="EURUSD", tipo="BUY", entrada=1.1, sl=1.09, tp=1.12, volumen=0.2)
    return SolicitudOrden(**{**base, **cambios})


ORDEN = ParametrosOrden(desvio_max_pips=10, duplicada_max_pips=1, edad_max_h=48)


def cotizar(repo, ciclo="c1", bid=1.0999, ask=1.1):
    repo.auditoria.append((ciclo, "ai_predict_cycle", {"symbol": "EURUSD", "bid": bid, "ask": ask, "mt5_time": 1.0}))


def aprobar(repo, solicitud, mapa=None, posiciones=(), equity=1000.0, cotizacion=(1.0999, 1.1)):
    if cotizacion is not None:
        cotizar(repo, solicitud.ciclo, *cotizacion)
    return asyncio.run(aprobar_orden(repo, PuenteFalso(ONDAS, equity, posiciones), mapa or pares(), ORDEN, solicitud))


def test_una_orden_valida_se_aprueba_y_se_registra_pending():
    repo = RepoFalso()
    r = aprobar(repo, pedir())
    assert r.aprobada and r.id_orden == 1 and r.volumen_aprobado == 0.2 and r.motivo == ""
    assert repo.ordenes == [("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.2)]
    assert repo.auditoria[-1][1] == "order_approved"


@pytest.mark.parametrize("cambios,motivo", [
    (dict(tipo="HOLD"), "tipo_invalido"),
    (dict(simbolo="XAUUSD"), "par_no_configurado"),
    (dict(volumen=0), "volumen_invalido"),
    (dict(sl=1.11), "geometria_invalida"),
    (dict(tp=1.09), "geometria_invalida"),
    (dict(tipo="SELL"), "geometria_invalida"),
])
def test_rechazos_con_motivo_y_sin_orden(cambios, motivo):
    repo = RepoFalso()
    r = aprobar(repo, pedir(**cambios))
    assert not r.aprobada and r.motivo == motivo and r.id_orden is None
    assert repo.ordenes == [] and repo.auditoria[-1][1] == "order_rejected"


def test_un_par_deshabilitado_se_rechaza():
    r = aprobar(RepoFalso(), pedir(), pares(habilitado=False))
    assert not r.aprobada and r.motivo == "par_deshabilitado"


def test_un_ciclo_no_puede_abrir_dos_ordenes():
    repo = RepoFalso()
    assert aprobar(repo, pedir()).aprobada
    r = aprobar(repo, pedir())
    assert not r.aprobada and r.motivo == "ciclo_ya_tiene_orden" and len(repo.ordenes) == 1


def test_el_lote_se_recorta_al_maximo_del_par():
    r = aprobar(RepoFalso(), pedir(volumen=0.9))
    assert r.aprobada and r.volumen_aprobado == 0.5


def test_los_limites_de_cuenta_usan_las_posiciones_de_mt5():
    abierta = [Posicion("EURUSD", 1, 0.1, 1.1, 1.09)]
    r = aprobar(RepoFalso(), pedir(), posiciones=abierta)
    assert not r.aprobada and r.motivo.startswith("cuenta:") and "cupo por par" in r.motivo


def test_la_caida_desde_el_maximo_guardado_rechaza_sin_cambiar_el_estado():
    cuenta = ParametrosCuenta(0.05, 0.10, 1, 5, 5, 1.0)
    repo = RepoFalso(estado=(date(2026, 1, 5), 1000.0, 2000.0))
    r = aprobar(repo, pedir(), pares(cuenta))
    assert not r.aprobada and "caída" in r.motivo and repo.estado == (date(2026, 1, 5), 1000.0, 2000.0)


def cierre(**cambios):
    base = dict(simbolo="EURUSD", direccion="BUY", entrada_ts=1000.0, salida_ts=2000.0, pnl=10.0, pnl_pct=1.0,
                motivo_salida="tp", sl_hit=False, tp_hit=True, deal_ticket=5, position_id=6, order_db_id=1,
                precio_entrada=1.1, comision=-0.5, fee=0.0, orden_mt5=None, magic_match=True, magic_apertura=90001)
    return Cierre(**{**base, **cambios})


def guardar(repo, c, alertas=None, equity=1000.0):
    return asyncio.run(registrar_cierre(repo, PuenteFalso(ONDAS[:60], equity), alertas or AlertasFalsas(), CIERRE, c))


def test_un_cierre_que_no_se_guarda_es_una_alerta_critica_y_el_error_sigue():
    repo, alertas = RepoFalso(), AlertasFalsas()
    with pytest.raises(ValueError, match="motivo de salida"):
        guardar(repo, cierre(motivo_salida="raro"), alertas)
    assert repo.cierres == [] and len(alertas.avisos) == 1
    nivel, componente, mensaje = alertas.avisos[0]
    assert (nivel, componente) == (Nivel.CRITICO, "cierres")
    assert "deal 5" in mensaje and "EURUSD" in mensaje and "motivo de salida desconocido: raro" in mensaje


def test_un_cierre_guardado_no_alerta():
    alertas = AlertasFalsas()
    assert guardar(RepoFalso(), cierre(), alertas) == "recorded" and alertas.avisos == []


def test_el_cierre_se_guarda_con_la_comision_simulada_y_cierra_la_orden():
    repo = RepoFalso()
    repo.volumenes[1] = 0.2
    assert guardar(repo, cierre()) == "recorded"
    g = repo.cierres[0]
    assert g["direction"] == "LONG" and g["pnl"] == pytest.approx(10.0 - 0.2 * COMISION)
    assert g["commission"] == pytest.approx(-0.5 - 0.2 * COMISION)
    assert g["entry_time"] == datetime.fromtimestamp(1000, tz=timezone.utc)
    assert repo.cerradas == [1] and repo.auditoria[-1][1] == "trade_filled"


def test_los_cierres_se_guardan_en_la_hora_del_broker_sin_convertir():
    # Convenio heredado de legacy (decisión de Félix, 2026-12-24): trade_outcomes lleva el reloj del bróker en bruto,
    # aunque se conozca el desfase. Lo que manda el EA (TimeCurrent) se guarda tal cual, marcado como UTC.
    repo = RepoFalso(offset=2)
    guardar(repo, cierre(entrada_ts=1_766_577_200.0, salida_ts=1_766_580_800.0))
    g = repo.cierres[0]
    assert g["entry_time"] == datetime.fromtimestamp(1_766_577_200.0, tz=timezone.utc)
    assert g["exit_time"] == datetime.fromtimestamp(1_766_580_800.0, tz=timezone.utc)


def test_un_cierre_repetido_no_se_duplica():
    repo = RepoFalso()
    repo.volumenes[1] = 0.2
    assert guardar(repo, cierre()) == "recorded"
    assert guardar(repo, cierre()) == "duplicate" and len(repo.cierres) == 1


def test_el_reporte_de_apertura_se_ignora():
    repo = RepoFalso()
    assert guardar(repo, cierre(entrada_ts=1000.0, salida_ts=1000.0, pnl=0.0, pnl_pct=0.0)) == "ignored_open_deal"
    assert repo.cierres == []


def test_entrada_y_salida_en_el_mismo_segundo_suma_uno_a_la_salida():
    repo = RepoFalso()
    repo.volumenes[1] = 0.2
    guardar(repo, cierre(entrada_ts=1000.0, salida_ts=1000.0, pnl=3.0))
    assert repo.cierres[0]["exit_time"] == datetime.fromtimestamp(1001, tz=timezone.utc)


@pytest.mark.parametrize("cambios", [dict(salida_ts=500.0), dict(motivo_salida="raro"),
                                     dict(direccion="NADA"), dict(deal_ticket=0)])
def test_un_cierre_invalido_no_se_guarda_y_dice_por_que(cambios):
    repo = RepoFalso()
    with pytest.raises(ValueError):
        guardar(repo, cierre(**cambios))
    assert repo.cierres == []


def test_sin_orden_enlazada_la_comision_simulada_es_cero():
    repo = RepoFalso()
    guardar(repo, cierre(order_db_id=None))
    assert repo.cierres[0]["pnl"] == 10.0 and repo.cerradas == []


def test_el_cierre_enlaza_su_orden_con_el_ticket_y_la_posicion_de_mt5():
    repo = RepoFalso()
    assert guardar(repo, cierre(order_db_id=1, orden_mt5=777, position_id=6)) == "recorded"
    assert repo.confirmadas == [(1, "777", 6)] and repo.cerradas == [1]


def test_un_ticket_o_una_posicion_que_faltan_no_se_rellenan():
    repo = RepoFalso()
    guardar(repo, cierre(orden_mt5=0, position_id=0))
    assert repo.confirmadas == [(1, None, None)]


def test_un_cierre_sin_su_orden_se_guarda_pero_no_toca_ninguna_orden_y_alerta():
    repo, alertas = RepoFalso(), AlertasFalsas()
    assert guardar(repo, cierre(order_db_id=None, orden_mt5=777), alertas) == "recorded"
    assert len(repo.cierres) == 1 and repo.confirmadas == [] and repo.cerradas == []
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.ERROR, "cierres") and "deal 5" in mensaje and "EURUSD" in mensaje


@pytest.mark.parametrize("pnl", [200.01, -200.01])
def test_un_pnl_de_mas_de_la_fraccion_del_equity_va_a_cuarentena(pnl):
    repo, alertas = RepoFalso(), AlertasFalsas()
    assert guardar(repo, cierre(pnl=pnl, orden_mt5=777), alertas, equity=1000.0) == "quarantined"
    assert repo.cierres == [] and repo.confirmadas == [(1, "777", 6)] and repo.cerradas == [1]
    ciclo, evento, datos = repo.auditoria[-1]
    assert (ciclo, evento) == ("5", "trade_quarantined") and datos["pnl"] == pnl and datos["equity"] == 1000.0
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.CRITICO, "cierres") and "cuarentena" in mensaje


def test_un_pnl_justo_en_el_limite_se_guarda():
    repo = RepoFalso()
    assert guardar(repo, cierre(pnl=200.0), equity=1000.0) == "recorded" and len(repo.cierres) == 1


def test_si_la_cuarentena_no_se_puede_escribir_la_peticion_falla_y_el_ea_reintenta():
    class SinAuditoria(RepoFalso):
        async def auditar(self, ciclo, evento, datos):
            raise RuntimeError("base caída")
    repo = SinAuditoria()
    with pytest.raises(RuntimeError):
        guardar(repo, cierre(pnl=500.0))
    assert repo.cierres == [] and repo.cerradas == []


def decision_ea(repo, alertas, accion, ciclo="c1"):
    d = DecisionEa(ciclo, "EURUSD", accion, {"action": accion, "symbol": "EURUSD"})
    asyncio.run(registrar_decision_ea(repo, alertas, d))


@pytest.mark.parametrize("accion", ["error_buy", "error_sell"])
def test_si_el_ea_no_pudo_colocar_la_orden_queda_rechazada_y_se_alerta(accion):
    repo, alertas = RepoFalso(), AlertasFalsas()
    repo.ordenes.append(("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
    decision_ea(repo, alertas, accion)
    assert repo.rechazadas == [1] and repo.auditoria[-1][:2] == ("c1", "ea_decision")
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.ERROR, "ordenes") and "c1" in mensaje and accion in mensaje


@pytest.mark.parametrize("accion", ["buy", "sell", "rejected_by_gate", "hold"])
def test_cualquier_otra_decision_del_ea_solo_se_audita(accion):
    repo, alertas = RepoFalso(), AlertasFalsas()
    repo.ordenes.append(("c1", "EURUSD", "BUY", 1.1, 1.09, 1.12, 0.1))
    decision_ea(repo, alertas, accion)
    assert repo.rechazadas == [] and alertas.avisos == [] and repo.auditoria[-1][1] == "ea_decision"


HORA_COTIZACION = 1_766_577_000.0
SIN_COTIZACION = {"slippage_pips": None, "quote_bid": None, "quote_ask": None, "quote_time": None}


def con_cotizacion(bid, ask):
    repo = RepoFalso()
    repo.cotizaciones[1] = Cotizacion(bid, ask, HORA_COTIZACION)
    return repo


def test_el_deslizamiento_de_una_compra_es_contra_el_ask_de_la_decision():
    repo = con_cotizacion(1.1000, 1.1001)
    guardar(repo, cierre(precio_entrada=1.10013))
    g = repo.cierres[0]
    assert g["slippage_pips"] == pytest.approx(0.3)
    assert (g["quote_bid"], g["quote_ask"]) == (1.1000, 1.1001)
    assert g["quote_time"] == datetime.fromtimestamp(HORA_COTIZACION, tz=timezone.utc)     # reloj del bróker en bruto


def test_el_deslizamiento_de_una_venta_es_contra_el_bid_y_no_tiene_signo():
    repo = con_cotizacion(1.1000, 1.1001)
    guardar(repo, cierre(direccion="SELL", precio_entrada=1.09998))
    assert repo.cierres[0]["slippage_pips"] == pytest.approx(0.2)


def test_par_jpy_el_deslizamiento_va_en_sus_pips():
    repo = con_cotizacion(150.00, 150.01)
    guardar(repo, cierre(simbolo="USDJPY", direccion="SELL", precio_entrada=150.02))
    assert repo.cierres[0]["slippage_pips"] == pytest.approx(2.0)


@pytest.mark.parametrize("cambios", [{}, {"order_db_id": None}])
def test_sin_la_cotizacion_de_la_decision_todo_queda_null_y_no_cero(cambios):
    repo = RepoFalso()                                   # sin cotización guardada (ciclos de antes de esta fase)
    guardar(repo, cierre(**cambios))
    assert {k: repo.cierres[0][k] for k in SIN_COTIZACION} == SIN_COTIZACION


def test_sin_precio_de_entrada_o_sin_pip_del_par_no_hay_deslizamiento_pero_si_cotizacion():
    for cambios in ({"precio_entrada": None}, {"simbolo": "GBPCAD"}):
        repo = con_cotizacion(1.1000, 1.1001)
        guardar(repo, cierre(**cambios))
        g = repo.cierres[0]
        assert g["slippage_pips"] is None and (g["quote_bid"], g["quote_ask"]) == (1.1000, 1.1001)


def test_todo_lo_que_se_guarda_de_un_cierre_lo_acepta_la_tabla():
    # el repositorio falso acepta cualquier campo; el de Postgres solo los de CAMPOS_CIERRE (fallo del 2026-12-24)
    from src.infrastructure.repositorio_postgres import CAMPOS_CIERRE
    repo = con_cotizacion(1.1000, 1.1001)
    guardar(repo, cierre())
    assert set(repo.cierres[0]) <= set(CAMPOS_CIERRE)


def test_una_compra_lejos_del_ask_de_su_ciclo_se_rechaza():
    r = aprobar(RepoFalso(), pedir(entrada=1.1011, sl=1.09, tp=1.12))                 # 11 pips sobre el ask
    assert not r.aprobada and r.motivo.startswith("precio_fuera_de_mercado")
    assert aprobar(RepoFalso(), pedir(entrada=1.1009, sl=1.09, tp=1.12)).aprobada      # 9 pips


def test_una_venta_se_compara_con_el_bid():
    venta = pedir(tipo="SELL", entrada=1.0999, sl=1.11, tp=1.08)
    assert aprobar(RepoFalso(), venta, cotizacion=(1.0999, 1.1050)).aprobada          # el ask, lejos: no cuenta
    assert not aprobar(RepoFalso(), venta, cotizacion=(1.1010, 1.1011)).aprobada


def test_par_jpy_el_desvio_va_en_sus_pips():
    from falsos import configuracion
    from src.application.ciclo import ParCiclo
    from src.domain.riesgo import Par
    jpy = {"USDJPY": ParCiclo(configuracion(Par("USDJPY", 0.01, 100000, 0.01, 0.5, 0.01, 4.0)), "EURJPY", True)}
    venta = pedir(simbolo="USDJPY", tipo="SELL", entrada=150.05, sl=151.0, tp=149.0)
    assert aprobar(RepoFalso(), venta, mapa=jpy, cotizacion=(150.0, 150.01)).motivo != "precio_fuera_de_mercado"
    lejos = pedir(simbolo="USDJPY", tipo="SELL", entrada=150.11, sl=151.0, tp=149.0)
    assert aprobar(RepoFalso(), lejos, mapa=jpy, cotizacion=(150.0, 150.01)).motivo.startswith("precio_fuera_de_mercado")


def test_sin_la_cotizacion_del_ciclo_no_se_aprueba():
    r = aprobar(RepoFalso(), pedir(), cotizacion=None)
    assert (r.aprobada, r.motivo) == (False, "sin dato: cotización del ciclo")


def test_otra_orden_viva_del_par_a_un_pip_o_menos_es_duplicada():
    repo = RepoFalso()
    assert aprobar(repo, pedir(ciclo="c0", entrada=1.1)).aprobada
    r = aprobar(repo, pedir(ciclo="c1", entrada=1.1001))                              # justo 1 pip
    assert (r.aprobada, r.motivo) == (False, "orden_duplicada")
    assert aprobar(repo, pedir(ciclo="c2", entrada=1.10025)).aprobada                 # 2,5 pips


def test_una_orden_ya_cerrada_no_cuenta_como_duplicada():
    repo = RepoFalso()
    assert aprobar(repo, pedir(ciclo="c0")).aprobada
    repo.cerradas.append(1)
    assert aprobar(repo, pedir(ciclo="c1")).aprobada


def manuales(repo):
    return [(ciclo, datos) for ciclo, evento, datos in repo.auditoria if evento == "cierre_manual"]


def test_una_posicion_que_no_abrio_el_ea_se_guarda_y_queda_marcada_como_manual():
    repo = RepoFalso()
    assert guardar(repo, cierre(magic_match=False, magic_apertura=0, order_db_id=None)) == "recorded"
    assert len(repo.cierres) == 1                                               # decisión 3: se registra
    (ciclo, datos), = manuales(repo)
    assert ciclo == "5" and datos["deal_ticket"] == 5 and datos["motivos"] == ["apertura ajena"]
    assert (datos["magic_match"], datos["opening_magic"]) == (False, 0)


def test_una_posicion_del_ea_cerrada_a_mano_tambien_queda_marcada():
    repo = RepoFalso()
    guardar(repo, cierre(motivo_salida="manual", tp_hit=False))
    (_, datos), = manuales(repo)
    assert datos["motivos"] == ["cerrada a mano"] and datos["order_db_id"] == 1


def test_un_cierre_normal_o_sin_magic_informado_no_se_marca():
    for cambios in ({}, {"magic_match": None, "magic_apertura": None}):
        repo = RepoFalso()
        guardar(repo, cierre(**cambios))
        assert manuales(repo) == []


def test_el_reintento_del_ea_no_marca_dos_veces():
    repo = RepoFalso()
    guardar(repo, cierre(magic_match=False))
    assert guardar(repo, cierre(magic_match=False)) == "duplicate"
    assert len(manuales(repo)) == 1
