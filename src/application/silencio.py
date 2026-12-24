"""Silencio del EA: con el mercado abierto, más de `max_min` sin ningún `/predict` es una alerta."""
from dataclasses import dataclass
from typing import Callable, Optional

import pandas as pd

from src.application.alertas import Nivel
from src.application.puertos import Alertas, Repositorio
from src.domain.reloj import hora_broker, mercado_cerrado

MIN_S = pd.Timedelta(minutes=1).total_seconds()


@dataclass(frozen=True)
class ParametrosSilencio:
    max_min: float
    cierre: tuple[int, int]        # (día 0 = lunes, hora) del bróker
    apertura: tuple[int, int]


class VigiaSilencio:
    def __init__(self, repo: Repositorio, alertas: Alertas, p: ParametrosSilencio, reloj_utc: Callable[[], float]):
        self._repo, self._alertas, self._p, self._reloj_utc = repo, alertas, p, reloj_utc
        self._max_s = pd.Timedelta(minutes=p.max_min).total_seconds()

    async def __call__(self) -> bool:
        """True si se ha alertado."""
        motivo = await self.motivo()
        if motivo is not None:
            self._alertas.avisar(Nivel.ERROR, "silencio", motivo)
        return motivo is not None

    async def motivo(self) -> Optional[str]:
        """Por qué el silencio del EA es anómalo, o None. Sin desfase conocido no se sabe si el mercado está cerrado:
        se avisa igual."""
        ahora, ultimo = self._reloj_utc(), await self._repo.ultimo_ciclo_s()
        desfase = await self._repo.leer_offset_reloj()
        if desfase is not None and self._cerrado(ahora, desfase):
            return None
        if ultimo is not None and ahora - ultimo <= self._max_s:
            return None
        return _texto(ahora, ultimo, desfase)

    def _cerrado(self, ahora: float, desfase: int) -> bool:
        """Cerrado ahora o hace `max_min`: tras la apertura el EA aún tiene ese margen para empezar a consultar."""
        return any(mercado_cerrado(hora_broker(t, desfase), self._p.cierre, self._p.apertura)
                   for t in (ahora, ahora - self._max_s))


def _texto(ahora: float, ultimo: Optional[float], desfase: Optional[int]) -> str:
    cuanto = "ningún ciclo registrado" if ultimo is None else f"último /predict hace {(ahora - ultimo) / MIN_S:.0f} min"
    nota = "" if desfase is not None else " (desfase del reloj desconocido: no se sabe si el mercado está cerrado)"
    return f"el EA no consulta: {cuanto}{nota}"
