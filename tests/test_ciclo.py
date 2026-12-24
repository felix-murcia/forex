import asyncio

import numpy as np
import pandas as pd
import pytest

from falsos import sin_noticias, ONDAS, SIN_RUPTURA, ahora_tras, agrupar, h1, VELAS, PuenteFalso, RepoFalso, pares
from src.application.ciclo import Ciclo, ParametrosCiclo, SolicitudCiclo
from src.domain.temporalidad import TEMPORALIDADES
from src.domain.cuenta import Posicion
from src.domain.cuenta import ParametrosCuenta
from src.domain.indicadores import atr
from src.domain.ruptura import ParametrosRuptura


def pedir(n, **cambios):
    precio = float(ONDAS[n - 1])
    base = dict(simbolo="EURUSD", posicion=0, bid=precio, ask=precio + 0.00005, hora_ts=ahora_tras(n))
    return SolicitudCiclo(**{**base, **cambios})


def correr(repo, puente, solicitud, mapa=None, ciclo_id="ciclo-1", params=VELAS, noticias=sin_noticias):
    return asyncio.run(Ciclo(repo, puente, noticias, mapa or pares(), params)(ciclo_id, solicitud))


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
    s = pedir(n)
    assert (datos["bid"], datos["ask"], datos["mt5_time"]) == (s.bid, s.ask, s.hora_ts)   # para el deslizamiento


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


def test_cada_consulta_decide_aunque_no_haya_cruce_reciente():
    subida = 1.1 + 0.0005 * np.arange(160)                         # +DI domina desde hace muchas velas
    precio = float(subida[-1])
    r = correr(RepoFalso(), PuenteFalso(subida), SolicitudCiclo("EURUSD", 0, precio, precio + 0.00005, ahora_tras(160)))
    assert "sin dirección" not in r.motivos and r.motivos


H4 = ParametrosCiclo(TEMPORALIDADES["H4"], 500, 200, SIN_RUPTURA)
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


def test_sin_sentido_es_hold_con_su_motivo():
    plano = np.full(160, 1.1)                                       # +DI = −DI
    r = correr(RepoFalso(), PuenteFalso(plano), pedir(160, bid=1.1, ask=1.1))
    assert r.decision == "HOLD" and r.motivos == ["sin dirección"]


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


RUPTURA = ParametrosRuptura(velas=55, horas=(20, 0), entrada_min=60, sl_atr=2.0, tp_atr=2.0)
CON_RUPTURA = ParametrosCiclo(TEMPORALIDADES["H1"], 500, 200, RUPTURA)
# 12 días planos; la vela H4 de las 20 h del último día (cierra el 17 a las 0:00) rompe al alza
ROMPE = np.append(np.full(284, 1.1), np.full(4, 1.103))


def pedir_ruptura(minutos=5):
    return SolicitudCiclo("EURUSD", 0, 1.103, 1.10305, ahora_tras(288) + (minutos - 5) * 60)


def test_en_la_ventana_una_ruptura_al_alza_vende_con_sl_y_tp_a_2_atr_h4():
    repo = RepoFalso()
    r = correr(repo, PuenteFalso(ROMPE), pedir_ruptura(), params=CON_RUPTURA)
    v = agrupar(h1(ROMPE), "4h")
    sl = 2.0 * float(atr(v["high"], v["low"], v["close"], 14)[-1]) / 0.0001
    assert r.decision == "SELL" and r.sl_pips == pytest.approx(sl) and r.tp_pips == pytest.approx(sl)
    assert r.sl_precio == pytest.approx(1.103 + sl * 0.0001)
    assert repo.auditoria[-1][2]["estrategia"] == "ruptura_h4"


def test_fuera_de_la_ventana_ni_se_piden_velas_h4():
    puente, repo = PuenteFalso(ROMPE), RepoFalso()
    correr(repo, puente, pedir_ruptura(minutos=60), params=CON_RUPTURA)
    assert ("velas", "EURUSD", "H4") not in puente.llamadas
    assert repo.auditoria[-1][2]["estrategia"] == "di" and "ruptura_h4" not in repo.auditoria[-1][2]


def test_si_la_ruptura_no_abre_decide_la_entrada_actual_y_se_audita_por_que():
    repo = RepoFalso()
    sin_tp = ParametrosCiclo(TEMPORALIDADES["H1"], 500, 200, ParametrosRuptura(55, (20, 0), 60, 2.0, 0.0))
    r = correr(repo, PuenteFalso(ROMPE), pedir_ruptura(), params=sin_tp)
    datos = repo.auditoria[-1][2]
    assert datos["estrategia"] == "di" and datos["ruptura_h4"] == ["tp_no_paga"] and r.decision != "SELL"


def test_la_ruptura_respeta_los_cupos_de_la_cuenta():
    repo = RepoFalso()
    abierta = [Posicion("EURUSD", 1, 0.1, 1.1, 1.09)]
    r = correr(repo, PuenteFalso(ROMPE, posiciones=abierta), pedir_ruptura(), params=CON_RUPTURA)
    assert r.decision == "HOLD" and any("por par" in m for m in repo.auditoria[-1][2]["ruptura_h4"])


def test_sin_la_vela_h4_que_acaba_de_cerrar_la_ruptura_no_tiene_dato():
    repo = RepoFalso()
    correr(repo, PuenteFalso(ROMPE[:284]), pedir_ruptura(), params=CON_RUPTURA)
    assert repo.auditoria[-1][2]["ruptura_h4"] == ["sin dato: velas H4"]


def test_una_noticia_cercana_es_hold_antes_de_cualquier_estrategia():
    n, _ = primera_compra()
    consultados = []

    async def noticia(simbolo):
        consultados.append(simbolo)
        return "noticia: Core PCE Price Index m/m"
    repo = RepoFalso()
    r = correr(repo, PuenteFalso(ONDAS[:n]), pedir(n), noticias=noticia)
    assert (r.decision, r.motivos, consultados) == ("HOLD", ["noticia: Core PCE Price Index m/m"], ["EURUSD"])
    assert repo.auditoria[-1][2]["reasons"] == ["noticia: Core PCE Price Index m/m"]
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:160]), pedir_ruptura(), noticias=noticia)   # en la ventana de ruptura
    assert r.motivos == ["noticia: Core PCE Price Index m/m"]


def test_con_posicion_abierta_no_se_consulta_el_calendario():
    async def noticia(simbolo):
        raise AssertionError("no debe consultarse")
    assert correr(RepoFalso(), PuenteFalso(ONDAS[:100]), pedir(100, posicion=1), noticias=noticia).motivos == ["posición abierta"]


class RepoSoloCiclo:
    """Solo los puertos que pide el ciclo: auditoría y estado diario."""
    def __init__(self):
        self.estado, self.auditoria = None, []

    async def leer_estado_cuenta(self):
        return self.estado

    async def guardar_estado_cuenta(self, dia, inicio, maxima):
        self.estado = (dia, inicio, maxima)

    async def auditar(self, ciclo, evento, datos):
        self.auditoria.append((ciclo, evento, datos))


def test_el_ciclo_solo_necesita_auditoria_y_estado_diario():
    for n in range(60, 160):
        repo = RepoSoloCiclo()
        if correr(repo, PuenteFalso(ONDAS[:n]), pedir(n)).decision == "BUY":
            assert repo.estado is not None and repo.auditoria[0][1] == "ai_predict_cycle"
            return
    pytest.fail("ninguna vela de la serie produjo una compra")


def test_tras_una_perdida_del_par_el_ciclo_no_abre_y_la_de_otro_par_no_le_afecta():
    from src.domain.bloqueo_perdida import BloqueoPerdida
    n, _ = primera_compra()
    mapa = pares(bloqueo=BloqueoPerdida(2, TEMPORALIDADES["H1"].duracion))
    perdio = RepoFalso()
    perdio.perdidas["EURUSD"] = ahora_tras(n) - 600          # diez minutos antes de la consulta
    r = correr(perdio, PuenteFalso(ONDAS[:n]), pedir(n), mapa=mapa)
    assert r.decision == "HOLD" and any(m.startswith("pérdida reciente") for m in r.motivos)
    assert perdio.consultas_perdida == ["EURUSD"]
    otro = RepoFalso()
    otro.perdidas["USDCHF"] = ahora_tras(n) - 600
    assert correr(otro, PuenteFalso(ONDAS[:n]), pedir(n), mapa=mapa).decision == "BUY"


def test_con_el_bloqueo_apagado_no_se_consultan_las_perdidas():
    n, _ = primera_compra()
    repo = RepoFalso()
    correr(repo, PuenteFalso(ONDAS[:n]), pedir(n))
    assert not hasattr(repo, "consultas_perdida")
