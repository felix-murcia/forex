import asyncio

from falsos import AlertasFalsas, RepoFalso
from src.application.alertas import Nivel
from src.application.conciliacion import Conciliador
from src.application.puertos import OrdenViva
from src.domain.cuenta import Posicion

AHORA = 1_766_580_000.0
MIN = 60.0


class PuentePosiciones:
    def __init__(self, posiciones):
        self.pos = posiciones

    async def posiciones(self):
        return self.pos


def orden(id_orden, simbolo="EURUSD", direccion=1, hace_min=60.0):
    return OrdenViva(id_orden, f"c{id_orden}", simbolo, direccion, AHORA - hace_min * MIN)


def posicion(simbolo="EURUSD", direccion=1):
    return Posicion(simbolo, direccion, 0.1, 1.1, 1.09)


def conciliar(vivas, posiciones, repo=None, alertas=None, conciliador=None):
    repo, alertas = repo or RepoFalso(), alertas or AlertasFalsas()
    repo.vivas = vivas
    c = conciliador or Conciliador(repo, PuentePosiciones(posiciones), alertas, gracia_min=10, reloj_utc=lambda: AHORA)
    return asyncio.run(c()), repo, alertas


def test_una_orden_pendiente_sin_posicion_es_un_cierre_ausente_que_se_audita_y_alerta():
    ausentes, repo, alertas = conciliar([orden(7)], [])
    assert ausentes == [7]
    ciclo, evento, datos = repo.auditoria[-1]
    assert (ciclo, evento) == ("c7", "cierre_ausente") and datos["order_db_id"] == 7 and datos["symbol"] == "EURUSD"
    (nivel, componente, mensaje), = alertas.avisos
    assert (nivel, componente) == (Nivel.CRITICO, "conciliacion") and "orden 7" in mensaje
    assert repo.cerradas == []                                 # no se marca cerrada: lo resuelve una persona


def test_con_su_posicion_abierta_no_hay_nada_que_conciliar():
    ausentes, repo, alertas = conciliar([orden(7)], [posicion()])
    assert ausentes == [] and repo.auditoria == [] and alertas.avisos == []


def test_una_posicion_de_otro_par_o_de_otro_sentido_no_cuenta():
    assert conciliar([orden(7)], [posicion("USDCHF"), posicion(direccion=-1)])[0] == [7]


def test_dentro_de_la_gracia_la_posicion_aun_puede_no_verse():
    assert conciliar([orden(7, hace_min=9.0)], [])[0] == []
    assert conciliar([orden(7, hace_min=11.0)], [])[0] == [7]


def test_con_mas_ordenes_que_posiciones_sobran_las_mas_antiguas():
    vivas = [orden(103, hace_min=40.0), orden(18, hace_min=30_000.0), orden(19, hace_min=29_000.0)]
    assert sorted(conciliar(vivas, [posicion()])[0]) == [18, 19]


def test_cada_cierre_ausente_se_avisa_una_sola_vez():
    repo, alertas = RepoFalso(), AlertasFalsas()
    c = Conciliador(repo, PuentePosiciones([]), alertas, gracia_min=10, reloj_utc=lambda: AHORA)
    assert conciliar([orden(7)], [], repo, alertas, c)[0] == [7]
    assert conciliar([orden(7), orden(8)], [], repo, alertas, c)[0] == [8]
    assert [d["order_db_id"] for _, e, d in repo.auditoria if e == "cierre_ausente"] == [7, 8]
    assert len(alertas.avisos) == 2


def test_un_cierre_ausente_ya_auditado_no_se_vuelve_a_avisar_tras_reiniciar():
    repo = RepoFalso()                                          # la base sobrevive al reinicio; el conciliador, no
    assert conciliar([orden(100, "GBPCAD")], [], repo)[0] == [100]
    ausentes, _, alertas = conciliar([orden(100, "GBPCAD"), orden(103)], [], repo)
    assert ausentes == [103]
    assert ["orden 103" in m for _, _, m in alertas.avisos] == [True]
    assert [d["order_db_id"] for _, e, d in repo.auditoria if e == "cierre_ausente"] == [100, 103]
