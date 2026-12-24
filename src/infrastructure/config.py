"""Único lugar que lee parámetros. Sin valores por defecto: si falta o no es válido uno, no se arranca."""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

import pandas as pd

from src.application.ciclo import ParCiclo, ParametrosCiclo
from src.application.decision import Configuracion
from src.application.noticias import ParametrosNoticias
from src.application.silencio import ParametrosSilencio
from src.application.ordenes import ParametrosCierre, ParametrosOrden
from src.domain.cuenta import ParametrosCuenta
from src.domain.filtros import (Filtro, FiltroAdx, FiltroAgotamiento, FiltroCaidaSeparacionDI, FiltroHorario,
                                FiltroRsi, FiltroSeparacionDI)
from src.domain.lateral import FiltroLateral, SenalDesplazamiento, SenalMacdPlano, SenalSmaPlana
from src.domain.lectura import ParametrosLectura
from src.domain.riesgo import Par, ParametrosRiesgo
from src.domain.ruptura import ParametrosRuptura
from src.domain.salidas import ParametrosSalida
from src.domain.temporalidad import TEMPORALIDADES


class ConfigError(Exception):
    pass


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


def _horario_valido(desde, hasta) -> bool:
    enteros = all(isinstance(h, int) and not isinstance(h, bool) for h in (desde, hasta))
    return enteros and 0 <= desde < hasta <= _HORAS_DIA


def _horas(texto: str) -> tuple:
    try:
        horas = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(f"lista de horas mal formada ({error!r})")
    validas = isinstance(horas, list) and all(isinstance(h, int) and not isinstance(h, bool) and 0 <= h < _HORAS_DIA
                                              for h in horas)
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


def _entero(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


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


def _pares(texto: str) -> dict[str, EntradaPar]:
    try:
        filas = json.loads(texto)
        pares = {}
        for f in filas:
            if not isinstance(f["habilitado"], bool):
                raise ValueError("habilitado debe ser true o false")
            e = EntradaPar(str(f["simbolo"]), f["habilitado"], float(f["pip_size"]),
                           float(f["tamano_contrato"]), str(f["simbolo_eur"]), f["hora_desde"], f["hora_hasta"])
            if e.pip_size <= 0 or e.tamano_contrato <= 0:
                raise ValueError(f"{e.simbolo}: pip_size y tamano_contrato deben ser positivos")
            if not _horario_valido(e.hora_desde, e.hora_hasta):
                raise ValueError(f"{e.simbolo}: hora_desde y hora_hasta deben ser enteros con 0 <= desde < hasta <= 24")
            pares[e.simbolo] = e
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ValueError(f"lista de pares mal formada ({error!r})")
    return pares


# nombre en el .env → conversor
CAMPOS: dict[str, Callable[[str], object]] = {
    "HISTORICOS_DIR": _carpeta,
    "PERIODO_WILDER": int,
    "DI_SEPARACION_MIN": float,
    "DI_SEPARACION_CAIDA_MAX": float,
    "ADX_MIN": float,
    "RSI_MAX_COMPRA": float,
    "RSI_MIN_VENTA": float,
    "EMA_PERIODO": int,
    "SPREAD_MAX_FRAC_SL": float,
    "AGOTAMIENTO_MAX_ATR": float,
    "LATERAL_VENTANA_HORAS": int,
    "LATERAL_DESPLAZAMIENTO_MAX_ATR": float,
    "MACD_RAPIDA": int,
    "MACD_LENTA": int,
    "MACD_SENAL": int,
    "LATERAL_MACD_HIST_MAX_ATR": float,
    "NIVEL_MARGEN_PIPS": float,
    "COMISION_POR_LOTE_EUR": float,
    "GANANCIA_MIN_EUR": float,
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


def _positivo(convertir: Callable[[str], float]) -> Callable[[str], float]:
    def leer(texto: str) -> float:
        valor = convertir(texto)
        if valor <= 0:
            raise ValueError("debe ser positivo")
        return valor
    return leer


# Solo los lee el probador: la operativa arranca sin ellos.
CAMPOS_PROBADOR: dict[str, Callable[[str], object]] = {
    "PROBADOR_EQUITY_EUR": _positivo(float),
    "PROBADOR_SPREADS_PIPS": _spreads,
    "PROBADOR_TRAMOS": _positivo(int),
}
NOMBRES_PROBADOR = tuple(CAMPOS_PROBADOR)


@dataclass(frozen=True)
class ParametrosProbador:
    equity_eur: float
    spreads_pips: dict      # par -> spread fijo de la prueba, en pips
    tramos: int


@dataclass(frozen=True)
class Config:
    historicos_dir: Path
    lectura: ParametrosLectura
    di_separacion_min: float
    di_separacion_caida_max: float
    adx_min: float
    rsi_max_compra: float
    rsi_min_venta: float
    agotamiento_max_atr: float
    lateral: FiltroLateral
    riesgo: ParametrosRiesgo
    cuenta: ParametrosCuenta
    lote_paso: float
    lote_max: float
    riesgo_pct: float
    bloqueo_min_eur: float
    salida: ParametrosSalida
    tolerancia_pips: float
    temporalidad: str
    velas_h1: int
    velas_h4: int
    ruptura: ParametrosRuptura
    pares: dict
    mt5_puente: str
    mt5_http_url: str
    mt5_http_timeout_s: float
    alerta_ventana_s: float
    reloj_tolerancia_min: float
    cierre_pnl_max_frac_equity: float
    conciliacion_cada_min: float
    conciliacion_gracia_min: float
    noticias_url: str
    noticias_timeout_s: float
    noticias_impactos: tuple
    noticias_ventana_min: float
    noticias_cache_min: float
    noticias_reintento_min: float
    silencio_cada_min: float
    silencio_max_min: float
    mercado_cierre: tuple
    mercado_apertura: tuple
    salud_timeout_s: float
    log_ruta: Path
    log_max_bytes: int
    log_copias: int
    equity_foto_cada_min: float
    registro_diario_ruta: Path
    orden_desvio_max_pips: float
    orden_duplicada_max_pips: float
    orden_edad_max_h: float
    api_host: str
    api_puerto: int
    internal_token: str
    database_url: str

    def par(self, simbolo: str) -> Par:
        """Par operable: sale de la tabla de pares y de los parámetros globales. KeyError si no existe."""
        e = self.pares[simbolo]
        return Par(e.simbolo, e.pip_size, e.tamano_contrato, self.lote_paso, self.lote_max,
                   self.riesgo_pct, self.bloqueo_min_eur)

    def filtros_par(self, simbolo: str) -> tuple[Filtro, ...]:
        """Filtros de apertura del par, en el orden de los motivos: su horario y los límites globales.
        KeyError si no existe."""
        e = self.pares[simbolo]
        return (self.lateral, FiltroSeparacionDI(self.di_separacion_min),
                FiltroCaidaSeparacionDI(self.di_separacion_caida_max), FiltroAdx(self.adx_min),
                FiltroHorario(e.hora_desde, e.hora_hasta),
                FiltroAgotamiento(self.agotamiento_max_atr), FiltroRsi(self.rsi_max_compra, self.rsi_min_venta))

    def parametros_cierre(self) -> ParametrosCierre:
        pips = {s: par.configuracion.par.pip_size for s, par in self.pares_ciclo().items()}
        return ParametrosCierre(self.riesgo.comision_por_lote_eur, self.cierre_pnl_max_frac_equity, pips)

    def parametros_noticias(self) -> ParametrosNoticias:
        return ParametrosNoticias(self.noticias_impactos, self.noticias_ventana_min, self.noticias_cache_min,
                                  self.noticias_reintento_min)

    def parametros_orden(self) -> ParametrosOrden:
        return ParametrosOrden(self.orden_desvio_max_pips, self.orden_duplicada_max_pips, self.orden_edad_max_h)

    def parametros_silencio(self) -> ParametrosSilencio:
        return ParametrosSilencio(self.silencio_max_min, self.mercado_cierre, self.mercado_apertura)

    def parametros_ciclo(self) -> ParametrosCiclo:
        velas = {"H1": self.velas_h1, "H4": self.velas_h4}
        return ParametrosCiclo(TEMPORALIDADES[self.temporalidad], velas[self.temporalidad], self.velas_h4, self.ruptura)

    def pares_ciclo(self) -> dict[str, ParCiclo]:
        """Cada par del ciclo de decisión: sus parámetros de decisión, su símbolo de conversión y si está habilitado."""
        return {s: ParCiclo(Configuracion(self.par(s), self.riesgo, self.filtros_par(s), self.cuenta, self.lectura),
                          e.simbolo_eur, e.habilitado)
                for s, e in self.pares.items()}


def leer_env(ruta: Path) -> dict[str, str]:
    valores = {}
    for linea in ruta.read_text().splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        nombre, valor = linea.split("=", 1)
        valores[nombre.strip()] = valor.strip().strip("\"'")
    return valores


def _leer_campos(campos: Mapping[str, Callable[[str], object]], entorno: Mapping[str, str]) -> dict:
    valores, errores = {}, []
    for nombre, convertir in campos.items():
        texto = entorno.get(nombre, "").strip()
        if not texto:
            errores.append(f"{nombre}: falta")
            continue
        try:
            valores[nombre] = convertir(texto)
        except ValueError as error:
            errores.append(f"{nombre}: {error}")
    if errores:
        raise ConfigError("; ".join(errores))
    return valores


def cargar_probador(entorno: Mapping[str, str]) -> ParametrosProbador:
    v = _leer_campos(CAMPOS_PROBADOR, entorno)
    return ParametrosProbador(v["PROBADOR_EQUITY_EUR"], v["PROBADOR_SPREADS_PIPS"], v["PROBADOR_TRAMOS"])


def cargar(entorno: Mapping[str, str]) -> Config:
    v = _leer_campos(CAMPOS, entorno)
    return Config(
        historicos_dir=v["HISTORICOS_DIR"],
        lectura=ParametrosLectura(
            periodo_wilder=v["PERIODO_WILDER"], ema_periodo=v["EMA_PERIODO"], macd_rapida=v["MACD_RAPIDA"],
            macd_lenta=v["MACD_LENTA"], macd_senal=v["MACD_SENAL"], sma_periodo=v["LATERAL_SMA_PERIODO"],
            ventana_horas=v["LATERAL_VENTANA_HORAS"]),
        di_separacion_min=v["DI_SEPARACION_MIN"], di_separacion_caida_max=v["DI_SEPARACION_CAIDA_MAX"],
        adx_min=v["ADX_MIN"], rsi_max_compra=v["RSI_MAX_COMPRA"], rsi_min_venta=v["RSI_MIN_VENTA"],
        agotamiento_max_atr=v["AGOTAMIENTO_MAX_ATR"],
        lateral=FiltroLateral(
            (SenalDesplazamiento(v["LATERAL_DESPLAZAMIENTO_MAX_ATR"]), SenalMacdPlano(v["LATERAL_MACD_HIST_MAX_ATR"]),
             SenalSmaPlana(v["LATERAL_SMA_PENDIENTE_MAX_ATR"])),
            senales_min=v["LATERAL_SENALES_MIN"]),
        riesgo=ParametrosRiesgo(
            nivel_margen_pips=v["NIVEL_MARGEN_PIPS"], comision_por_lote_eur=v["COMISION_POR_LOTE_EUR"],
            ganancia_min_eur=v["GANANCIA_MIN_EUR"], sl_min_pips=v["SL_MIN_PIPS"], sl_max_pips=v["SL_MAX_PIPS"],
            sl_atr_tope=v["SL_ATR_TOPE"],
            nivel_min_pips=v["NIVEL_MIN_PIPS"], nivel_atr=v["NIVEL_ATR"],
            ventana_niveles=v["VENTANA_NIVELES"], swing_lado=v["SWING_LADO"],
            spread_max_frac_sl=v["SPREAD_MAX_FRAC_SL"]),
        cuenta=ParametrosCuenta(
            perdida_diaria_max_frac=v["PERDIDA_DIARIA_MAX_FRAC"], caida_max_frac=v["CAIDA_MAX_FRAC"],
            max_posiciones_par=v["MAX_POSICIONES_PAR"], max_posiciones_total=v["MAX_POSICIONES_TOTAL"],
            max_misma_direccion=v["MAX_MISMA_DIRECCION"], riesgo_total_max_frac=v["RIESGO_TOTAL_MAX_FRAC"]),
        lote_paso=v["LOTE_PASO"], lote_max=v["LOTE_MAX"], riesgo_pct=v["RIESGO_PCT"],
        bloqueo_min_eur=v["BLOQUEO_MIN_EUR"],
        salida=ParametrosSalida(
            disparo_eur=v["BLOQUEO_DISPARO_EUR"], temprano_frac=v["BLOQUEO_TEMPRANO_FRAC"],
            temprano_eur=v["BLOQUEO_TEMPRANO_EUR"], trail_frac=v["TRAIL_FRAC"], trail_min_pips=v["TRAIL_MIN_PIPS"],
            trail_atr_mult=v["TRAIL_ATR_MULT"]),
        tolerancia_pips=v["TOLERANCIA_PIPS"],
        temporalidad=v["TEMPORALIDAD"], velas_h1=v["VELAS_H1"], velas_h4=v["VELAS_H4"],
        ruptura=ParametrosRuptura(
            velas=v["RUPTURA_VELAS"], horas=v["RUPTURA_HORAS"], entrada_min=v["RUPTURA_ENTRADA_MIN"],
            sl_atr=v["RUPTURA_SL_ATR"], tp_atr=v["RUPTURA_TP_ATR"]),
        pares=v["PAIRS"], mt5_puente=v["MT5_PUENTE"], mt5_http_url=v["MT5_HTTP_URL"], mt5_http_timeout_s=v["MT5_HTTP_TIMEOUT_S"],
        alerta_ventana_s=v["ALERTA_VENTANA_S"], reloj_tolerancia_min=v["RELOJ_TOLERANCIA_MIN"],
        cierre_pnl_max_frac_equity=v["CIERRE_PNL_MAX_FRAC_EQUITY"],
        conciliacion_cada_min=v["CONCILIACION_CADA_MIN"], conciliacion_gracia_min=v["CONCILIACION_GRACIA_MIN"],
        noticias_url=v["NOTICIAS_URL"], noticias_timeout_s=v["NOTICIAS_TIMEOUT_S"],
        noticias_impactos=v["NOTICIAS_IMPACTOS"], noticias_ventana_min=v["NOTICIAS_VENTANA_MIN"],
        noticias_cache_min=v["NOTICIAS_CACHE_MIN"], noticias_reintento_min=v["NOTICIAS_REINTENTO_MIN"],
        silencio_cada_min=v["SILENCIO_CADA_MIN"], silencio_max_min=v["SILENCIO_MAX_MIN"],
        mercado_cierre=v["MERCADO_CIERRE"], mercado_apertura=v["MERCADO_APERTURA"], salud_timeout_s=v["SALUD_TIMEOUT_S"],
        log_ruta=v["LOG_RUTA"], log_max_bytes=v["LOG_MAX_BYTES"], log_copias=v["LOG_COPIAS"],
        equity_foto_cada_min=v["EQUITY_FOTO_CADA_MIN"], registro_diario_ruta=v["REGISTRO_DIARIO_RUTA"],
        orden_desvio_max_pips=v["ORDEN_DESVIO_MAX_PIPS"], orden_duplicada_max_pips=v["ORDEN_DUPLICADA_MAX_PIPS"],
        orden_edad_max_h=v["ORDEN_EDAD_MAX_H"],
        api_host=v["API_HOST"], api_puerto=v["API_PORT"],
        internal_token=v["INTERNAL_TOKEN"], database_url=v["DATABASE_URL"],
    )
