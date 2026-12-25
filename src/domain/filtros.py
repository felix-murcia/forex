"""Filtros de apertura: cada uno es una pieza con `motivo(contexto)`. Solo impiden abrir; cerrar siempre está
permitido. La hora es la del bróker. Un dato que falta bloquea y se nombra: nunca se rellena."""
from dataclasses import dataclass
from typing import Optional, Protocol, Sequence

from src.domain.lectura import Lectura


@dataclass(frozen=True)
class Contexto:
    lectura: Lectura
    direccion: int      # 1 compra, -1 venta
    hora_broker: int
    precio: float       # precio de entrada (ask si compra, bid si vende)


class Filtro(Protocol):
    def motivo(self, c: Contexto) -> Optional[str]:
        """El motivo para no abrir, o None si deja pasar."""


def motivos_bloqueo(filtros: Sequence[Filtro], c: Contexto) -> list[str]:
    """Todos los motivos para no abrir, en el orden de `filtros`."""
    return [m for m in (f.motivo(c) for f in filtros) if m is not None]


def extension_en_precio(extension_atr: float, direccion: int, ultimo_cierre: float, precio: float, atr: float) -> float:
    """Extensión (cierre − EMA) / ATR llevada al precio de entrada: solo crece si el precio avanza a favor."""
    avance = direccion * (precio - ultimo_cierre) / atr
    return extension_atr + direccion * max(avance, 0.0)


@dataclass(frozen=True)
class FiltroSeparacionDI:
    minimo: float   # el DI del sentido debe superar al contrario en más de esto (0 a 1)

    def motivo(self, c: Contexto) -> Optional[str]:
        l = c.lectura
        if l.mas_di is None or l.menos_di is None:
            return "sin dato: separación DI"
        separacion = c.direccion * (l.mas_di - l.menos_di)
        return f"separación DI {separacion:.2f} <= {self.minimo}" if separacion <= self.minimo else None


@dataclass(frozen=True)
class FiltroCaidaSeparacionDI:
    caida_max: float   # cuánto puede bajar la separación de los DI frente a la última vela cerrada (0 a 1)

    def motivo(self, c: Contexto) -> Optional[str]:
        """La tendencia sigue a favor pero se está agotando dentro de la vela: no se entra."""
        l = c.lectura
        if None in (l.mas_di, l.menos_di, l.mas_di_cerrada, l.menos_di_cerrada):
            return "sin dato: separación DI de la vela cerrada"
        ahora = c.direccion * (l.mas_di - l.menos_di)
        cerrada = c.direccion * (l.mas_di_cerrada - l.menos_di_cerrada)
        if cerrada - ahora <= self.caida_max:
            return None
        return f"separación DI cayendo: {cerrada:.2f} -> {ahora:.2f} (caída máx. {self.caida_max})"


@dataclass(frozen=True)
class FiltroAdx:
    minimo: float   # ADX mínimo (0 a 1) para abrir; 0 no bloquea

    def motivo(self, c: Contexto) -> Optional[str]:
        if c.lectura.adx is None:
            return "sin dato: ADX"
        return f"ADX {c.lectura.adx:.2f} < {self.minimo}" if c.lectura.adx < self.minimo else None


@dataclass(frozen=True)
class FiltroHorario:
    desde: int
    hasta: int   # excluida

    def motivo(self, c: Contexto) -> Optional[str]:
        if self.desde <= c.hora_broker < self.hasta:
            return None
        return f"fuera de horario: {c.hora_broker}h del bróker (se abre de {self.desde} a {self.hasta})"


@dataclass(frozen=True)
class FiltroAgotamiento:
    max_atr: float   # distancia máxima del precio de entrada a la EMA, en ATR, en el sentido de la señal

    def motivo(self, c: Contexto) -> Optional[str]:
        l = c.lectura
        if l.atr is None:
            return "sin dato: extension"
        extension = extension_en_precio((l.cierre - l.ema) / l.atr, c.direccion, l.cierre, c.precio, l.atr)
        if extension * c.direccion <= self.max_atr:
            return None
        return f"agotamiento: {abs(extension):.1f} ATR de la EMA (máx. {self.max_atr})"


@dataclass(frozen=True)
class FiltroRecorrido:
    max_atr: float   # avance máximo a favor desde el cierre de referencia del lateral (hace su ventana), en ATR

    def motivo(self, c: Contexto) -> Optional[str]:
        """El precio ya ha recorrido mucho a favor: el movimiento puede estar agotado y no se entra."""
        l = c.lectura
        if l.atr is None or l.cierre_referencia is None:
            return "sin dato: recorrido"
        recorrido = c.direccion * (l.cierre - l.cierre_referencia) / l.atr
        if recorrido <= self.max_atr:
            return None
        return f"recorrido: {recorrido:.1f} ATR a favor (máx. {self.max_atr})"


@dataclass(frozen=True)
class FiltroRsi:
    max_compra: float   # no se compra con el RSI (0 a 1) por encima: sobrecompra
    min_venta: float    # no se vende con el RSI (0 a 1) por debajo: sobreventa

    def motivo(self, c: Contexto) -> Optional[str]:
        r = c.lectura.rsi
        if r is None:
            return "sin dato: RSI"
        if c.direccion == 1 and r > self.max_compra:
            return f"RSI {r:.2f} por encima del máximo {self.max_compra} para compra"
        if c.direccion == -1 and r < self.min_venta:
            return f"RSI {r:.2f} por debajo del mínimo {self.min_venta} para venta"
        return None
