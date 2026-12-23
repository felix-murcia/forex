import asyncio

import numpy as np
import pandas as pd
import pytest

from falsos import ONDAS, ahora_tras, VELAS, PuenteFalso, RepoFalso, pares
from src.application.ciclo import ParametrosCiclo, SolicitudCiclo, ciclo
from src.domain.temporalidad import TEMPORALIDADES
from src.application.puertos import Posicion
from src.domain.cuenta import ParametrosCuenta


def pedir(n, **cambios):
    precio = float(ONDAS[n - 1])
    base = dict(simbolo="EURUSD", posicion=0, bid=precio, ask=precio + 0.00005, hora_ts=ahora_tras(n))
    return SolicitudCiclo(**{**base, **cambios})


def correr(repo, puente, solicitud, mapa=None, ciclo_id="ciclo-1", params=VELAS):
    return asyncio.run(ciclo(repo, puente, mapa or pares(), params, ciclo_id, solicitud))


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


def test_la_vela_en_formacion_cuenta():
    n, r = primera_compra()
    assert r.decision == "BUY"
    # el bróker entrega también la vela n, en formación, que se ha disparado
    salto = float(ONDAS[n - 1] + 0.5)
    con_salto = np.append(ONDAS[:n], salto)
    r = correr(RepoFalso(), PuenteFalso(con_salto), pedir(n, bid=salto, ask=salto + 0.00005))
    # el precio supera todos los máximos de oscilación: ya no hay nivel para el objetivo
    assert r.decision == "HOLD" and r.motivos == ["sin_nivel_objetivo"]


def test_decide_a_cualquier_minuto_de_la_vela():
    n, _ = primera_compra()
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n]), pedir(n, hora_ts=ahora_tras(n) + 40 * 60))
    assert r.decision == "BUY"


def test_si_la_ultima_vela_ya_esta_cerrada_decide_con_las_cerradas():
    n, r = primera_compra()
    tarde = correr(RepoFalso(), PuenteFalso(ONDAS[:n]), pedir(n, hora_ts=ahora_tras(n) + 3 * 3600))
    assert (tarde.decision, tarde.sl_pips, tarde.volumen) == (r.decision, r.sl_pips, r.volumen)


def test_un_cruce_que_solo_esta_en_la_vela_en_formacion_no_es_gatillo():
    from dataclasses import replace
    from falsos import configuracion
    from src.application.ciclo import ParCiclo
    rango = 1.1 + 0.0004 * np.sin(np.arange(80) / 2.0 + 3.5)
    ruptura = np.append(rango, rango[-1] + 0.001)                    # la vela 80 da el cruce de DI al alza
    mapa = {"EURUSD": ParCiclo(replace(configuracion(), gatillo_ventana_velas=3), "EURUSD", True)}
    precio = float(ruptura[-1])

    def pedir_en(segundo):
        return SolicitudCiclo("EURUSD", 0, precio, precio + 0.00005, segundo)
    en_formacion = correr(RepoFalso(), PuenteFalso(ruptura), pedir_en(ahora_tras(80)), mapa)
    assert en_formacion.motivos == ["sin señal"]
    cerrada = correr(RepoFalso(), PuenteFalso(ruptura), pedir_en(ahora_tras(81)), mapa)
    assert cerrada.motivos != ["sin señal"]


H4 = ParametrosCiclo(TEMPORALIDADES["H4"], 500)
CIERRES_H4 = np.repeat(ONDAS, 4)


def test_en_h4_decide_con_velas_h4():
    puente = PuenteFalso(CIERRES_H4[:4 * 100])
    precio = float(CIERRES_H4[4 * 100 - 1])
    correr(RepoFalso(), puente, SolicitudCiclo("EURUSD", 0, precio, precio + 0.00005, ahora_tras(4 * 100)), params=H4)
    velas = [ll[2] for ll in puente.llamadas if ll[0] == "velas" and ll[1] == "EURUSD"]
    assert velas[0] == "H4" and "D1" not in velas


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
