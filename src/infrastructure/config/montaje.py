"""`Config` y su montaje desde los campos leídos del `.env`."""
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from src.application.ciclo import ParCiclo, ParametrosCiclo
from src.application.decision import Configuracion
from src.application.noticias import ParametrosNoticias
from src.application.silencio import ParametrosSilencio
from src.application.ordenes import ParametrosCierre, ParametrosOrden
from src.domain.bloqueo_perdida import BloqueoPerdida
from src.domain.cuenta import ParametrosCuenta
from src.domain.filtros import (Filtro, FiltroAdx, FiltroAgotamiento, FiltroCaidaSeparacionDI, FiltroHorario,
                                FiltroRecorrido, FiltroRsi, FiltroSeparacionDI)
from src.domain.lateral import FiltroLateral, SenalDesplazamiento, SenalMacdPlano, SenalSmaPlana
from src.domain.lectura import ParametrosLectura
from src.domain.riesgo import Par, ParametrosRiesgo
from src.domain.ruptura import ParametrosRuptura
from src.domain.salidas import ParametrosSalida
from src.domain.temporalidad import TEMPORALIDADES
from src.infrastructure.config.campos import CAMPOS, CAMPOS_PROBADOR
from src.infrastructure.config.entorno import leer_campos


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
    bloqueo_tras_perdida: bool
    bloqueo_tras_perdida_velas: int
    agotamiento_max_atr: float
    recorrido_max_atr: float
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
                FiltroAgotamiento(self.agotamiento_max_atr), FiltroRecorrido(self.recorrido_max_atr),
                FiltroRsi(self.rsi_max_compra, self.rsi_min_venta))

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
        bloqueo = self.bloqueo_perdida()
        return {s: ParCiclo(Configuracion(self.par(s), self.riesgo, self.filtros_par(s), self.cuenta, self.lectura,
                                          bloqueo), e.simbolo_eur, e.habilitado)
                for s, e in self.pares.items()}

    def bloqueo_perdida(self) -> Optional[BloqueoPerdida]:
        """El bloqueo tras pérdida en velas de la temporalidad de operar; None si está apagado."""
        if not self.bloqueo_tras_perdida:
            return None
        return BloqueoPerdida(self.bloqueo_tras_perdida_velas, TEMPORALIDADES[self.temporalidad].duracion)


def cargar_probador(entorno: Mapping[str, str]) -> ParametrosProbador:
    v = leer_campos(CAMPOS_PROBADOR, entorno)
    return ParametrosProbador(v["PROBADOR_EQUITY_EUR"], v["PROBADOR_SPREADS_PIPS"], v["PROBADOR_TRAMOS"])


def _lectura(v: dict) -> ParametrosLectura:
    return ParametrosLectura(
        periodo_wilder=v["PERIODO_WILDER"], ema_periodo=v["EMA_PERIODO"], macd_rapida=v["MACD_RAPIDA"],
        macd_lenta=v["MACD_LENTA"], macd_senal=v["MACD_SENAL"], sma_periodo=v["LATERAL_SMA_PERIODO"],
        ventana_horas=v["LATERAL_VENTANA_HORAS"])


def _lateral(v: dict) -> FiltroLateral:
    return FiltroLateral(
        (SenalDesplazamiento(v["LATERAL_DESPLAZAMIENTO_MAX_ATR"]), SenalMacdPlano(v["LATERAL_MACD_HIST_MAX_ATR"]),
         SenalSmaPlana(v["LATERAL_SMA_PENDIENTE_MAX_ATR"])),
        senales_min=v["LATERAL_SENALES_MIN"])


def _riesgo(v: dict) -> ParametrosRiesgo:
    return ParametrosRiesgo(
        nivel_margen_pips=v["NIVEL_MARGEN_PIPS"], comision_por_lote_eur=v["COMISION_POR_LOTE_EUR"],
        ganancia_min_eur=v["GANANCIA_MIN_EUR"], sl_min_pips=v["SL_MIN_PIPS"], sl_max_pips=v["SL_MAX_PIPS"],
        sl_atr_tope=v["SL_ATR_TOPE"],
        nivel_min_pips=v["NIVEL_MIN_PIPS"], nivel_atr=v["NIVEL_ATR"],
        ventana_niveles=v["VENTANA_NIVELES"], swing_lado=v["SWING_LADO"],
        spread_max_frac_sl=v["SPREAD_MAX_FRAC_SL"], ratio_tp_sl_min=v["RATIO_TP_SL_MIN"])


def _cuenta(v: dict) -> ParametrosCuenta:
    return ParametrosCuenta(
        perdida_diaria_max_frac=v["PERDIDA_DIARIA_MAX_FRAC"], caida_max_frac=v["CAIDA_MAX_FRAC"],
        max_posiciones_par=v["MAX_POSICIONES_PAR"], max_posiciones_total=v["MAX_POSICIONES_TOTAL"],
        max_misma_direccion=v["MAX_MISMA_DIRECCION"], riesgo_total_max_frac=v["RIESGO_TOTAL_MAX_FRAC"])


def _salida(v: dict) -> ParametrosSalida:
    return ParametrosSalida(
        disparo_eur=v["BLOQUEO_DISPARO_EUR"], temprano_frac=v["BLOQUEO_TEMPRANO_FRAC"],
        temprano_eur=v["BLOQUEO_TEMPRANO_EUR"], trail_frac=v["TRAIL_FRAC"], trail_min_pips=v["TRAIL_MIN_PIPS"],
        trail_atr_mult=v["TRAIL_ATR_MULT"])


def _ruptura(v: dict) -> ParametrosRuptura:
    return ParametrosRuptura(
        velas=v["RUPTURA_VELAS"], horas=v["RUPTURA_HORAS"], entrada_min=v["RUPTURA_ENTRADA_MIN"],
        sl_atr=v["RUPTURA_SL_ATR"], tp_atr=v["RUPTURA_TP_ATR"])


# atributo de `Config` -> nombre en el `.env`, para los valores que pasan tal cual
DIRECTOS = {
    "historicos_dir": "HISTORICOS_DIR",
    "di_separacion_min": "DI_SEPARACION_MIN",
    "di_separacion_caida_max": "DI_SEPARACION_CAIDA_MAX",
    "adx_min": "ADX_MIN",
    "rsi_max_compra": "RSI_MAX_COMPRA",
    "rsi_min_venta": "RSI_MIN_VENTA",
    "bloqueo_tras_perdida": "BLOQUEO_TRAS_PERDIDA",
    "bloqueo_tras_perdida_velas": "BLOQUEO_TRAS_PERDIDA_VELAS",
    "agotamiento_max_atr": "AGOTAMIENTO_MAX_ATR",
    "recorrido_max_atr": "RECORRIDO_MAX_ATR",
    "lote_paso": "LOTE_PASO",
    "lote_max": "LOTE_MAX",
    "riesgo_pct": "RIESGO_PCT",
    "bloqueo_min_eur": "BLOQUEO_MIN_EUR",
    "tolerancia_pips": "TOLERANCIA_PIPS",
    "temporalidad": "TEMPORALIDAD",
    "velas_h1": "VELAS_H1",
    "velas_h4": "VELAS_H4",
    "pares": "PAIRS",
    "mt5_puente": "MT5_PUENTE",
    "mt5_http_url": "MT5_HTTP_URL",
    "mt5_http_timeout_s": "MT5_HTTP_TIMEOUT_S",
    "alerta_ventana_s": "ALERTA_VENTANA_S",
    "reloj_tolerancia_min": "RELOJ_TOLERANCIA_MIN",
    "cierre_pnl_max_frac_equity": "CIERRE_PNL_MAX_FRAC_EQUITY",
    "conciliacion_cada_min": "CONCILIACION_CADA_MIN",
    "conciliacion_gracia_min": "CONCILIACION_GRACIA_MIN",
    "noticias_url": "NOTICIAS_URL",
    "noticias_timeout_s": "NOTICIAS_TIMEOUT_S",
    "noticias_impactos": "NOTICIAS_IMPACTOS",
    "noticias_ventana_min": "NOTICIAS_VENTANA_MIN",
    "noticias_cache_min": "NOTICIAS_CACHE_MIN",
    "noticias_reintento_min": "NOTICIAS_REINTENTO_MIN",
    "silencio_cada_min": "SILENCIO_CADA_MIN",
    "silencio_max_min": "SILENCIO_MAX_MIN",
    "mercado_cierre": "MERCADO_CIERRE",
    "mercado_apertura": "MERCADO_APERTURA",
    "salud_timeout_s": "SALUD_TIMEOUT_S",
    "log_ruta": "LOG_RUTA",
    "log_max_bytes": "LOG_MAX_BYTES",
    "log_copias": "LOG_COPIAS",
    "equity_foto_cada_min": "EQUITY_FOTO_CADA_MIN",
    "registro_diario_ruta": "REGISTRO_DIARIO_RUTA",
    "orden_desvio_max_pips": "ORDEN_DESVIO_MAX_PIPS",
    "orden_duplicada_max_pips": "ORDEN_DUPLICADA_MAX_PIPS",
    "orden_edad_max_h": "ORDEN_EDAD_MAX_H",
    "api_host": "API_HOST",
    "api_puerto": "API_PORT",
    "internal_token": "INTERNAL_TOKEN",
    "database_url": "DATABASE_URL",
}


def cargar(entorno: Mapping[str, str]) -> Config:
    """La raíz de composición de la configuración: el único sitio que monta lectura, filtros, riesgo y salidas."""
    v = leer_campos(CAMPOS, entorno)
    return Config(lectura=_lectura(v), lateral=_lateral(v), riesgo=_riesgo(v), cuenta=_cuenta(v), salida=_salida(v),
                  ruptura=_ruptura(v), **{campo: v[nombre] for campo, nombre in DIRECTOS.items()})
