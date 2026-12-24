"""Riesgo por operación: stop, objetivo, lote por riesgo y contrato de dinero (I1, I2, I3)."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from src.domain.niveles import nivel_mas_cercano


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


def preparar(par: Par, p: ParametrosRiesgo, direccion: int, precio: float, equity: float,
             atr: float, alto, bajo, divisa_por_eur: float, spread_pips: Optional[float]) -> Operacion:
    """Stop y objetivo en los soportes y resistencias más cercanos (a 0,75 ATR o más): el SL `nivel_margen_pips` tras
    su nivel y el TP otros tantos antes del suyo; nunca se inventan. El spread no pasa de `spread_max_frac_sl` del SL.
    Lote por riesgo. Si algún invariante no se cumple, no se abre y se dice por qué."""
    atr_pips = atr / par.pip_size
    banda = max(p.nivel_atr * atr_pips, p.nivel_min_pips) * par.pip_size
    cerca = lambda arriba: nivel_mas_cercano(alto, bajo, arriba, precio, banda, p.swing_lado, p.ventana_niveles)
    objetivo = cerca(direccion > 0)
    if objetivo is None:
        return Operacion(False, "sin_nivel_objetivo")
    stop = cerca(direccion < 0)
    if stop is None:
        return Operacion(False, "sin_nivel_stop")
    sl_pips = abs(precio - stop) / par.pip_size + p.nivel_margen_pips
    if not p.sl_min_pips <= sl_pips <= min(p.sl_max_pips, p.sl_atr_tope * atr_pips):
        return Operacion(False, "stop_fuera_de_topes")
    tp_pips = abs(objetivo - precio) / par.pip_size - p.nivel_margen_pips
    return _con_dinero(par, p, direccion, precio, equity, sl_pips, tp_pips, divisa_por_eur, spread_pips)


def preparar_atr(par: Par, p: ParametrosRiesgo, direccion: int, precio: float, equity: float, atr: float,
                 sl_atr: float, tp_atr: float, divisa_por_eur: float, spread_pips: Optional[float]) -> Operacion:
    """Stop y objetivo fijos a `sl_atr` y `tp_atr` veces el ATR, sin topes del SL por pips. Lote por riesgo y los
    mismos invariantes de dinero y de spread que `preparar`."""
    sl_pips, tp_pips = sl_atr * atr / par.pip_size, tp_atr * atr / par.pip_size
    return _con_dinero(par, p, direccion, precio, equity, sl_pips, tp_pips, divisa_por_eur, spread_pips)


def _con_dinero(par: Par, p: ParametrosRiesgo, direccion: int, precio: float, equity: float, sl_pips: float,
                tp_pips: float, divisa_por_eur: float, spread_pips: Optional[float]) -> Operacion:
    """Spread frente al SL, lote por riesgo y contrato de dinero (I1, I2, I3)."""
    if spread_pips is None or spread_pips != spread_pips:
        return Operacion(False, "sin dato: spread")
    if spread_pips > p.spread_max_frac_sl * sl_pips:
        return Operacion(False, "spread_caro")
    ppl = valor_pip_eur(par, divisa_por_eur)
    lotes = _lotes_por_riesgo(equity * par.riesgo_pct, sl_pips, ppl, par)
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
