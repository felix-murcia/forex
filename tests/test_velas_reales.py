"""Con datos reales: las velas construidas desde M1 coinciden con las exportadas de MT5. Se salta sin HISTORICOS_DIR."""
import os
from pathlib import Path

import pytest

from src.infrastructure.velas_csv import a_marco, leer_velas

CARPETA = os.environ.get("HISTORICOS_DIR")
pytestmark = pytest.mark.skipif(not CARPETA, reason="HISTORICOS_DIR sin definir")


@pytest.mark.parametrize("par,marco", [("GBPCAD", "H1"), ("USDCHF", "H1"), ("USDCHF", "H4")])
def test_h1_y_h4_desde_m1_coinciden_con_las_exportadas(par, marco):
    carpeta = Path(CARPETA)
    construidas = a_marco(leer_velas(carpeta, par, "M1"), marco)
    exportadas = leer_velas(carpeta, par, marco).iloc[:-1]  # la última puede estar a medio formar al exportar
    columnas = ["open", "high", "low", "close"]
    assert exportadas.index.difference(construidas.index).empty
    assert (construidas.loc[exportadas.index, columnas] - exportadas[columnas]).abs().max().max() < 1e-9
