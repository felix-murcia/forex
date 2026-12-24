import asyncio

from falsos import AlertasFalsas, RepoFalso
from src.application.alertas import Nivel
from src.application.reloj import VigiaReloj

UTC = 1_766_570_000.0


def vigia(repo, alertas):
    return VigiaReloj(repo, alertas, tolerancia_min=5, reloj_utc=lambda: UTC)


def vigilar(repo, alertas, hora_broker_s):
    return asyncio.run(vigia(repo, alertas)(hora_broker_s))


def test_el_desfase_se_guarda_solo_cuando_cambia():
    repo, alertas = RepoFalso(), AlertasFalsas()
    assert vigilar(repo, alertas, UTC + 2 * 3600) == 2
    assert vigilar(repo, alertas, UTC + 2 * 3600 + 30) == 2
    assert repo.offsets == [(2, "v3:predict")]
    assert vigilar(repo, alertas, UTC + 3 * 3600) == 3
    assert repo.offsets == [(2, "v3:predict"), (3, "v3:predict")] and alertas.avisos == []


def test_un_desfase_no_valido_no_se_guarda_y_es_una_alerta_de_error_estable():
    repo, alertas = RepoFalso(offset=2), AlertasFalsas()
    assert vigilar(repo, alertas, UTC + 2 * 3600 + 1200) is None
    assert vigilar(repo, alertas, UTC + 2 * 3600 + 1500) is None
    assert repo.offsets == [] and repo.offset == 2
    assert [(n, c) for n, c, _ in alertas.avisos] == [(Nivel.ERROR, "reloj")] * 2
    assert alertas.avisos[0][2] == alertas.avisos[1][2]       # mismo texto: el limitador las agrupa
