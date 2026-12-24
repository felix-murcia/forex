import asyncio

import pandas as pd
import pytest

from falsos import AlertasFalsas, RepoFalso
from src.application.alertas import Nivel
from src.application.silencio import ParametrosSilencio, VigiaSilencio
from src.domain.reloj import hora_broker, mercado_cerrado

SABADO_0, LUNES_0 = (5, 0), (0, 0)
P = ParametrosSilencio(max_min=10, cierre=SABADO_0, apertura=LUNES_0)
MIN = 60.0


def utc(texto):
    return pd.Timestamp(texto, tz="UTC").timestamp()


def test_la_hora_del_broker_es_utc_mas_el_desfase():
    assert hora_broker(utc("2026-12-24 13:00"), 2) == pd.Timestamp("2026-12-24 15:00")
    assert hora_broker(utc("2026-12-24 13:00"), -5) == pd.Timestamp("2026-12-24 08:00")


@pytest.mark.parametrize("hora, cerrado", [("2026-12-18 23:59", False), ("2026-12-19 00:00", True),
                                           ("2026-12-20 12:00", True), ("2026-12-20 23:59", True),
                                           ("2026-12-21 00:00", False), ("2026-12-24 15:00", False)])
def test_el_mercado_cierra_del_sabado_al_lunes_en_hora_del_broker(hora, cerrado):
    assert mercado_cerrado(pd.Timestamp(hora), SABADO_0, LUNES_0) is cerrado


def test_un_cierre_dentro_de_la_semana_tambien_vale():
    assert mercado_cerrado(pd.Timestamp("2026-12-23 10:00"), (2, 8), (2, 12)) is True     # miércoles
    assert mercado_cerrado(pd.Timestamp("2026-12-23 12:00"), (2, 8), (2, 12)) is False


def vigilar(ahora_utc, ultimo_utc, desfase=2):
    repo, alertas = RepoFalso(offset=desfase), AlertasFalsas()
    repo.ultimo_ciclo = ultimo_utc
    avisado = asyncio.run(VigiaSilencio(repo, alertas, P, lambda: ahora_utc)())
    return avisado, alertas.avisos


def test_un_ea_callado_con_el_mercado_abierto_es_una_alerta():
    ahora = utc("2026-12-24 13:00")
    avisado, avisos = vigilar(ahora, ahora - 11 * MIN)
    (nivel, componente, mensaje), = avisos
    assert avisado and (nivel, componente) == (Nivel.ERROR, "silencio") and "11 min" in mensaje


def test_dentro_del_maximo_no_hay_alerta():
    ahora = utc("2026-12-24 13:00")
    assert vigilar(ahora, ahora - 9 * MIN) == (False, [])


def test_sin_ningun_ciclo_es_una_alerta():
    avisado, (aviso,) = vigilar(utc("2026-12-24 13:00"), None)
    assert avisado and "ningún ciclo" in aviso[2]


def test_el_fin_de_semana_no_hay_alerta():
    assert vigilar(utc("2026-12-19 12:00"), utc("2026-12-18 21:59"))[0] is False            # sábado 14:00 bróker


def test_justo_tras_la_apertura_el_ea_aun_tiene_el_maximo_para_hablar():
    viernes = utc("2026-12-18 21:59")                                                       # 23:59 del bróker
    assert vigilar(utc("2026-12-20 22:05"), viernes)[0] is False                            # lunes 00:05 bróker
    assert vigilar(utc("2026-12-20 22:11"), viernes)[0] is True                             # lunes 00:11 bróker


def test_sin_desfase_conocido_no_se_sabe_si_esta_cerrado_y_se_avisa():
    avisado, (aviso,) = vigilar(utc("2026-12-19 12:00"), utc("2026-12-18 21:59"), desfase=None)
    assert avisado and "desfase del reloj desconocido" in aviso[2]
