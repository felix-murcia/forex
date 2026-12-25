"""Dobles de prueba compartidos: repositorio y puente de mercado en memoria."""
import numpy as np
import pandas as pd

from src.application.ciclo import ParCiclo, ParametrosCiclo
from src.application.decision import Configuracion
from dataclasses import astuple

from src.application.puertos import Cotizacion
from src.domain.cuenta import ParametrosCuenta
from src.domain.filtros import (FiltroAdx, FiltroAgotamiento, FiltroCaidaSeparacionDI, FiltroHorario,
                                FiltroRecorrido, FiltroRsi, FiltroSeparacionDI)
from src.domain.lateral import FiltroLateral, SenalDesplazamiento, SenalMacdPlano, SenalSmaPlana
from src.domain.lectura import ParametrosLectura
from src.domain.riesgo import ParametrosRiesgo, Par
from src.domain.ruptura import ParametrosRuptura
from src.domain.simulador import Punto
from src.domain.temporalidad import TEMPORALIDADES

PAR = Par("EURUSD", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
PAR_CHF = Par("USDCHF", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
RIESGO = ParametrosRiesgo(3.0, 5.0, 3.0, 0.0, 1000.0, 100.0, 5.0, 0.75, 120, 2, 100.0, 0.0)   # topes del SL, del spread y del ratio TP/SL abiertos
CUENTA = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 1.0)
LECTURA = ParametrosLectura(periodo_wilder=14, ema_periodo=20, macd_rapida=12, macd_lenta=26, macd_senal=9,
                            sma_periodo=20, ventana_horas=24)
LATERAL = FiltroLateral((SenalDesplazamiento(1.5), SenalMacdPlano(0.15), SenalSmaPlana(0.5)), senales_min=2)


def filtros(desde=0, hasta=24, agotamiento_max_atr=100.0, di_separacion_min=0.0, di_caida_max=100.0, adx_min=0.0,
            rsi_max_compra=1.0, rsi_min_venta=0.0, recorrido_max_atr=100.0):
    """Los filtros de la operativa en su orden; por defecto, abiertos salvo el lateral."""
    return (LATERAL, FiltroSeparacionDI(di_separacion_min), FiltroCaidaSeparacionDI(di_caida_max), FiltroAdx(adx_min),
            FiltroHorario(desde, hasta),
            FiltroAgotamiento(agotamiento_max_atr), FiltroRecorrido(recorrido_max_atr),
            FiltroRsi(rsi_max_compra, rsi_min_venta))


ABIERTO = filtros()
# Oscilación dominante sobre una tendencia suave: cruces de DI y soportes y resistencias a los dos lados.
ONDAS = 1.1 + 0.00015 * np.arange(160) + 0.004 * np.sin(np.arange(160) / 3 + 5.6)
SIN_RUPTURA = ParametrosRuptura(velas=55, horas=(), entrada_min=60, sl_atr=2.0, tp_atr=2.0)   # nunca hay ventana
VELAS = ParametrosCiclo(TEMPORALIDADES["H1"], 500, 200, SIN_RUPTURA)


def configuracion(par=PAR, cuenta=CUENTA, bloqueo=None):
    return Configuracion(par=par, riesgo=RIESGO, filtros=ABIERTO, cuenta=cuenta, lectura=LECTURA,
                         bloqueo_perdida=bloqueo)


def pares(cuenta=CUENTA, habilitado=True, bloqueo=None):
    return {"EURUSD": ParCiclo(configuracion(PAR, cuenta, bloqueo), "EURUSD", habilitado),
            "USDCHF": ParCiclo(configuracion(PAR_CHF, cuenta, bloqueo), "EURCHF", True)}




def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def agrupar(df, regla):
    return df.resample(regla).agg({"high": "max", "low": "min", "close": "last"}).dropna()


class PuenteFalso:
    def __init__(self, cierres, equity=1000.0, posiciones=(), balance=None):
        self.h1, self.equity, self.pos, self.llamadas = h1(cierres), equity, list(posiciones), []
        self.balance = equity if balance is None else balance

    async def velas(self, simbolo, timeframe, cantidad):
        self.llamadas.append(("velas", simbolo, timeframe))
        base = self.h1 if timeframe == "H1" else agrupar(self.h1, {"H4": "4h", "D1": "1D"}[timeframe])
        return base.iloc[-cantidad:]

    async def cuenta(self):
        self.llamadas.append(("cuenta",))
        return self.equity, self.balance

    async def posiciones(self):
        self.llamadas.append(("posiciones",))
        return self.pos


class RepoFalso:
    def __init__(self, estado=None, offset=None):
        self.estado, self.auditoria = estado, []
        self.offset, self.offsets = offset, []
        self.confirmadas, self.vivas, self.rechazadas, self.cotizaciones = [], [], [], {}
        self.ultimo_ciclo, self.fotos, self.consultas_equity = None, [], []
        self.cierres_del_dia, self.equity_del_dia, self.perdidas = {}, None, {}
        self.ordenes, self.cierres, self.cerradas, self.volumenes, self.deals = [], [], [], {}, set()

    async def ultima_perdida(self, simbolo):
        self.consultas_perdida = getattr(self, "consultas_perdida", []) + [simbolo]
        return self.perdidas.get(simbolo)

    async def leer_estado_cuenta(self):
        return self.estado

    async def guardar_estado_cuenta(self, dia, inicio, maxima):
        self.estado = (dia, inicio, maxima)

    async def auditar(self, ciclo, evento, datos):
        self.auditoria.append((ciclo, evento, datos))

    async def leer_offset_reloj(self):
        return self.offset

    async def guardar_offset_reloj(self, horas, fuente):
        self.offset = horas
        self.offsets.append((horas, fuente))

    async def existe_orden_ciclo(self, ciclo):
        return any(o[0] == ciclo for o in self.ordenes)

    async def registrar_orden(self, o):
        self.ordenes.append(astuple(o))
        return len(self.ordenes)

    async def volumen_orden(self, id_orden):
        return self.volumenes.get(id_orden)

    async def cerrar_orden(self, id_orden):
        self.cerradas.append(id_orden)

    async def ordenes_abiertas(self):
        return self.vivas

    async def cierres_ausentes_auditados(self):
        """Como el repositorio real: las órdenes ya auditadas como cierre ausente."""
        return {d["order_db_id"] for _, e, d in self.auditoria if e == "cierre_ausente"}

    async def ultimo_ciclo_s(self):
        return self.ultimo_ciclo

    async def ping(self):
        return None

    async def foto_equity(self, equity, balance, flotante):
        self.fotos.append((equity, balance, flotante))

    async def cierres_dia(self, dia):
        return self.cierres_del_dia.get(dia, [])

    async def equity_dia(self, desde_utc_s, hasta_utc_s):
        self.consultas_equity.append((desde_utc_s, hasta_utc_s))
        return self.equity_del_dia

    async def cotizacion_ciclo(self, ciclo):
        """Como el repositorio real: la que auditó /predict en ese ciclo."""
        datos = [d for c, e, d in self.auditoria if c == ciclo and e == "ai_predict_cycle" and "bid" in d]
        return Cotizacion(datos[-1]["bid"], datos[-1]["ask"], datos[-1]["mt5_time"]) if datos else None

    async def entradas_vivas(self, simbolo, edad_max_h):
        cerradas = set(self.cerradas) | set(self.rechazadas)
        return [o[3] for i, o in enumerate(self.ordenes) if o[1] == simbolo and i + 1 not in cerradas]

    async def cotizacion_orden(self, id_orden):
        return self.cotizaciones.get(id_orden)

    async def rechazar_orden_ciclo(self, ciclo):
        ids = [i + 1 for i, o in enumerate(self.ordenes) if o[0] == ciclo and i + 1 not in self.rechazadas]
        self.rechazadas += ids
        return ids

    async def confirmar_orden(self, id_orden, id_mt5, id_posicion):
        self.confirmadas.append((id_orden, id_mt5, id_posicion))

    async def registrar_cierre(self, **c):
        if c["deal_ticket"] in self.deals:
            return False
        self.deals.add(c["deal_ticket"])
        self.cierres.append(c)
        return True


def ahora_tras(n):
    """Segundo (reloj del bróker) 5 minutos después de abrir la vela n+1: las n primeras están cerradas."""
    return (pd.Timestamp("2026-01-05 00:00") + pd.Timedelta(hours=n, minutes=5)).timestamp()


def puntos_al_cierre(barras):
    """Un punto por vela cerrada: se decide a su cierre y se entra en la apertura de la siguiente."""
    paso = float(barras["t"][1] - barras["t"][0])
    return [Punto(float(barras["t"][i] + paso), float(barras["t"][i + 1]), float(barras["o"][i + 1]), i)
            for i in range(len(barras["t"]) - 1)]


class AlertasFalsas:
    """Alertas recogidas en una lista: (nivel, componente, mensaje)."""

    def __init__(self):
        self.avisos = []

    def avisar(self, nivel, componente, mensaje):
        self.avisos.append((nivel, componente, mensaje))


class VigiaInerte:
    """Vigía del reloj que no mira nada: para tests que no tratan del reloj."""

    async def __call__(self, hora_broker_s):
        return None


VIGIA_INERTE = VigiaInerte()


async def sin_noticias(simbolo):
    return None


def casos_ea(repo, puente, alertas, vigia, p_cierre, p_orden, mapa=None, params=None, noticias=None):
    """Los casos de uso del EA montados como en `arranque.montar`, con los dobles de prueba."""
    from functools import partial
    from src.application.ciclo import Ciclo
    from src.application.ordenes import aprobar_orden, registrar_cierre, registrar_decision_ea
    from src.infrastructure.api.app import CasosEa
    mapa = mapa or pares()
    return CasosEa(vigia, Ciclo(repo, puente, noticias or sin_noticias, mapa, params or VELAS),
                   partial(aprobar_orden, repo, puente, mapa, p_orden),
                   partial(registrar_cierre, repo, puente, alertas, p_cierre),
                   partial(registrar_decision_ea, repo, alertas))
