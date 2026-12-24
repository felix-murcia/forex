import asyncio

import pytest

from falsos import AlertasFalsas
from src.application.alertas import Nivel
from src.application.noticias import ParametrosNoticias, VigiaNoticias
from src.application.puertos import CalendarioNoDisponible
from src.domain.noticias import Evento, divisas_par, noticia_cercana

T = 1_798_032_600.0                     # 2026-12-23 13:30 UTC
MIN = 60.0
PCE = Evento(T, "USD", "High", "Core PCE Price Index m/m")


def test_las_divisas_del_par_salen_del_simbolo():
    assert divisas_par("EURUSD") == ("EUR", "USD") and divisas_par("USDJPY") == ("USD", "JPY")


@pytest.mark.parametrize("minutos", [-15.0, 0.0, 15.0])
def test_bloquea_dentro_de_la_ventana_antes_y_despues(minutos):
    assert noticia_cercana([PCE], ("EUR", "USD"), ("High",), T + minutos * MIN, 15 * MIN) == PCE


@pytest.mark.parametrize("minutos", [-16.0, 16.0])
def test_fuera_de_la_ventana_no_bloquea(minutos):
    assert noticia_cercana([PCE], ("EUR", "USD"), ("High",), T + minutos * MIN, 15 * MIN) is None


def test_ni_otra_divisa_ni_otro_impacto_bloquean():
    medio = Evento(T, "USD", "Medium", "ISM")
    assert noticia_cercana([PCE], ("GBP", "CAD"), ("High",), T, 15 * MIN) is None
    assert noticia_cercana([medio], ("EUR", "USD"), ("High",), T, 15 * MIN) is None
    assert noticia_cercana([medio], ("EUR", "USD"), ("High", "Medium"), T, 15 * MIN) == medio


class CalendarioFalso:
    def __init__(self, *respuestas):
        self.respuestas, self.llamadas = list(respuestas), 0

    async def eventos(self):
        self.llamadas += 1
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        if isinstance(r, Exception):
            raise r
        await asyncio.sleep(0)
        return r


class Reloj:
    def __init__(self, ahora):
        self.ahora = ahora

    def __call__(self):
        return self.ahora


def vigia(calendario, reloj, alertas=None):
    return VigiaNoticias(calendario, alertas or AlertasFalsas(), ParametrosNoticias(("High",), 15, 240, 10), reloj)


def motivo(v, simbolo="EURUSD"):
    return asyncio.run(v(simbolo))


def test_una_noticia_de_una_divisa_del_par_bloquea_con_su_titulo():
    v = vigia(CalendarioFalso([PCE]), Reloj(T - 10 * MIN))
    assert motivo(v) == "noticia: Core PCE Price Index m/m"
    assert motivo(v, "GBPCAD") is None


def test_el_calendario_se_descarga_una_vez_por_cache():
    cal, reloj = CalendarioFalso([PCE]), Reloj(T - 300 * MIN)
    v = vigia(cal, reloj)
    motivo(v), motivo(v)
    assert cal.llamadas == 1
    reloj.ahora += 241 * MIN
    motivo(v)
    assert cal.llamadas == 2


def test_cinco_pares_a_la_vez_descargan_una_sola_vez():
    cal = CalendarioFalso([PCE])
    v = vigia(cal, Reloj(T - 10 * MIN))

    async def todos():
        return await asyncio.gather(*(v(s) for s in ("EURUSD", "USDCHF", "GBPCAD", "AUDNZD", "USDJPY")))
    assert asyncio.run(todos()) == ["noticia: Core PCE Price Index m/m"] * 2 + [None] + [None] + ["noticia: Core PCE Price Index m/m"]
    assert cal.llamadas == 1


def test_sin_calendario_se_opera_sin_el_y_se_alerta():
    # decisión de Félix (2026-12-24): una API externa no puede parar la operativa
    alertas = AlertasFalsas()
    v = vigia(CalendarioFalso(CalendarioNoDisponible("HTTP 503")), Reloj(T), alertas)
    assert motivo(v) is None
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.ERROR, "noticias") and "HTTP 503" in mensaje


def test_si_falla_la_descarga_sirve_el_ultimo_calendario_mientras_cubra_el_momento_actual():
    alertas, reloj = AlertasFalsas(), Reloj(T - 300 * MIN)
    v = vigia(CalendarioFalso([PCE], CalendarioNoDisponible("caído")), reloj, alertas)
    assert motivo(v) is None
    reloj.ahora = T - 5 * MIN                          # pasada la caché, la descarga falla
    assert motivo(v) == "noticia: Core PCE Price Index m/m" and len(alertas.avisos) == 1
    reloj.ahora = T + 241 * MIN                        # el último evento ya pasó: ese calendario no vale
    assert motivo(v) is None


def test_tras_un_fallo_se_reintenta_pasado_el_reintento_y_no_la_cache():
    # el espejo responde 429 si se le pide a menudo: no se esperan las 4 h de la caché para volver a tenerlo
    cal, reloj = CalendarioFalso(CalendarioNoDisponible("429"), [PCE]), Reloj(T - 5 * MIN)
    v = vigia(cal, reloj)                              # PCE dentro de la ventana, pero aún sin calendario
    assert motivo(v) is None and motivo(v) is None and cal.llamadas == 1
    reloj.ahora += 9 * MIN
    assert motivo(v) is None and cal.llamadas == 1
    reloj.ahora += 2 * MIN
    assert motivo(v) == "noticia: Core PCE Price Index m/m" and cal.llamadas == 2


def test_una_descarga_buena_sin_eventos_futuros_no_bloquea():
    v = vigia(CalendarioFalso([PCE]), Reloj(T + 600 * MIN))     # viernes tarde: la semana ya no tiene noticias
    assert motivo(v) is None
