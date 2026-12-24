"""Vigía del reloj del bróker: en cada consulta del EA detecta el desfase y lo guarda cuando cambia."""
from typing import Callable, Optional

from src.application.alertas import Nivel
from src.application.puertos import Alertas, Repositorio
from src.domain.reloj import desfase_horas

FUENTE = "v3:predict"


class VigiaReloj:
    def __init__(self, repo: Repositorio, alertas: Alertas, tolerancia_min: float, reloj_utc: Callable[[], float]):
        self._repo, self._alertas, self._tolerancia_min, self._reloj_utc = repo, alertas, tolerancia_min, reloj_utc

    async def __call__(self, hora_broker_s: float) -> Optional[int]:
        """Desfase detectado, o None (alerta de error) si la hora del bróker no sirve para medirlo."""
        desfase = desfase_horas(hora_broker_s, self._reloj_utc(), self._tolerancia_min)
        if desfase is None:
            self._alertas.avisar(Nivel.ERROR, "reloj", f"la hora del bróker no está a una hora entera de UTC "
                                                       f"(tolerancia {self._tolerancia_min} min): desfase sin medir")
            return None
        if desfase != await self._repo.leer_offset_reloj():
            await self._repo.guardar_offset_reloj(desfase, FUENTE)
        return desfase
