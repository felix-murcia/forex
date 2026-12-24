"""Mercado lateral: bloquea si se cumplen al menos `senales_min` de sus señales. Cada señal es una pieza con
`cumple(lectura)`: True si dice lateral, False si no, None si le falta su dato. Todas se miden en ATR."""
from dataclasses import dataclass
from typing import Optional, Protocol

from src.domain.filtros import Contexto
from src.domain.lectura import Lectura


class Senal(Protocol):
    def cumple(self, l: Lectura) -> Optional[bool]:
        """True si la señal dice lateral, None si falta su dato."""


@dataclass(frozen=True)
class SenalDesplazamiento:
    max_atr: float   # el cierre apenas se ha movido desde el de hace la ventana

    def cumple(self, l: Lectura) -> Optional[bool]:
        if l.atr is None or l.cierre_referencia is None:
            return None
        return abs(l.cierre - l.cierre_referencia) / l.atr <= self.max_atr


@dataclass(frozen=True)
class SenalMacdPlano:
    max_atr: float   # |histograma del MACD| por debajo de esto

    def cumple(self, l: Lectura) -> Optional[bool]:
        if l.atr is None or l.macd_hist is None:
            return None
        return abs(l.macd_hist / l.atr) < self.max_atr


@dataclass(frozen=True)
class SenalSmaPlana:
    max_atr: float   # la SMA apenas ha cambiado desde la de hace la ventana

    def cumple(self, l: Lectura) -> Optional[bool]:
        if l.atr is None or l.sma is None or l.sma_referencia is None:
            return None
        return abs(l.sma - l.sma_referencia) / l.atr <= self.max_atr


@dataclass(frozen=True)
class FiltroLateral:
    senales: tuple
    senales_min: int   # señales que bastan para declarar lateral

    def motivo(self, c: Contexto) -> Optional[str]:
        cumplen = [s.cumple(c.lectura) for s in self.senales]
        if None in cumplen:
            return "sin dato: lateral"
        return "mercado lateral" if sum(cumplen) >= self.senales_min else None
