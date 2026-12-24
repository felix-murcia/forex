from fastapi.testclient import TestClient

from src.infrastructure.api.arranque import app_desde_config
from src.infrastructure.config.montaje import cargar
from test_config import entorno


def test_la_app_montada_desde_la_configuracion_exige_su_token(tmp_path):
    cfg = cargar(entorno(tmp_path))
    c = TestClient(app_desde_config(cfg, pool=None))
    assert c.post("/api/v1/ai/ea/decision", json={}).status_code == 401
    assert c.post("/api/v1/ai/ea/decision", json={}, headers={"X-Internal-Token": "otro"}).status_code == 401


def test_el_puente_http_es_el_de_la_configuracion_de_ejemplo(tmp_path):
    from src.infrastructure.api.arranque import crear_puente
    from src.infrastructure.mt5_http import PuenteMt5Http
    assert isinstance(crear_puente(cargar(entorno(tmp_path))), PuenteMt5Http)


def test_el_puente_directo_inicia_mt5_y_lo_entrega_al_adaptador(tmp_path):
    from src.infrastructure.api.arranque import crear_puente
    from src.infrastructure.mt5_directo import PuenteMt5Directo

    class Mt5:
        iniciado = 0

        def initialize(self):
            self.iniciado += 1
            return True

    mt5 = Mt5()
    puente = crear_puente(cargar(entorno(tmp_path, MT5_PUENTE="directo")), lambda: mt5)
    assert isinstance(puente, PuenteMt5Directo) and mt5.iniciado == 1


def test_si_mt5_no_inicia_no_arranca_y_dice_por_que(tmp_path):
    import pytest
    from src.infrastructure.api.arranque import crear_puente

    class Mt5:
        def initialize(self):
            return False

        def last_error(self):
            return (-1, "terminal cerrado")

    with pytest.raises(RuntimeError, match="terminal cerrado"):
        crear_puente(cargar(entorno(tmp_path, MT5_PUENTE="directo")), lambda: Mt5())


def test_un_puente_desconocido_no_arranca(tmp_path):
    import pytest
    from src.infrastructure.api.arranque import crear_puente
    with pytest.raises(ValueError, match="MT5_PUENTE"):
        crear_puente(cargar(entorno(tmp_path, MT5_PUENTE="otro")))


def test_las_alertas_van_al_log_de_alertas_y_limitadas(tmp_path, caplog):
    import logging
    from src.application.alertas import Nivel
    from src.infrastructure.api.arranque import crear_alertas
    alertas = crear_alertas(cargar(entorno(tmp_path)))
    with caplog.at_level(logging.WARNING, logger="alertas"):
        alertas.avisar(Nivel.ERROR, "ciclo", "x")
        alertas.avisar(Nivel.ERROR, "ciclo", "x")
    assert [r.getMessage() for r in caplog.records if r.name == "alertas"] == ["ciclo: x"]


def test_el_montaje_da_la_app_y_la_conciliacion_con_el_mismo_puente(tmp_path):
    from src.application.conciliacion import Conciliador
    from src.infrastructure.api.arranque import montar
    m = montar(cargar(entorno(tmp_path)), pool=None)
    assert isinstance(m.conciliar, Conciliador) and m.conciliar._puente is m.puente


def test_el_montaje_da_a_la_app_el_vigia_de_noticias(tmp_path):
    from src.application.noticias import VigiaNoticias
    from src.infrastructure.api.arranque import montar
    assert isinstance(montar(cargar(entorno(tmp_path)), pool=None).noticias, VigiaNoticias)


def test_el_montaje_da_la_vigilancia_del_silencio_y_la_ruta_de_salud(tmp_path):
    from src.application.silencio import VigiaSilencio
    from src.infrastructure.api.arranque import montar
    m = montar(cargar(entorno(tmp_path)), pool=None)
    assert isinstance(m.silencio, VigiaSilencio) and "/salud" in {getattr(r, "path", None) for r in m.app.routes}


def test_el_montaje_da_la_tarea_de_equity_y_registro(tmp_path):
    from src.infrastructure.api.arranque import montar
    assert callable(montar(cargar(entorno(tmp_path)), pool=None).equity)
