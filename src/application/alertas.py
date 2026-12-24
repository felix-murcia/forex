"""Alertas del sistema: nivel, componente y mensaje. La misma alerta no se repite dentro de una ventana; las
repeticiones se cuentan y van en la siguiente. Una crítica nunca se limita."""
from enum import Enum
from typing import Callable

from src.application.puertos import Alertas


class Nivel(Enum):
    AVISO = "aviso"
    ERROR = "error"
    CRITICO = "critico"


class AlertasLimitadas:
    """Envuelve otro destino de alertas. `reloj` da segundos (monótono); la huella es nivel, componente y mensaje."""

    def __init__(self, destino: Alertas, ventana_s: float, reloj: Callable[[], float]):
        self._destino, self._ventana_s, self._reloj = destino, ventana_s, reloj
        self._ultima: dict = {}
        self._repetidas: dict = {}

    def avisar(self, nivel: Nivel, componente: str, mensaje: str) -> None:
        if nivel is Nivel.CRITICO:
            self._destino.avisar(nivel, componente, mensaje)
            return
        huella, ahora = (nivel, componente, mensaje), self._reloj()
        ultima = self._ultima.get(huella)
        if ultima is not None and ahora - ultima < self._ventana_s:
            self._repetidas[huella] = self._repetidas.get(huella, 0) + 1
            return
        self._ultima[huella] = ahora
        repetidas = self._repetidas.pop(huella, 0)
        self._destino.avisar(nivel, componente, f"{mensaje} (repetida {repetidas} veces más)" if repetidas else mensaje)
