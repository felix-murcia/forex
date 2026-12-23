"""Probador de V3: la misma decisión y las mismas velas que la operativa, sobre los CSV exportados de MT5.

`python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01 --cada-min 5 [ruta .env]`
Opera en la temporalidad de `TEMPORALIDAD` (H1 o H4), como la operativa, y decide cada `--cada-min` minutos
con la vela en formación hecha con M1. Imprime el resumen, los tramos y los datos que faltaron (nunca rellenados)
en JSON."""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from src.application.probador import DecisorHistorico, a_barras, adx_superior_por_barra, probar_puntos
from src.domain.vela_parcial import puntos_intra
from src.infrastructure.config import Config, ConfigError, ParametrosProbador, cargar, cargar_probador, leer_env
from src.infrastructure.velas_csv import leer_velas


def ejecutar(cfg: Config, params: ParametrosProbador, simbolo: str, desde: pd.Timestamp, hasta: pd.Timestamp, *,
             cada_min: int) -> dict:
    """Prueba `simbolo` entre `desde` y `hasta` (hora del bróker). Las velas anteriores a `desde` solo dan calentamiento."""
    if simbolo not in cfg.pares:
        raise ConfigError(f"PAIRS: {simbolo} no está configurado")
    if simbolo not in params.spreads_pips:
        raise ConfigError(f"PROBADOR_SPREADS_PIPS: falta {simbolo}")
    par = cfg.pares_ciclo()[simbolo]
    ciclo = cfg.parametros_ciclo()
    t = ciclo.temporalidad
    velas = leer_velas(cfg.historicos_dir, simbolo, t.nombre)
    velas = velas[velas.index < hasta]
    m1 = leer_velas(cfg.historicos_dir, simbolo, "M1")
    m1 = m1[m1.index < hasta]
    cambio = leer_velas(cfg.historicos_dir, par.simbolo_eur, "H1")["close"].resample(t.duracion).last()
    decisor = DecisorHistorico(velas, adx_superior_por_barra(velas, cfg.periodo_wilder, t), cambio.reindex(velas.index),
                               par.configuracion, cfg.salida, n_velas=ciclo.velas, temporalidad=t,
                               spread_pips=params.spreads_pips[simbolo], equity_eur=params.equity_eur, m1=m1)
    inicio = max(ciclo.velas - 1, int(velas.index.searchsorted(desde)))
    puntos, saltados = puntos_intra(a_barras(velas), a_barras(m1), cada_min, inicio)
    r = probar_puntos(velas, m1, puntos, decisor, pip=par.configuracion.par.pip_size,
                      spread_pips=params.spreads_pips[simbolo], comision_lote=cfg.riesgo.comision_por_lote_eur,
                      tolerancia_pips=cfg.tolerancia_pips, tramos=params.tramos)
    return {"simbolo": simbolo, "temporalidad": t.nombre, "cada_min": cada_min, "puntos": len(puntos),
            "puntos_saltados": saltados, "resumen": r["resumen"], "tramos": r["tramos"],
            "sin_dato": dict(decisor.sin_dato)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("simbolo")
    ap.add_argument("--desde", type=pd.Timestamp, required=True, help="AAAA-MM-DD, hora del bróker")
    ap.add_argument("--hasta", type=pd.Timestamp, required=True, help="AAAA-MM-DD, excluido")
    ap.add_argument("--cada-min", type=int, required=True, help="minutos entre decisiones dentro de la vela")
    ap.add_argument("env", nargs="?", default=".env", type=Path)
    a = ap.parse_args(argv)
    entorno = leer_env(a.env)
    r = ejecutar(cargar(entorno), cargar_probador(entorno), a.simbolo, a.desde, a.hasta,
                 cada_min=a.cada_min)
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
