"""Puertos: persistencia, alertas y mercado. Las marcas de entrada y salida van en el reloj del bróker, en bruto."""
from datetime import date
from dataclasses import dataclass
from typing import Optional, Protocol, runtime_checkable

import pandas as pd

from src.domain.cuenta import Posicion
from src.domain.noticias import Evento
from src.domain.registro_diario import CierreDia, ResumenEquity


@runtime_checkable
class Auditoria(Protocol):
    async def auditar(self, ciclo: str, evento: str, datos: dict) -> None: ...


@runtime_checkable
class EstadoDiario(Protocol):
    async def leer_estado_cuenta(self) -> Optional[tuple[date, float, float]]: ...
    async def guardar_estado_cuenta(self, dia: date, equity_inicio_dia: float, equity_maxima: float) -> None: ...


@runtime_checkable
class HistorialCierres(Protocol):
    async def ultima_perdida(self, simbolo: str) -> Optional[float]: ...   # exit_time (bróker, s) del último pnl < 0


@runtime_checkable
class Ordenes(Protocol):
    async def registrar_orden(self, o: "OrdenNueva") -> int: ...
    async def existe_orden_ciclo(self, ciclo: str) -> bool: ...
    async def volumen_orden(self, id_orden: int) -> Optional[float]: ...
    async def confirmar_orden(self, id_orden: int, id_mt5: str, id_posicion: int) -> None: ...
    async def cerrar_orden(self, id_orden: int) -> None: ...
    async def rechazar_orden_ciclo(self, ciclo: str) -> list[int]: ...
    async def ordenes_abiertas(self) -> list["OrdenViva"]: ...
    async def cierres_ausentes_auditados(self) -> set[int]: ...   # ids de órdenes auditadas como `cierre_ausente`
    async def cotizacion_orden(self, id_orden: int) -> Optional["Cotizacion"]: ...
    async def cotizacion_ciclo(self, ciclo: str) -> Optional["Cotizacion"]: ...
    async def entradas_vivas(self, simbolo: str, edad_max_h: float) -> list[float]: ...   # órdenes pending
    async def registrar_cierre(self, **cierre) -> bool: ...


@runtime_checkable
class Repositorio(Auditoria, EstadoDiario, HistorialCierres, Ordenes, Protocol):
    """Todo lo que el adaptador de Postgres implementa; cada caso de uso pide solo los puertos que usa."""
    async def leer_offset_reloj(self) -> Optional[int]: ...
    async def guardar_offset_reloj(self, horas: int, fuente: str) -> None: ...
    async def ultimo_ciclo_s(self) -> Optional[float]: ...     # created_at (UTC) del último ai_predict_cycle
    async def ping(self) -> None: ...
    async def foto_equity(self, equity: float, balance: float, flotante: float) -> None: ...
    async def cierres_dia(self, dia: date) -> list[CierreDia]: ...                # por exit_time, hora del bróker
    async def equity_dia(self, desde_utc_s: float, hasta_utc_s: float) -> Optional[ResumenEquity]: ...


class CalendarioNoDisponible(Exception):
    """El calendario de noticias no se pudo leer entero."""


class Calendario(Protocol):
    async def eventos(self) -> list[Evento]: ...       # los de la semana; CalendarioNoDisponible si no se puede


class Alertas(Protocol):
    """Avisos para quien vigila el sistema. `nivel` es un `alertas.Nivel`."""
    def avisar(self, nivel, componente: str, mensaje: str) -> None: ...


@dataclass(frozen=True)
class OrdenViva:
    """Orden aprobada que sigue `pending` en la base."""
    id: int
    ciclo: str
    simbolo: str
    direccion: int             # 1 compra, -1 venta
    creada_s: float            # created_at en UTC (segundos)


@dataclass(frozen=True)
class OrdenNueva:
    ciclo: str
    simbolo: str
    tipo: str                  # BUY o SELL
    entrada: float
    sl: float
    tp: float
    volumen: float


@dataclass(frozen=True)
class Cotizacion:
    """Lo que el EA vio en `/predict` en el ciclo que abrió una orden."""
    bid: float
    ask: float
    hora_s: float              # reloj del bróker, en bruto


class PuenteMercado(Protocol):
    """Lo que el backend necesita del bróker. Las velas llevan high, low, close; su índice es la hora del bróker."""
    async def velas(self, simbolo: str, timeframe: str, cantidad: int) -> pd.DataFrame: ...
    async def cuenta(self) -> tuple[float, float]: ...        # (equity, balance)
    async def posiciones(self) -> list[Posicion]: ...         # todas, también las de otro magic
