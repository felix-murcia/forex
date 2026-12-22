"""Riesgo por operación: stop, objetivo, lote por riesgo y contrato de dinero (I1, I2, I3)."""
from dataclasses import dataclass
from decimal import Decimal

from src.domain.niveles import swings_cercanos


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
    buffer_spread_pips: float
    comision_por_lote_eur: float
    ganancia_min_eur: float
    sl_min_pips: float
    sl_max_pips: float
    sl_atr_fallback: float     # stop sin nivel = esto x ATR
    sl_atr_tope: float         # el stop no pasa de esto x ATR (menos el buffer)
    nivel_min_pips: float
    nivel_atr: float           # un nivel cuenta a partir de esto x ATR
    ventana_niveles: int
    swing_lado: int
    max_candidatos: int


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


def sl_geometrico_pips(par: Par, p: ParametrosRiesgo, direccion: int, precio: float,
                       atr_pips: float, nivel: float | None) -> float:
    """Distancia del stop al precio: tras el nivel (más buffer) o, sin nivel, por ATR; acotada por pips y por ATR."""
    sl = max(p.sl_min_pips, min(p.sl_max_pips, atr_pips * p.sl_atr_fallback))
    if nivel is not None:
        tras_nivel = abs(precio - nivel) / par.pip_size + p.buffer_spread_pips
        if tras_nivel >= p.nivel_min_pips:
            sl = max(p.sl_min_pips, min(p.sl_max_pips, tras_nivel))
    tope = max(p.sl_min_pips, p.sl_atr_tope * atr_pips - p.buffer_spread_pips)
    return min(sl, tope)


def _lotes_por_riesgo(riesgo_max_eur: float, sl_pips: float, ppl_eur: float, par: Par) -> float:
    bruto = min(par.lote_max, riesgo_max_eur / (sl_pips * ppl_eur))
    pasos = Decimal(repr(bruto)) // Decimal(repr(par.lote_paso))
    return float(pasos * Decimal(repr(par.lote_paso)))


def preparar(par: Par, p: ParametrosRiesgo, direccion: int, precio: float, equity: float,
             atr: float, alto, bajo, divisa_por_eur: float) -> Operacion:
    """Stop, objetivo y lote de una operación; si algún invariante no se cumple, no se abre y se dice por qué."""
    atr_pips = atr / par.pip_size
    banda = max(p.nivel_atr * atr_pips, p.nivel_min_pips) * par.pip_size
    cerca = lambda arriba: swings_cercanos(alto, bajo, arriba, precio, banda, p.swing_lado,
                                           p.ventana_niveles, p.max_candidatos)
    nivel_stop = cerca(direccion < 0)
    objetivos = cerca(direccion > 0)
    if not objetivos:
        return Operacion(False, "sin_nivel_objetivo")

    sl_pips = sl_geometrico_pips(par, p, direccion, precio, atr_pips,
                                 nivel_stop[0] if nivel_stop else None) + p.buffer_spread_pips
    ppl = valor_pip_eur(par, divisa_por_eur)
    lotes = _lotes_por_riesgo(equity * par.riesgo_pct, sl_pips, ppl, par)
    if lotes < par.lote_paso:
        return Operacion(False, "riesgo_no_cabe")
    riesgo = lotes * sl_pips * ppl
    if riesgo < par.bloqueo_min_eur:
        return Operacion(False, "bloqueo_no_cabe")

    minima = max(p.ganancia_min_eur, par.bloqueo_min_eur)
    for nivel in objetivos:
        tp_pips = abs(nivel - precio) / par.pip_size
        neta = lotes * ((tp_pips - p.buffer_spread_pips) * ppl - p.comision_por_lote_eur)
        if neta >= minima:
            return Operacion(True, "", lotes, sl_pips, tp_pips,
                             precio - direccion * sl_pips * par.pip_size, nivel, riesgo, neta)
    return Operacion(False, "tp_no_paga")
