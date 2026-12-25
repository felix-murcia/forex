"""Los campos del `.env`: nombre -> conversor con su validación. Un valor no válido lanza `ValueError`."""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd

from src.domain.temporalidad import TEMPORALIDADES


def _carpeta(texto: str) -> Path:
    ruta = Path(texto).expanduser()
    if not ruta.is_dir():
        raise ValueError(f"no es una carpeta: {ruta}")
    return ruta


@dataclass(frozen=True)
class EntradaPar:
    simbolo: str
    habilitado: bool
    pip_size: float
    tamano_contrato: float
    simbolo_eur: str
    hora_desde: int   # horario de apertura del par, hora del bróker
    hora_hasta: int   # excluida


def _temporalidad(texto: str) -> str:
    if texto not in TEMPORALIDADES:
        raise ValueError(f"{texto!r} no admitida: {', '.join(TEMPORALIDADES)}")
    return texto


_HORAS_DIA = int(pd.Timedelta(days=1) / pd.Timedelta(hours=1))


def _entero(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _horario_valido(desde, hasta) -> bool:
    enteros = all(isinstance(h, int) and not isinstance(h, bool) for h in (desde, hasta))
    return enteros and 0 <= desde < hasta <= _HORAS_DIA


def _hora_valida(h) -> bool:
    return _entero(h) and 0 <= h < _HORAS_DIA


def _horas(texto: str) -> tuple:
    try:
        horas = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"lista de horas mal formada ({error!r})")
    validas = isinstance(horas, list) and all(_hora_valida(h) for h in horas)
    if not validas:
        raise ValueError("se espera una lista JSON de horas enteras de 0 a 23, p. ej. [20, 0]")
    return tuple(horas)


_DIAS_SEMANA = int(pd.Timedelta(weeks=1) / pd.Timedelta(days=1))


def _dia_hora(texto: str) -> tuple:
    try:
        valor = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"día y hora mal formados ({error!r})")
    if not _es_dia_hora(valor):
        raise ValueError("se espera [día, hora] del bróker: día 0 (lunes) a 6, hora 0 a 23, p. ej. [5, 0]")
    return tuple(valor)


def _es_dia_hora(valor) -> bool:
    if not (isinstance(valor, list) and len(valor) == 2 and all(map(_entero, valor))):
        return False
    return 0 <= valor[0] < _DIAS_SEMANA and 0 <= valor[1] < _HORAS_DIA


def _archivo(texto: str) -> Path:
    ruta = Path(texto).expanduser()
    if not ruta.parent.is_dir():
        raise ValueError(f"no existe la carpeta: {ruta.parent}")
    return ruta


IMPACTOS_CALENDARIO = ("High", "Medium", "Low", "Holiday")


def _impactos(texto: str) -> tuple:
    try:
        impactos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"lista de impactos mal formada ({error!r})")
    if not (isinstance(impactos, list) and impactos and all(i in IMPACTOS_CALENDARIO for i in impactos)):
        raise ValueError(f"se espera una lista JSON no vacía de {list(IMPACTOS_CALENDARIO)}, p. ej. [\"High\"]")
    return tuple(impactos)


def _entrada_par(f: dict) -> EntradaPar:
    if not isinstance(f["habilitado"], bool):
        raise ValueError("habilitado debe ser true o false")
    e = EntradaPar(str(f["simbolo"]), f["habilitado"], float(f["pip_size"]),
                   float(f["tamano_contrato"]), str(f["simbolo_eur"]), f["hora_desde"], f["hora_hasta"])
    if e.pip_size <= 0 or e.tamano_contrato <= 0:
        raise ValueError(f"{e.simbolo}: pip_size y tamano_contrato deben ser positivos")
    if not _horario_valido(e.hora_desde, e.hora_hasta):
        raise ValueError(f"{e.simbolo}: hora_desde y hora_hasta deben ser enteros con 0 <= desde < hasta <= 24")
    return e


def _pares(texto: str) -> dict[str, EntradaPar]:
    try:
        return {e.simbolo: e for e in map(_entrada_par, json.loads(texto))}
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ValueError(f"lista de pares mal formada ({error!r})")


def _positivo(convertir: Callable[[str], float]) -> Callable[[str], float]:
    def leer(texto: str) -> float:
        valor = convertir(texto)
        if valor <= 0:
            raise ValueError("debe ser positivo")
        return valor
    return leer


def _booleano(texto: str) -> bool:
    if texto not in ("true", "false"):
        raise ValueError("se espera true o false")
    return texto == "true"


# nombre en el .env → conversor
CAMPOS: dict[str, Callable[[str], object]] = {
    "HISTORICOS_DIR": _carpeta,
    "PERIODO_WILDER": int,
    "DI_SEPARACION_MIN": float,
    "DI_SEPARACION_CAIDA_MAX": float,
    "ADX_MIN": float,
    "RSI_MAX_COMPRA": float,
    "RSI_MIN_VENTA": float,
    "BLOQUEO_TRAS_PERDIDA": _booleano,
    "BLOQUEO_TRAS_PERDIDA_VELAS": _positivo(int),
    "EMA_PERIODO": int,
    "SPREAD_MAX_FRAC_SL": float,
    "AGOTAMIENTO_MAX_ATR": float,
    "RECORRIDO_MAX_ATR": float,
    "LATERAL_VENTANA_HORAS": int,
    "LATERAL_DESPLAZAMIENTO_MAX_ATR": float,
    "MACD_RAPIDA": int,
    "MACD_LENTA": int,
    "MACD_SENAL": int,
    "LATERAL_MACD_HIST_MAX_ATR": float,
    "NIVEL_MARGEN_PIPS": float,
    "COMISION_POR_LOTE_EUR": float,
    "GANANCIA_MIN_EUR": float,
    "RATIO_TP_SL_MIN": float,
    "SL_MIN_PIPS": float,
    "SL_MAX_PIPS": float,
    "SL_ATR_TOPE": float,
    "NIVEL_MIN_PIPS": float,
    "NIVEL_ATR": float,
    "VENTANA_NIVELES": int,
    "SWING_LADO": int,
    "LOTE_PASO": float,
    "LOTE_MAX": float,
    "RIESGO_PCT": float,
    "BLOQUEO_MIN_EUR": float,
    "BLOQUEO_DISPARO_EUR": float,
    "BLOQUEO_TEMPRANO_FRAC": float,
    "BLOQUEO_TEMPRANO_EUR": float,
    "TRAIL_FRAC": float,
    "TRAIL_MIN_PIPS": float,
    "TRAIL_ATR_MULT": float,
    "TOLERANCIA_PIPS": float,
    "PERDIDA_DIARIA_MAX_FRAC": float,
    "CAIDA_MAX_FRAC": float,
    "MAX_POSICIONES_PAR": int,
    "MAX_POSICIONES_TOTAL": int,
    "MAX_MISMA_DIRECCION": int,
    "RIESGO_TOTAL_MAX_FRAC": float,
    "LATERAL_SENALES_MIN": int,
    "LATERAL_SMA_PERIODO": int,
    "LATERAL_SMA_PENDIENTE_MAX_ATR": float,
    "TEMPORALIDAD": _temporalidad,
    "VELAS_H1": int,
    "VELAS_H4": int,
    "RUPTURA_VELAS": int,
    "RUPTURA_HORAS": _horas,
    "RUPTURA_ENTRADA_MIN": int,
    "RUPTURA_SL_ATR": float,
    "RUPTURA_TP_ATR": float,
    "PAIRS": _pares,
    "MT5_PUENTE": str,
    "MT5_HTTP_URL": str,
    "MT5_HTTP_TIMEOUT_S": float,
    "ALERTA_VENTANA_S": float,
    "RELOJ_TOLERANCIA_MIN": float,
    "CIERRE_PNL_MAX_FRAC_EQUITY": float,
    "CONCILIACION_CADA_MIN": float,
    "CONCILIACION_GRACIA_MIN": float,
    "NOTICIAS_URL": str,
    "NOTICIAS_TIMEOUT_S": float,
    "NOTICIAS_IMPACTOS": _impactos,
    "NOTICIAS_VENTANA_MIN": float,
    "NOTICIAS_CACHE_MIN": float,
    "NOTICIAS_REINTENTO_MIN": float,
    "SILENCIO_CADA_MIN": float,
    "SILENCIO_MAX_MIN": float,
    "MERCADO_CIERRE": _dia_hora,
    "MERCADO_APERTURA": _dia_hora,
    "SALUD_TIMEOUT_S": float,
    "LOG_RUTA": _archivo,
    "LOG_MAX_BYTES": int,
    "LOG_COPIAS": int,
    "EQUITY_FOTO_CADA_MIN": float,
    "REGISTRO_DIARIO_RUTA": _archivo,
    "ORDEN_DESVIO_MAX_PIPS": float,
    "ORDEN_DUPLICADA_MAX_PIPS": float,
    "ORDEN_EDAD_MAX_H": float,
    "API_HOST": str,
    "API_PORT": int,
    "INTERNAL_TOKEN": str,
    "DATABASE_URL": str,
}


NOMBRES = tuple(CAMPOS)


def _spreads(texto: str) -> dict[str, float]:
    try:
        spreads = {str(par): float(valor) for par, valor in json.loads(texto).items()}
    except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as error:
        raise ValueError(f"spreads mal formados, se espera {{\"PAR\": pips}} ({error!r})")
    if not spreads or any(valor <= 0 for valor in spreads.values()):
        raise ValueError("debe haber al menos un par y todos los spreads deben ser positivos")
    return spreads


# Solo los lee el probador: la operativa arranca sin ellos.
CAMPOS_PROBADOR: dict[str, Callable[[str], object]] = {
    "PROBADOR_EQUITY_EUR": _positivo(float),
    "PROBADOR_SPREADS_PIPS": _spreads,
    "PROBADOR_TRAMOS": _positivo(int),
}


NOMBRES_PROBADOR = tuple(CAMPOS_PROBADOR)
