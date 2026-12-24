"""Tras una operación cerrada en pérdida no se abre en el mismo par durante el resto de la vela del cierre y las
`velas` enteras siguientes (velas de la temporalidad de operar). Las horas son las del bróker."""
from dataclasses import dataclass
from typing import Optional

import pandas as pd

FORMATO = "%d/%m %H:%M"


@dataclass(frozen=True)
class BloqueoPerdida:
    velas: int                  # velas enteras bloqueadas después de la vela en que cerró la pérdida
    duracion: pd.Timedelta      # la de la vela de la temporalidad de operar

    def motivo(self, ahora: pd.Timestamp, ultima_perdida: Optional[pd.Timestamp]) -> Optional[str]:
        """El motivo para no abrir, o None si no hay pérdida o su bloqueo ya acabó."""
        if ultima_perdida is None:
            return None
        hasta = ultima_perdida.floor(self.duracion) + self.duracion * (self.velas + 1)
        if ahora >= hasta:
            return None
        return f"pérdida reciente: cerró el {ultima_perdida:{FORMATO}}, sin entradas hasta el {hasta:{FORMATO}}"
