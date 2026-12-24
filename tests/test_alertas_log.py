import logging

from src.application.alertas import Nivel
from src.infrastructure.alertas_log import AlertasLog


def test_cada_nivel_va_al_log_con_su_gravedad_y_el_componente(caplog):
    logger = logging.getLogger("prueba.alertas")
    with caplog.at_level(logging.WARNING, logger="prueba.alertas"):
        for nivel in Nivel:
            AlertasLog(logger).avisar(nivel, "cierres", f"mensaje {nivel.name}")
    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (logging.WARNING, "cierres: mensaje AVISO"), (logging.ERROR, "cierres: mensaje ERROR"),
        (logging.CRITICAL, "cierres: mensaje CRITICO")]
