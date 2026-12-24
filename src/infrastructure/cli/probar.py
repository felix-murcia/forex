"""Probador de V3: la misma decisión y las mismas velas que la operativa, sobre los CSV exportados de MT5.

`python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01 --cada-min 5 [ruta .env]`
Opera en la temporalidad de `TEMPORALIDAD` (H1 o H4), como la operativa, y decide cada `--cada-min` minutos
con la vela en formación hecha con M1. Imprime el resumen, los tramos y los datos que faltaron (nunca rellenados)
en JSON."""
import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.application.probador import DatosHistoricos, DecisorHistorico, ParametrosPrueba, a_barras, probar_puntos
from src.domain.simulador import Costes
from src.domain.vela_parcial import puntos_intra
from src.infrastructure.config.entorno import ConfigError, leer_env
from src.infrastructure.config.montaje import Config, ParametrosProbador, cargar, cargar_probador
from src.infrastructure.velas_csv import leer_velas


@dataclass(frozen=True)
class Prueba:
    simbolo: str
    desde: pd.Timestamp        # hora del bróker; las velas anteriores solo dan calentamiento
    hasta: pd.Timestamp        # excluida
    cada_min: int              # minutos entre decisiones dentro de la vela


def _datos(cfg: Config, simbolo: str, simbolo_eur: str, marco: str, hasta: pd.Timestamp) -> DatosHistoricos:
    """Lectura: las velas de operar, las M1 del símbolo y las del cruce a EUR, todas antes de `hasta`."""
    antes = lambda v: v[v.index < hasta]
    velas = antes(leer_velas(cfg.historicos_dir, simbolo, marco))
    m1 = antes(leer_velas(cfg.historicos_dir, simbolo, "M1"))
    m1_eur = m1 if simbolo_eur == simbolo else antes(leer_velas(cfg.historicos_dir, simbolo_eur, "M1"))
    return DatosHistoricos(velas, m1, m1_eur)


def _validar(cfg: Config, params: ParametrosProbador, simbolo: str) -> None:
    if simbolo not in cfg.pares:
        raise ConfigError(f"PAIRS: {simbolo} no está configurado")
    if simbolo not in params.spreads_pips:
        raise ConfigError(f"PROBADOR_SPREADS_PIPS: falta {simbolo}")


def ejecutar(cfg: Config, params: ParametrosProbador, prueba: Prueba) -> dict:
    """Prueba `prueba.simbolo` entre `desde` y `hasta` (hora del bróker) y devuelve el informe."""
    _validar(cfg, params, prueba.simbolo)
    simbolo, par, ciclo = prueba.simbolo, cfg.pares_ciclo()[prueba.simbolo], cfg.parametros_ciclo()
    t, spread = ciclo.temporalidad, params.spreads_pips[prueba.simbolo]
    datos = _datos(cfg, simbolo, par.simbolo_eur, t.nombre, prueba.hasta)
    decisor = DecisorHistorico(datos, par.configuracion, cfg.salida,
                               ParametrosPrueba(ciclo.velas, t, spread, params.equity_eur))
    inicio = max(ciclo.velas - 1, int(datos.velas.index.searchsorted(prueba.desde)))
    puntos, saltados = puntos_intra(a_barras(datos.velas), a_barras(datos.m1), prueba.cada_min, inicio)
    costes = Costes(par.configuracion.par.pip_size, spread, cfg.riesgo.comision_por_lote_eur, cfg.tolerancia_pips)
    r = probar_puntos(datos, puntos, decisor, costes, tramos=params.tramos)
    return {"simbolo": simbolo, "temporalidad": t.nombre, "cada_min": prueba.cada_min, "puntos": len(puntos),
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
    r = ejecutar(cargar(entorno), cargar_probador(entorno), Prueba(a.simbolo, a.desde, a.hasta, a.cada_min))
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
