import asyncio

import pytest

from falsos import AlertasFalsas
from src.application.alertas import Nivel
from src.infrastructure.tareas import avisar_si_para, repetir


class Parar(BaseException):
    """Corta el bucle en el test (no es un fallo pasajero)."""


def dormir_veces(n):
    llamadas = []

    async def dormir(segundos):
        llamadas.append(segundos)
        if len(llamadas) >= n:
            raise Parar
    return dormir, llamadas


def test_repite_la_tarea_cada_tantos_segundos():
    hechas, (dormir, esperas) = [], dormir_veces(3)

    async def tarea():
        hechas.append(1)
    with pytest.raises(Parar):
        asyncio.run(repetir(300.0, tarea, AlertasFalsas(), "conciliacion", dormir))
    assert len(hechas) == 3 and esperas == [300.0] * 3


@pytest.mark.parametrize("fallo", [RuntimeError("MT5 no devolvió las posiciones"), OSError("red")])
def test_un_fallo_pasajero_es_una_alerta_de_error_y_la_tarea_sigue(fallo):
    alertas, (dormir, _) = AlertasFalsas(), dormir_veces(2)
    hechas = []

    async def tarea():
        hechas.append(1)
        raise fallo
    with pytest.raises(Parar):
        asyncio.run(repetir(300.0, tarea, alertas, "conciliacion", dormir))
    assert len(hechas) == 2 and [(n, c) for n, c, _ in alertas.avisos] == [(Nivel.ERROR, "conciliacion")] * 2


def test_cualquier_otro_error_para_la_tarea():
    async def tarea():
        raise KeyError("dato raro")
    with pytest.raises(KeyError):
        asyncio.run(repetir(300.0, tarea, AlertasFalsas(), "conciliacion", dormir_veces(5)[0]))


def test_si_la_tarea_se_para_es_una_alerta_critica():
    alertas = AlertasFalsas()

    async def corre():
        async def falla():
            raise KeyError("dato raro")
        t = asyncio.create_task(falla())
        t.add_done_callback(avisar_si_para(alertas, "conciliacion"))
        await asyncio.wait([t])
        await asyncio.sleep(0)
    asyncio.run(corre())
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.CRITICO, "conciliacion") and "dato raro" in mensaje


def test_cancelar_la_tarea_al_apagar_no_es_una_alerta():
    alertas = AlertasFalsas()

    async def corre():
        t = asyncio.create_task(asyncio.sleep(10))
        t.add_done_callback(avisar_si_para(alertas, "conciliacion"))
        await asyncio.sleep(0)
        t.cancel()
        await asyncio.wait([t])
        await asyncio.sleep(0)
    asyncio.run(corre())
    assert alertas.avisos == []
