import asyncio

import numpy as np
import pandas as pd
import pytest

from falsos import ONDAS, ahora_tras, VELAS, PuenteFalso, RepoFalso, pares
from src.application.ciclo import SolicitudCiclo, ciclo, dentro_de_ventana
from src.application.puertos import Posicion
from src.domain.cuenta import ParametrosCuenta


def pedir(n, **cambios):
    precio = float(ONDAS[n - 1])
    base = dict(simbolo="EURUSD", posicion=0, bid=precio, ask=precio + 0.00005, hora_ts=ahora_tras(n))
    return SolicitudCiclo(**{**base, **cambios})


def correr(repo, puente, solicitud, mapa=None, ciclo_id="ciclo-1"):
    return asyncio.run(ciclo(repo, puente, mapa or pares(), VELAS, ciclo_id, solicitud))


def primera_compra(**kw):
    for n in range(60, 160):
        r = correr(RepoFalso(), PuenteFalso(ONDAS[:n], **kw), pedir(n))
        if r.decision == "BUY":
            return n, r
    pytest.fail("ninguna vela de la serie produjo una compra")


def test_una_senal_valida_responde_con_lote_stop_y_objetivo():
    _, r = primera_compra()
    assert r.decision == "BUY" and r.ciclo == "ciclo-1" and r.motivos == []
    assert r.volumen >= 0.01 and r.sl_pips > 0 and r.tp_pips > 0 and 0 < r.sl_precio


def test_el_ciclo_guarda_estado_y_audita_la_decision_con_el_spread():
    n, _ = primera_compra()
    repo = RepoFalso()
    correr(repo, PuenteFalso(ONDAS[:n]), pedir(n))
    assert repo.estado[1] == 1000.0 and repo.estado[2] == 1000.0
    c, evento, datos = repo.auditoria[-1]
    assert (c, evento, datos["decision"], datos["symbol"]) == ("ciclo-1", "ai_predict_cycle", "BUY", "EURUSD")
    assert datos["spread_pips"] == pytest.approx(0.5)


def test_la_vela_en_curso_no_cuenta():
    n, r = primera_compra()
    # El bróker entrega también la vela n+1 (en formación): el resultado es el mismo.
    con_formacion = correr(RepoFalso(), PuenteFalso(ONDAS[:n + 1]), pedir(n))
    assert (con_formacion.decision, con_formacion.sl_pips, con_formacion.volumen) == (r.decision, r.sl_pips, r.volumen)


def test_ventana_incluye_el_cierre_y_excluye_su_final():
    inicio = pd.Timestamp("2026-12-22 15:00")  # la vela 15:00 cierra a las 16:00
    assert dentro_de_ventana(inicio, inicio + pd.Timedelta("60min"), 5)
    assert dentro_de_ventana(inicio, inicio + pd.Timedelta("64min59s"), 5)
    assert not dentro_de_ventana(inicio, inicio + pd.Timedelta("65min"), 5)
    assert not dentro_de_ventana(inicio, inicio + pd.Timedelta("59min59s"), 5)


def test_fuera_de_ventana_no_abre_y_lo_dice():
    n, _ = primera_compra()
    tarde = pedir(n, hora_ts=ahora_tras(n) + 30 * 60)  # 35 min tras el cierre
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n]), tarde)
    assert r.decision == "HOLD" and r.motivos == ["fuera de ventana de entrada: 35 min tras el cierre (máx. 10)"]


def test_fuera_de_ventana_no_consulta_cuenta_ni_posiciones():
    n, _ = primera_compra()
    puente = PuenteFalso(ONDAS[:n])
    correr(RepoFalso(), puente, pedir(n, hora_ts=ahora_tras(n) + 30 * 60))
    assert ("cuenta",) not in puente.llamadas and ("posiciones",) not in puente.llamadas


def test_con_posicion_del_ea_no_se_decide_ni_se_consulta_el_mercado():
    puente = PuenteFalso(ONDAS[:100])
    r = correr(RepoFalso(), puente, pedir(100, posicion=1))
    assert r.decision == "HOLD" and r.motivos == ["posición abierta"] and puente.llamadas == []


@pytest.mark.parametrize("simbolo,motivo", [("XAUUSD", "par no configurado"), ("EURUSD", "par deshabilitado")])
def test_par_desconocido_o_deshabilitado_es_hold(simbolo, motivo):
    mapa = pares(habilitado=False) if simbolo == "EURUSD" else pares()
    puente = PuenteFalso(ONDAS[:100])
    r = correr(RepoFalso(), puente, pedir(100, simbolo=simbolo), mapa)
    assert r.decision == "HOLD" and r.motivos == [motivo] and puente.llamadas == []


def test_sin_senal_es_hold_con_su_motivo():
    plano = np.full(160, 1.1)
    r = correr(RepoFalso(), PuenteFalso(plano), pedir(160, bid=1.1, ask=1.1))
    assert r.decision == "HOLD" and r.motivos == ["sin señal"]


def test_una_posicion_del_par_en_mt5_llena_el_cupo_aunque_el_ea_diga_cero():
    n, _ = primera_compra()
    abierta = [Posicion("EURUSD", 1, 0.1, 1.1, 1.09)]
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n], posiciones=abierta), pedir(n))
    assert r.decision == "HOLD" and any("por par" in m for m in r.motivos)


def test_la_caida_desde_el_maximo_bloquea():
    n, _ = primera_compra()
    cuenta = ParametrosCuenta(0.05, 0.10, 1, 5, 5, 1.0)
    dia = pd.Timestamp(ahora_tras(n), unit="s").date()
    repo = RepoFalso(estado=(dia, 1000.0, 2000.0))
    r = correr(repo, PuenteFalso(ONDAS[:n], equity=1000.0), pedir(n), pares(cuenta))
    assert r.decision == "HOLD" and any("caída" in m for m in r.motivos)


def test_un_dia_nuevo_reinicia_el_equity_de_inicio_y_conserva_el_maximo():
    n, _ = primera_compra()
    ayer = (pd.Timestamp(ahora_tras(n), unit="s") - pd.Timedelta(days=1)).date()
    repo = RepoFalso(estado=(ayer, 900.0, 1500.0))
    correr(repo, PuenteFalso(ONDAS[:n], equity=1000.0), pedir(n))
    assert repo.estado[1] == 1000.0 and repo.estado[2] == 1500.0


def test_el_riesgo_de_otras_posiciones_se_mide_en_euros_y_bloquea_si_llena_el_presupuesto():
    n, _ = primera_compra()
    cuenta = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 0.05)   # presupuesto 50 EUR
    grande = [Posicion("USDCHF", 1, 1.0, 0.9, 0.89)]       # 100 pips con 1 lote: cientos de euros
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n], posiciones=grande), pedir(n), pares(cuenta))
    assert r.decision == "HOLD" and any("riesgo agregado" in m for m in r.motivos)
    pequena = [Posicion("USDCHF", 1, 0.01, 0.9, 0.89)]     # unos 8 EUR
    assert correr(RepoFalso(), PuenteFalso(ONDAS[:n], posiciones=pequena), pedir(n), pares(cuenta)).decision == "BUY"


def test_una_posicion_ajena_sin_stop_cuenta_con_su_riesgo_maximo():
    n, _ = primera_compra()
    sin_stop = [Posicion("XAUUSD", 1, 0.1, 2000.0, 0.0)]
    cuenta = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 0.005)   # presupuesto 5 EUR; el máximo del par es 10 EUR
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n], posiciones=sin_stop), pedir(n), pares(cuenta))
    assert r.decision == "HOLD" and any("riesgo agregado" in m for m in r.motivos)
