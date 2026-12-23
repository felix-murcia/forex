"""Dobles de prueba compartidos: repositorio y puente de mercado en memoria."""
import numpy as np
import pandas as pd

from src.application.ciclo import ParCiclo, ParametrosCiclo
from src.application.decision import Configuracion
from src.domain.cuenta import ParametrosCuenta
from src.domain.filtros import ParametrosFiltros
from src.domain.lateral import ParametrosLateral
from src.domain.riesgo import ParametrosRiesgo, Par
from src.domain.temporalidad import TEMPORALIDADES

PAR = Par("EURUSD", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
PAR_CHF = Par("USDCHF", 0.0001, 100000, 0.01, 0.5, 0.01, 4.0)
RIESGO = ParametrosRiesgo(3.0, 5.0, 3.0, 0.0, 1000.0, 100.0, 5.0, 0.75, 120, 2)   # topes del SL abiertos
ABIERTO = ParametrosFiltros(hora_desde=0, hora_hasta=24, spread_max_pips=100.0, rsi_max_compra=100.0,
                            rsi_min_venta=0.0, agotamiento_max_atr=100.0,
                            adx_min=0.0)
CUENTA = ParametrosCuenta(0.05, 1.0, 1, 5, 5, 1.0)
LATERAL = ParametrosLateral(14, 24, 1.5, 0.25, 20, 2.0, 0.8, 0.015, 12, 26, 9, 0.0002, 20, 0.5, 5)
# Oscilación dominante sobre una tendencia suave: cruces de DI y soportes y resistencias a los dos lados.
ONDAS = 1.1 + 0.00015 * np.arange(160) + 0.004 * np.sin(np.arange(160) / 3 + 5.6)
VELAS = ParametrosCiclo(TEMPORALIDADES["H1"], 500)


def configuracion(par=PAR, cuenta=CUENTA):
    return Configuracion(par=par, riesgo=RIESGO, filtros=ABIERTO, cuenta=cuenta, lateral=LATERAL,
                         periodo_wilder=14, ema_periodo=20,
                         gatillo_ventana_velas=1000,   # ventana amplia y sin DI mínimo: estos escenarios
                         gatillo_di_min=0.0)           # prueban la cadena, no el gatillo


def pares(cuenta=CUENTA, habilitado=True):
    return {"EURUSD": ParCiclo(configuracion(PAR, cuenta), "EURUSD", habilitado),
            "USDCHF": ParCiclo(configuracion(PAR_CHF, cuenta), "EURCHF", True)}




def h1(cierres):
    indice = pd.date_range("2026-01-05 00:00", periods=len(cierres), freq="1h")
    c = pd.Series(cierres, index=indice, dtype=float)
    return pd.DataFrame({"high": c + 0.0005, "low": c - 0.0005, "close": c})


def agrupar(df, regla):
    return df.resample(regla).agg({"high": "max", "low": "min", "close": "last"}).dropna()


class PuenteFalso:
    def __init__(self, cierres, equity=1000.0, posiciones=()):
        self.h1, self.equity, self.pos, self.llamadas = h1(cierres), equity, list(posiciones), []

    async def velas(self, simbolo, timeframe, cantidad):
        self.llamadas.append(("velas", simbolo, timeframe))
        base = self.h1 if timeframe == "H1" else agrupar(self.h1, {"H4": "4h", "D1": "1D"}[timeframe])
        return base.iloc[-cantidad:]

    async def cuenta(self):
        self.llamadas.append(("cuenta",))
        return self.equity, self.equity

    async def posiciones(self):
        self.llamadas.append(("posiciones",))
        return self.pos


class RepoFalso:
    def __init__(self, estado=None):
        self.estado, self.auditoria = estado, []
        self.ordenes, self.cierres, self.cerradas, self.volumenes, self.deals = [], [], [], {}, set()

    async def leer_estado_cuenta(self):
        return self.estado

    async def guardar_estado_cuenta(self, dia, inicio, maxima):
        self.estado = (dia, inicio, maxima)

    async def auditar(self, ciclo, evento, datos):
        self.auditoria.append((ciclo, evento, datos))

    async def existe_orden_ciclo(self, ciclo):
        return any(o[0] == ciclo for o in self.ordenes)

    async def registrar_orden(self, ciclo, simbolo, tipo, entrada, sl, tp, volumen):
        self.ordenes.append((ciclo, simbolo, tipo, entrada, sl, tp, volumen))
        return len(self.ordenes)

    async def volumen_orden(self, id_orden):
        return self.volumenes.get(id_orden)

    async def cerrar_orden(self, id_orden):
        self.cerradas.append(id_orden)

    async def registrar_cierre(self, **c):
        if c["deal_ticket"] in self.deals:
            return False
        self.deals.add(c["deal_ticket"])
        self.cierres.append(c)
        return True


def ahora_tras(n):
    """Segundo (reloj del bróker) 5 minutos después de abrir la vela n+1: las n primeras están cerradas."""
    return (pd.Timestamp("2026-01-05 00:00") + pd.Timedelta(hours=n, minutes=5)).timestamp()
