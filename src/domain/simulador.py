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


def _paso(barras):
    return float(barras["t"][1] - barras["t"][0])


def simular(h1, fino, decidir, *, pip, spread_pips, comision_lote, calentamiento, tolerancia_pips):
    """Lista de operaciones. `h1`/`fino`: dict de arrays t (s), o, h, l, c; `fino` puede ser None.

    `decidir(i, apertura)` se llama al cerrar la vela `i` (sin posición abierta) con el precio de
    apertura de la vela siguiente (bid) y devuelve una `Orden` o None.
    """
    spread, tol = spread_pips * pip, tolerancia_pips * pip
    paso = _paso(h1)
    ops, i, libre_desde = [], calentamiento, -np.inf
    while i < len(h1["t"]) - 1:
        if h1["t"][i] + paso < libre_desde:
            i += 1
            continue
        apertura = float(h1["o"][i + 1])
        orden = decidir(i, apertura)
        if orden is None:
            i += 1
            continue
        d = orden.direccion
        entrada = apertura + (spread if d == 1 else 0.0)
        t_ap = float(h1["t"][i + 1])
        res, resolucion, t_cierre = None, "H1", None
        if fino is not None:
            k = int(np.searchsorted(fino["t"], t_ap))
            if k < len(fino["t"]) and fino["t"][k] - t_ap < paso:
                res = _resolver(fino, k, orden, entrada, spread, pip, tol)
                if res is not None:
                    resolucion, t_cierre = "M1", float(fino["t"][res[2]] + _paso(fino))
        if res is None:
            res = _resolver(h1, i + 1, orden, entrada, spread, pip, tol)
            resolucion = "H1"
            t_cierre = float(h1["t"][res[2]] + paso) if res else float(h1["t"][-1] + paso)
        if res is None:
            razon, pips = "fin", d * (float(h1["c"][-1]) + (spread if d == -1 else 0.0) - entrada) / pip
        else:
            razon, pips = res[0], res[1]
        ops.append({"i": i, "direccion": d, "apertura": t_ap, "cierre": t_cierre, "razon": razon,
                    "resolucion": resolucion, "pips": pips,
                    "eur": pips * orden.lotes * orden.ppl_eur - comision_lote * orden.lotes})
        libre_desde = t_cierre
        i += 1
    return ops


def _bloque(ops):
    eur = np.array([x["eur"] for x in ops], dtype=float)
    acum = np.cumsum(eur) if len(eur) else np.zeros(1)
    pico = np.maximum.accumulate(np.concatenate([[0.0], acum]))[1:]
    return {"n": len(ops), "ganadoras": int((eur > 0).sum()), "total": float(eur.sum()),
            "media": float(eur.mean()) if len(eur) else 0.0,
            "peor_caida": float((acum - pico).min()) if len(eur) else 0.0}


def resumen(ops):
    """Totales en € netos, peor caída y desglose por lado."""
    r = _bloque(ops)
    r["por_lado"] = {nombre: _bloque([x for x in ops if x["direccion"] == d]) for nombre, d in (("BUY", 1), ("SELL", -1))}
    return r
