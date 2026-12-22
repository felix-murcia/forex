"""Probador de V3: la misma decisión y la misma ventana de velas que la operativa, sobre los CSV exportados de MT5.

`python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01 --variante A [ruta .env]`
Variantes: A decide al cierre de cada H1 (la operativa de hoy); B y C deciden cada `--cada-min` minutos dentro
de la hora con la vela en formación (B también para el gatillo y el lateral; C solo para ATR, EMA y RSI).
Imprime el resumen, los tramos y los datos que faltaron (nunca rellenados) en JSON."""
import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

from src.application.probador import DecisorHistorico, a_barras, adx_h4_por_barra, probar_puntos
from src.domain.simulador import puntos_h1
from src.domain.vela_parcial import puntos_intra
from src.infrastructure.config import Config, ConfigError, ParametrosProbador, cargar, cargar_probador, leer_env
from src.infrastructure.velas_csv import leer_velas


def _comprobar_variante(variante: str, cada_min: Optional[int]) -> None:
    if variante not in ("A", "B", "C"):
        raise ConfigError(f"variante {variante!r} desconocida: A, B o C")
    if variante == "A" and cada_min is not None:
        raise ConfigError("la variante A no usa --cada-min")
    if variante != "A" and cada_min is None:
        raise ConfigError(f"la variante {variante} necesita --cada-min")


def ejecutar(cfg: Config, params: ParametrosProbador, simbolo: str, desde: pd.Timestamp, hasta: pd.Timestamp, *,
             variante: str, cada_min: Optional[int]) -> dict:
    """Prueba `simbolo` entre `desde` y `hasta` (hora del bróker). Las velas anteriores a `desde` solo dan calentamiento."""
    _comprobar_variante(variante, cada_min)
    if simbolo not in cfg.pares:
        raise ConfigError(f"PAIRS: {simbolo} no está configurado")
    if simbolo not in params.spreads_pips:
        raise ConfigError(f"PROBADOR_SPREADS_PIPS: falta {simbolo}")
    par = cfg.pares_ciclo()[simbolo]
    h1 = leer_velas(cfg.historicos_dir, simbolo, "H1")
    h1 = h1[h1.index < hasta]
    m1 = leer_velas(cfg.historicos_dir, simbolo, "M1")
    m1 = m1[m1.index < hasta]
    cambio = leer_velas(cfg.historicos_dir, par.simbolo_eur, "H1")["close"].reindex(h1.index)
    decisor = DecisorHistorico(h1, adx_h4_por_barra(h1, cfg.periodo_wilder), cambio, par.configuracion, cfg.salida,
                               velas_h1=cfg.velas_h1, spread_pips=params.spreads_pips[simbolo],
                               equity_eur=params.equity_eur, variante=variante, m1=m1)
    inicio = max(cfg.velas_h1 - 1, int(h1.index.searchsorted(desde)))
    if variante == "A":
        puntos, saltados = puntos_h1(a_barras(h1), inicio), 0
        decidir = lambda p: decisor(p.i_h1, p.precio_apertura)
    else:
        puntos, saltados = puntos_intra(a_barras(h1), a_barras(m1), cada_min, inicio)
        decidir = decisor.en_punto
    r = probar_puntos(h1, m1, puntos, decidir, pip=par.configuracion.par.pip_size,
                      spread_pips=params.spreads_pips[simbolo], comision_lote=cfg.riesgo.comision_por_lote_eur,
                      tolerancia_pips=cfg.tolerancia_pips, tramos=params.tramos)
    return {"simbolo": simbolo, "variante": variante, "cada_min": cada_min, "puntos": len(puntos),
            "puntos_saltados": saltados, "resumen": r["resumen"], "tramos": r["tramos"],
            "sin_dato": dict(decisor.sin_dato)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("simbolo")
    ap.add_argument("--desde", type=pd.Timestamp, required=True, help="AAAA-MM-DD, hora del bróker")
    ap.add_argument("--hasta", type=pd.Timestamp, required=True, help="AAAA-MM-DD, excluido")
    ap.add_argument("--variante", required=True, help="A, B o C")
    ap.add_argument("--cada-min", type=int, help="minutos entre decisiones dentro de la hora (solo B y C)")
    ap.add_argument("env", nargs="?", default=".env", type=Path)
    a = ap.parse_args(argv)
    entorno = leer_env(a.env)
    r = ejecutar(cargar(entorno), cargar_probador(entorno), a.simbolo, a.desde, a.hasta,
                 variante=a.variante, cada_min=a.cada_min)
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
