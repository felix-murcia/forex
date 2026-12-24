import asyncio
from datetime import date, datetime, timezone

import pytest

from falsos import ONDAS, AlertasFalsas, PuenteFalso, RepoFalso, pares
from src.application.alertas import Nivel
from src.application.ordenes import Cierre, SolicitudOrden, aprobar_orden, registrar_cierre
from src.application.puertos import Posicion
from src.domain.cuenta import ParametrosCuenta


COMISION = 5.0


def pedir(**cambios):
    base = dict(ciclo="c1", simbolo="EURUSD", tipo="BUY", entrada=1.1, sl=1.09, tp=1.12, volumen=0.2)
    return SolicitudOrden(**{**base, **cambios})


def aprobar(repo, solicitud, mapa=None, posiciones=(), equity=1000.0):
    return asyncio.run(aprobar_orden(repo, PuenteFalso(ONDAS, equity, posiciones), mapa or pares(), solicitud))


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
                precio_entrada=1.1, comision=-0.5, fee=0.0)
    return Cierre(**{**base, **cambios})


def guardar(repo, c, alertas=None):
    return asyncio.run(registrar_cierre(repo, alertas or AlertasFalsas(), COMISION, c))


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
