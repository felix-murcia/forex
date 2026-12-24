"""Noticias del calendario económico: un evento cerca de la hora actual bloquea las aperturas del par."""
from dataclasses import dataclass
from typing import Iterable, Optional

LARGO_DIVISA = len("EUR")      # código ISO 4217


@dataclass(frozen=True)
class Evento:
    hora_utc_s: float
    divisa: str
    impacto: str               # como lo da el calendario: High, Medium, Low, Holiday
    titulo: str


def divisas_par(simbolo: str) -> tuple[str, str]:
    return simbolo[:LARGO_DIVISA], simbolo[LARGO_DIVISA:LARGO_DIVISA * 2]


def noticia_cercana(eventos: Iterable[Evento], divisas: tuple[str, ...], impactos: tuple[str, ...],
                    ahora_utc_s: float, ventana_s: float) -> Optional[Evento]:
    """El primer evento de una de las divisas, con uno de los impactos, a no más de `ventana_s` antes o después."""
    return next((e for e in eventos if e.divisa in divisas and e.impacto in impactos
                 and abs(e.hora_utc_s - ahora_utc_s) <= ventana_s), None)


def cubre(eventos: Iterable[Evento], ahora_utc_s: float) -> bool:
    """Un calendario viejo sigue valiendo mientras le queden eventos por llegar (sigue siendo el de esta semana)."""
    return any(e.hora_utc_s >= ahora_utc_s for e in eventos)
