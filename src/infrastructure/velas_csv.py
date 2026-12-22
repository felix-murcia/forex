"""Velas exportadas de MT5 (separador tab). La hora es la del reloj del bróker, sin zona."""
from pathlib import Path

import pandas as pd

REGLA = {"M1": "1min", "H1": "1h", "H4": "4h"}
COLUMNAS = {"<OPEN>": "open", "<HIGH>": "high", "<LOW>": "low", "<CLOSE>": "close",
            "<TICKVOL>": "tickvol", "<SPREAD>": "spread"}
AGREGACION = {"open": "first", "high": "max", "low": "min", "close": "last", "tickvol": "sum"}


def leer_velas(carpeta: Path, par: str, marco: str) -> pd.DataFrame:
    """Lee el único archivo `{par}_{marco}_*.csv`; con cero o varios falla, nunca elige."""
    archivos = sorted(carpeta.glob(f"{par}_{marco}_*.csv"))
    if not archivos:
        raise FileNotFoundError(f"no hay archivo {par}_{marco}_*.csv en {carpeta}")
    if len(archivos) > 1:
        raise ValueError(f"hay varios archivos para {par}_{marco}: {', '.join(a.name for a in archivos)}")
    datos = pd.read_csv(archivos[0], sep="\t")
    datos.index = pd.to_datetime(datos["<DATE>"] + " " + datos["<TIME>"], format="%Y.%m.%d %H:%M:%S")
    datos.index.name = "hora"
    return datos[list(COLUMNAS)].rename(columns=COLUMNAS)


def a_marco(m1: pd.DataFrame, marco: str) -> pd.DataFrame:
    """Agrupa velas M1 en `marco`; descarta los periodos sin ninguna vela."""
    return m1.resample(REGLA[marco]).agg(AGREGACION).dropna()
