from falsos import RepoFalso
from src.application.puertos import Auditoria, EstadoDiario, HistorialCierres, Ordenes, Repositorio
from src.infrastructure.repositorio_postgres import RepositorioPostgres


def test_el_repositorio_se_parte_en_puertos_que_postgres_y_el_falso_implementan():
    for repo in (RepositorioPostgres(None), RepoFalso()):
        puertos = (Auditoria, EstadoDiario, HistorialCierres, Ordenes, Repositorio)
        assert all(isinstance(repo, puerto) for puerto in puertos)


def test_cada_puerto_tiene_solo_lo_suyo():
    def metodos(puerto):
        return {m for m in vars(puerto) if not m.startswith("_")}
    assert metodos(Auditoria) == {"auditar"}
    assert metodos(EstadoDiario) == {"leer_estado_cuenta", "guardar_estado_cuenta"}
    assert metodos(HistorialCierres) == {"ultima_perdida"}
    assert {"registrar_orden", "existe_orden_ciclo", "volumen_orden", "cerrar_orden", "registrar_cierre"} <= metodos(Ordenes)
    assert not metodos(Ordenes) & (metodos(Auditoria) | metodos(EstadoDiario))
