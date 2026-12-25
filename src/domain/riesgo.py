"""Riesgo por operación: stop, objetivo, lote por riesgo y contrato de dinero (I1, I2, I3)."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from src.domain.niveles import Busqueda, Niveles, nivel_mas_cercano


@dataclass(frozen=True)
class Par:
    simbolo: str
    pip_size: float
    tamano_contrato: float
    lote_paso: float
    lote_max: float
    riesgo_pct: float          # fracción del equity que se arriesga por operación
    bloqueo_min_eur: float     # I2: el riesgo no baja de este importe


@dataclass(frozen=True)
class ParametrosRiesgo:
    nivel_margen_pips: float   # el SL va estos pips tras su nivel y el TP estos pips antes del suyo
    comision_por_lote_eur: float
    ganancia_min_eur: float
    sl_min_pips: float
    sl_max_pips: float
    sl_atr_tope: float         # el SL no pasa de esto x ATR
    nivel_min_pips: float
    nivel_atr: float           # un nivel cuenta a partir de esto x ATR
    ventana_niveles: int
    swing_lado: int
    spread_max_frac_sl: float  # el spread no puede pasar de esta fracción del SL
    ratio_tp_sl_min: float     # el TP no baja de esto x SL (0 no limita); `preparar_atr` no lo aplica


@dataclass(frozen=True)
class Entrada:
    direccion: int                  # 1 compra, -1 venta
    precio: float                   # ask si compra, bid si vende
    spread_pips: Optional[float]


@dataclass(frozen=True)
class Cuenta:
    equity: float
    divisa_por_eur: float           # unidades de la divisa de cotización por 1 EUR


@dataclass(frozen=True)
class Distancias:
    sl_pips: float
    tp_pips: float


@dataclass(frozen=True)
class Operacion:
    ok: bool
    motivo: str = ""
    lotes: float = 0.0
    sl_pips: float = 0.0
    tp_pips: float = 0.0
    precio_sl: float = 0.0
    precio_tp: float = 0.0
    riesgo_eur: float = 0.0
    ganancia_neta_eur: float = 0.0


def valor_pip_eur(par: Par, divisa_por_eur: float) -> float:
    """Valor de 1 pip de 1 lote en euros; `divisa_por_eur` = unidades de la divisa de cotización por 1 EUR."""
    return par.pip_size * par.tamano_contrato / divisa_por_eur


def _lotes_por_riesgo(riesgo_max_eur: float, sl_pips: float, ppl_eur: float, par: Par) -> float:
    bruto = min(par.lote_max, riesgo_max_eur / (sl_pips * ppl_eur))
    pasos = Decimal(repr(bruto)) // Decimal(repr(par.lote_paso))
    return float(pasos * Decimal(repr(par.lote_paso)))


def preparar(par: Par, p: ParametrosRiesgo, e: Entrada, k: Cuenta, n: Niveles) -> Operacion:
    """Stop y objetivo en los soportes y resistencias más cercanos (a 0,75 ATR o más): el SL `nivel_margen_pips` tras
    su nivel y el TP otros tantos antes del suyo; nunca se inventan. El TP no baja de `ratio_tp_sl_min` veces el SL y
    el spread no pasa de `spread_max_frac_sl` del SL. Lote por riesgo. Si algún invariante no se cumple, no se abre y
    se dice por qué."""
    atr_pips = n.atr / par.pip_size
    busqueda = Busqueda(max(p.nivel_atr * atr_pips, p.nivel_min_pips) * par.pip_size, p.swing_lado, p.ventana_niveles)
    cerca = lambda arriba: nivel_mas_cercano(n, arriba, e.precio, busqueda)
    objetivo = cerca(e.direccion > 0)
    if objetivo is None:
        return Operacion(False, "sin_nivel_objetivo")
    stop = cerca(e.direccion < 0)
    if stop is None:
        return Operacion(False, "sin_nivel_stop")
    sl_pips = abs(e.precio - stop) / par.pip_size + p.nivel_margen_pips
    if not p.sl_min_pips <= sl_pips <= min(p.sl_max_pips, p.sl_atr_tope * atr_pips):
        return Operacion(False, "stop_fuera_de_topes")
    tp_pips = abs(objetivo - e.precio) / par.pip_size - p.nivel_margen_pips
    if tp_pips < p.ratio_tp_sl_min * sl_pips:
        return Operacion(False, "ratio_tp_sl_bajo")
    return _con_dinero(par, p, e, k, Distancias(sl_pips, tp_pips))


def preparar_atr(par: Par, p: ParametrosRiesgo, e: Entrada, k: Cuenta, d: Distancias) -> Operacion:
    """Stop y objetivo fijos que da quien llama (en pips), sin topes del SL por pips. Lote por riesgo y los mismos
    invariantes de dinero y de spread que `preparar`."""
    return _con_dinero(par, p, e, k, d)


def _rechazo_de_spread(spread_pips: Optional[float], sl_pips: float, p: ParametrosRiesgo) -> str:
    if spread_pips is None or spread_pips != spread_pips:     # NaN: sin dato
        return "sin dato: spread"
    return "spread_caro" if spread_pips > p.spread_max_frac_sl * sl_pips else ""


def _con_dinero(par: Par, p: ParametrosRiesgo, e: Entrada, k: Cuenta, d: Distancias) -> Operacion:
    """Spread frente al SL, lote por riesgo y contrato de dinero (I1, I2, I3)."""
    sl_pips, tp_pips, direccion, precio = d.sl_pips, d.tp_pips, e.direccion, e.precio
    motivo = _rechazo_de_spread(e.spread_pips, sl_pips, p)
    if motivo:
        return Operacion(False, motivo)
    ppl = valor_pip_eur(par, k.divisa_por_eur)
    lotes = _lotes_por_riesgo(k.equity * par.riesgo_pct, sl_pips, ppl, par)
    if lotes < par.lote_paso:
        return Operacion(False, "riesgo_no_cabe")
    riesgo = lotes * sl_pips * ppl
    if riesgo < par.bloqueo_min_eur:
        return Operacion(False, "bloqueo_no_cabe")
    neta = lotes * (tp_pips * ppl - p.comision_por_lote_eur)
    if neta < max(p.ganancia_min_eur, par.bloqueo_min_eur):
        return Operacion(False, "tp_no_paga")
    return Operacion(True, "", lotes, sl_pips, tp_pips, precio - direccion * sl_pips * par.pip_size,
                     precio + direccion * tp_pips * par.pip_size, riesgo, neta)
