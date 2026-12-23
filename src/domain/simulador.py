"""Simula operaciones sobre velas con las salidas reales: SL/TP con spread, aseguramientos y comisión.

Puro (solo numpy). Quien decide la entrada se inyecta en `decidir`. Se entra en la apertura de la
vela siguiente a la decisión (compra al ask, venta al bid); una sola posición; se cierra solo por
SL, TP o un aseguramiento. Con velas finas se sabe qué se tocó primero; con H1 solas, el peor caso
(SL antes que TP). Un precio que llega al nivel con una diferencia menor que `tolerancia_pips` cuenta como tocado
(el cálculo en coma flotante deja los empates exactos a ~1e-16).
"""
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Orden:
    direccion: int            # 1 compra, -1 venta
    sl_pips: float
    tp_pips: float
    lotes: float
    ppl_eur: float            # € por pip y lote
    bloqueos: list = field(default_factory=list)   # [(disparo_pips, asegura_pips)]


def _resolver(barras, k, orden, entrada, spread_precio, pip, tol):
    """(razon, pips, indice_de_la_vela_de_cierre) o None si no cierra antes de acabar las velas."""
    d = orden.direccion
    parada = entrada - d * orden.sl_pips * pip
    objetivo = entrada + d * orden.tp_pips * pip
    alto, bajo = barras["h"], barras["l"]
    for j in range(k, len(alto)):
        fav, adv = (alto[j], bajo[j]) if d == 1 else (bajo[j] + spread_precio, alto[j] + spread_precio)
        if d * (adv - parada) <= tol:
            return "SL", d * (parada - entrada) / pip, j
        if d * (fav - objetivo) >= -tol:
            return "TP", float(orden.tp_pips), j
        mejor = d * (fav - entrada) / pip
        for disparo, asegura in orden.bloqueos:
            if mejor >= disparo - tol / pip and asegura < mejor and d * (entrada + d * asegura * pip - parada) > 0:
                parada = entrada + d * asegura * pip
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


def puntos_h1(h1, calentamiento):
    """Un punto por vela H1 cerrada: se decide a su cierre y se entra en la apertura de la siguiente."""
    paso = paso_de(h1)
    return [Punto(float(h1["t"][i] + paso), float(h1["t"][i + 1]), float(h1["o"][i + 1]), i)
            for i in range(calentamiento, len(h1["t"]) - 1)]


def simular_puntos(puntos, h1, fino, decidir, *, pip, spread_pips, comision_lote, tolerancia_pips):
    """Lista de operaciones. `h1`/`fino`: dict de arrays t (s), o, h, l, c; `fino` puede ser None.

    `decidir(punto)` se llama en cada punto (en orden) sin posición abierta y devuelve una `Orden` o None.
    La entrada es la apertura del punto (bid; la compra paga además el spread). Sin velas finas que
    cubran la entrada, se resuelve con las H1 posteriores a ella: nunca con datos anteriores a la entrada.
    """
    spread, tol = spread_pips * pip, tolerancia_pips * pip
    paso = paso_de(h1)
    ops, libre_desde = [], -np.inf
    for p in puntos:
        if p.t_decision < libre_desde:
            continue
        orden = decidir(p)
        if orden is None:
            continue
        d, t_ap = orden.direccion, p.t_entrada
        entrada = p.precio_apertura + (spread if d == 1 else 0.0)
        res, resolucion, t_cierre = None, "H1", None
        if fino is not None:
            k = int(np.searchsorted(fino["t"], t_ap))
            if k < len(fino["t"]) and fino["t"][k] - t_ap < paso:
                res = _resolver(fino, k, orden, entrada, spread, pip, tol)
                if res is not None:
                    resolucion, t_cierre = "M1", float(fino["t"][res[2]] + paso_de(fino))
        if res is None:
            res = _resolver(h1, int(np.searchsorted(h1["t"], t_ap)), orden, entrada, spread, pip, tol)
            resolucion = "H1"
            t_cierre = float(h1["t"][res[2]] + paso) if res else float(h1["t"][-1] + paso)
        if res is None:
            razon, pips = "fin", d * (float(h1["c"][-1]) + (spread if d == -1 else 0.0) - entrada) / pip
        else:
            razon, pips = res[0], res[1]
        ops.append({"i": p.i_h1, "direccion": d, "t_decision": p.t_decision, "apertura": t_ap, "cierre": t_cierre,
                    "razon": razon, "resolucion": resolucion, "pips": pips,
                    "eur": pips * orden.lotes * orden.ppl_eur - comision_lote * orden.lotes})
        libre_desde = t_cierre
    return ops


def simular(h1, fino, decidir, *, pip, spread_pips, comision_lote, calentamiento, tolerancia_pips):
    """Lista de operaciones decidiendo al cierre de cada vela H1 y entrando en la apertura de la siguiente.

    `decidir(i, apertura)` se llama al cerrar la vela `i` (sin posición abierta) con el precio de
    apertura de la vela siguiente (bid) y devuelve una `Orden` o None.
    """
    return simular_puntos(puntos_h1(h1, calentamiento), h1, fino, lambda p: decidir(p.i_h1, p.precio_apertura),
                          pip=pip, spread_pips=spread_pips, comision_lote=comision_lote, tolerancia_pips=tolerancia_pips)


def _bloque(ops):
    eur = np.array([x["eur"] for x in ops], dtype=float)
    acum = np.cumsum(eur) if len(eur) else np.zeros(1)
    pico = np.maximum.accumulate(np.concatenate([[0.0], acum]))[1:]
    return {"n": len(ops), "ganadoras": int((eur > 0).sum()), "total": float(eur.sum()),
            "media": float(eur.mean()) if len(eur) else 0.0,
            "peor_caida": float((acum - pico).min()) if len(eur) else 0.0,
            "ganancia_media": float(eur[eur > 0].mean()) if (eur > 0).any() else None,
            "perdida_media": float(eur[eur <= 0].mean()) if (eur <= 0).any() else None,
            "factor_beneficio": float(eur[eur > 0].sum() / -eur[eur < 0].sum()) if (eur < 0).any() else None}


def resumen(ops):
    """Totales en € netos, peor caída y desglose por lado."""
    r = _bloque(ops)
    r["por_lado"] = {nombre: _bloque([x for x in ops if x["direccion"] == d]) for nombre, d in (("BUY", 1), ("SELL", -1))}
    return r
