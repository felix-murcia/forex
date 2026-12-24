"""Simula operaciones sobre velas con las salidas reales: SL/TP con spread, aseguramientos y comisión.

Puro (solo numpy). Quien decide la entrada se inyecta en `decidir`. Se entra en la apertura de la
vela siguiente a la decisión (compra al ask, venta al bid); una sola posición; se cierra solo por
SL, TP o un aseguramiento. Con velas finas se sabe qué se tocó primero; con H1 solas, el peor caso
(SL antes que TP). Un precio que llega al nivel con una diferencia menor que `tolerancia_pips` cuenta como tocado
(el cálculo en coma flotante deja los empates exactos a ~1e-16).
"""
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np


@dataclass(frozen=True)
class Orden:
    direccion: int            # 1 compra, -1 venta
    sl_pips: float
    tp_pips: float
    lotes: float
    ppl_eur: float            # € por pip y lote
    bloqueos: list = field(default_factory=list)   # [(disparo_pips, asegura_pips)]


@runtime_checkable
class AvisoCierre(Protocol):
    """Un `decidir` que quiere saber de cada operación cerrada (p. ej. para bloquear tras una pérdida)."""
    def cerrada(self, op: dict) -> None: ...


@dataclass(frozen=True)
class Costes:
    pip: float                # tamaño del pip en precio
    spread_pips: float
    comision_lote: float      # € por lote, ida y vuelta
    tolerancia_pips: float    # un precio a menos de esto del nivel cuenta como tocado


@dataclass(frozen=True)
class _Abierta:
    orden: Orden
    entrada: float            # precio de entrada: el bid, más el spread si es una compra


def _extremos(barras, j: int, d: int, spread_precio: float) -> tuple[float, float]:
    """(favorable, adverso) de la vela `j` para el lado `d`: la venta se cierra al ask."""
    alto, bajo = barras["h"][j], barras["l"][j]
    return (alto, bajo) if d == 1 else (bajo + spread_precio, alto + spread_precio)


def _dispara(mejor_pips: float, disparo: float, asegura: float, tol_pips: float) -> bool:
    return mejor_pips >= disparo - tol_pips and asegura < mejor_pips


def _parada_asegurada(a: _Abierta, parada: float, mejor_pips: float, c: "Costes") -> float:
    """La parada tras los aseguramientos que ha disparado lo mejor visto (`mejor_pips`); nunca retrocede."""
    d, pip, tol = a.orden.direccion, c.pip, c.tolerancia_pips * c.pip
    for disparo, asegura in a.orden.bloqueos:
        nueva = a.entrada + d * asegura * pip
        if _dispara(mejor_pips, disparo, asegura, tol / pip) and d * (nueva - parada) > 0:
            parada = nueva
    return parada


def _resolver(barras, k: int, a: _Abierta, c: "Costes"):
    """(razon, pips, indice_de_la_vela_de_cierre) o None si no cierra antes de acabar las velas."""
    d, pip, tol = a.orden.direccion, c.pip, c.tolerancia_pips * c.pip
    parada = a.entrada - d * a.orden.sl_pips * pip
    objetivo = a.entrada + d * a.orden.tp_pips * pip
    for j in range(k, len(barras["h"])):
        fav, adv = _extremos(barras, j, d, c.spread_pips * pip)
        if d * (adv - parada) <= tol:
            return "SL", d * (parada - a.entrada) / pip, j
        if d * (fav - objetivo) >= -tol:
            return "TP", float(a.orden.tp_pips), j
        parada = _parada_asegurada(a, parada, d * (fav - a.entrada) / pip, c)
    return None


def paso_de(barras):
    return float(barras["t"][1] - barras["t"][0])


@dataclass(frozen=True)
class Punto:
    """Un instante en que se puede decidir. Se decide con lo conocido en `t_decision` y se entra en `t_entrada`."""
    t_decision: float
    t_entrada: float          # segundos del reloj del bróker; es la apertura de una vela fina o H1
    precio_apertura: float    # bid en `t_entrada`
    i_h1: int                 # última vela H1 cerrada en `t_decision`


def _en_fino(t_ap: float, a: _Abierta, fino, paso: float, c: Costes):
    """(res, t_cierre) con las velas finas; None si no cubren la entrada o no cierra en ellas."""
    if fino is None:
        return None
    k = int(np.searchsorted(fino["t"], t_ap))
    if k >= len(fino["t"]) or fino["t"][k] - t_ap >= paso:
        return None
    res = _resolver(fino, k, a, c)
    return None if res is None else (res, float(fino["t"][res[2]] + paso_de(fino)))


def _resolver_entrada(t_ap: float, a: _Abierta, h1, fino, c: Costes):
    """(res, resolucion, t_cierre): primero las velas finas; si no, las H1 desde la de la entrada."""
    paso = paso_de(h1)
    en_fino = _en_fino(t_ap, a, fino, paso, c)
    if en_fino is not None:
        return en_fino[0], "M1", en_fino[1]
    res = _resolver(h1, int(np.searchsorted(h1["t"], t_ap)), a, c)
    return res, "H1", float(h1["t"][res[2]] + paso) if res else float(h1["t"][-1] + paso)


def _operacion(p: "Punto", orden: Orden, h1, fino, c: Costes) -> dict:
    d, spread = orden.direccion, c.spread_pips * c.pip
    a = _Abierta(orden, p.precio_apertura + (spread if d == 1 else 0.0))
    res, resolucion, t_cierre = _resolver_entrada(p.t_entrada, a, h1, fino, c)
    if res is None:     # no cierra: al cierre de la última vela (la compra sale al bid, la venta al ask)
        razon, pips = "fin", d * (float(h1["c"][-1]) + (spread if d == -1 else 0.0) - a.entrada) / c.pip
    else:
        razon, pips = res[0], res[1]
    return {"i": p.i_h1, "direccion": d, "t_decision": p.t_decision, "apertura": p.t_entrada, "cierre": t_cierre,
            "razon": razon, "resolucion": resolucion, "pips": pips,
            "eur": pips * orden.lotes * orden.ppl_eur - c.comision_lote * orden.lotes}


def simular_puntos(puntos, h1, fino, decidir, costes: Costes):
    """Lista de operaciones. `h1`/`fino`: dict de arrays t (s), o, h, l, c; `fino` puede ser None.

    `decidir(punto)` se llama en cada punto (en orden) sin posición abierta y devuelve una `Orden` o None.
    La entrada es la apertura del punto (bid; la compra paga además el spread). Sin velas finas que
    cubran la entrada, se resuelve con las H1 posteriores a ella: nunca con datos anteriores a la entrada.
    """
    ops, libre_desde = [], -np.inf
    for p in puntos:
        orden = decidir(p) if p.t_decision >= libre_desde else None
        if orden is None:
            continue
        ops.append(_operacion(p, orden, h1, fino, costes))
        libre_desde = ops[-1]["cierre"]
        if isinstance(decidir, AvisoCierre):
            decidir.cerrada(ops[-1])
    return ops


def _media(x, vacio):
    return float(x.mean()) if len(x) else vacio


def _peor_caida(eur) -> float:
    if not len(eur):
        return 0.0
    acum = np.cumsum(eur)
    pico = np.maximum.accumulate(np.concatenate([[0.0], acum]))[1:]
    return float((acum - pico).min())


def _factor_beneficio(eur):
    perdidas = eur[eur < 0]
    return float(eur[eur > 0].sum() / -perdidas.sum()) if len(perdidas) else None


def _bloque(ops):
    eur = np.array([x["eur"] for x in ops], dtype=float)
    return {"n": len(ops), "ganadoras": int((eur > 0).sum()), "total": float(eur.sum()), "media": _media(eur, 0.0),
            "peor_caida": _peor_caida(eur), "ganancia_media": _media(eur[eur > 0], None),
            "perdida_media": _media(eur[eur <= 0], None), "factor_beneficio": _factor_beneficio(eur)}


def resumen(ops):
    """Totales en € netos, peor caída y desglose por lado."""
    r = _bloque(ops)
    r["por_lado"] = {nombre: _bloque([x for x in ops if x["direccion"] == d]) for nombre, d in (("BUY", 1), ("SELL", -1))}
    return r
