"""Adaptador de alertas al log de Python: cada nivel con su gravedad."""
import logging

from src.application.alertas import Nivel

_GRAVEDAD = {Nivel.AVISO: logging.WARNING, Nivel.ERROR: logging.ERROR, Nivel.CRITICO: logging.CRITICAL}


class AlertasLog:
    def __init__(self, logger: logging.Logger):
        self._logger = logger

    def avisar(self, nivel: Nivel, componente: str, mensaje: str) -> None:
        self._logger.log(_GRAVEDAD[nivel], "%s: %s", componente, mensaje)
