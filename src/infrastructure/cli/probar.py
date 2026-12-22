"""Probador de V3: la misma decisión y la misma ventana de velas que la operativa, sobre los CSV exportados de MT5.

`python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01 [ruta .env]`
Imprime el resumen, los tramos y los datos que faltaron (nunca rellenados) en JSON."""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from src.application.probador import DecisorHistorico, adx_h4_por_barra, probar
from src.infrastructure.config import Config, ConfigError, ParametrosProbador, cargar, cargar_probador, leer_env
from src.infrastructure.velas_csv import leer_velas


def ejecutar(cfg: Config, params: ParametrosProbador, simbolo: str, desde: pd.Timestamp, hasta: pd.Timestamp) -> dict:
    """Prueba `simbolo` entre `desde` y `hasta` (hora del bróker). Las velas anteriores a `desde` solo dan calentamiento."""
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
                               equity_eur=params.equity_eur)
    inicio = max(cfg.velas_h1 - 1, int(h1.index.searchsorted(desde)))
    r = probar(h1, m1, decisor, pip=par.configuracion.par.pip_size, spread_pips=params.spreads_pips[simbolo],
               comision_lote=cfg.riesgo.comision_por_lote_eur, calentamiento=inicio,
               tolerancia_pips=cfg.tolerancia_pips, tramos=params.tramos)
    return {"simbolo": simbolo, "resumen": r["resumen"], "tramos": r["tramos"], "sin_dato": dict(decisor.sin_dato)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("simbolo")
    ap.add_argument("--desde", type=pd.Timestamp, required=True, help="AAAA-MM-DD, hora del bróker")
    ap.add_argument("--hasta", type=pd.Timestamp, required=True, help="AAAA-MM-DD, excluido")
    ap.add_argument("env", nargs="?", default=".env", type=Path)
    a = ap.parse_args(argv)
    entorno = leer_env(a.env)
    print(json.dumps(ejecutar(cargar(entorno), cargar_probador(entorno), a.simbolo, a.desde, a.hasta), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
