import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from falsos import ABIERTO
from src.infrastructure.cli.probar import ejecutar
from src.infrastructure.config import ConfigError, cargar, cargar_probador, leer_env
from src.infrastructure.velas_csv import a_marco
from test_config import EJEMPLO, entorno

HORAS = 700


def escribir(carpeta, par, marco, velas):
    datos = pd.DataFrame({"<DATE>": velas.index.strftime("%Y.%m.%d"), "<TIME>": velas.index.strftime("%H:%M:%S"),
                          "<OPEN>": velas["open"].to_numpy(), "<HIGH>": velas["high"].to_numpy(),
                          "<LOW>": velas["low"].to_numpy(), "<CLOSE>": velas["close"].to_numpy(),
                          "<TICKVOL>": 1, "<SPREAD>": 5})
    datos.to_csv(carpeta / f"{par}_{marco}_201601010000_202612312359.csv", sep="\t", index=False)


@pytest.fixture
def mundo(tmp_path):
    minutos = pd.date_range("2026-01-05 00:00", periods=HORAS * 60, freq="1min")
    cierre = 1.1 + 0.0002 * np.arange(HORAS) / 3 + 0.004 * np.sin(np.arange(HORAS) / 3)
    c = np.interp(np.arange(len(minutos)) / 60, np.arange(HORAS), cierre)
    m1 = pd.DataFrame({"open": c, "high": c + 0.00005, "low": c - 0.00005, "close": c, "tickvol": 1}, index=minutos)
    escribir(tmp_path, "EURUSD", "M1", m1)
    escribir(tmp_path, "EURUSD", "H1", a_marco(m1, "H1"))
    cfg = replace(cargar(entorno(tmp_path)), filtros=ABIERTO)
    return cfg, cargar_probador(entorno(tmp_path)), a_marco(m1, "H1")


def test_ejecuta_el_probador_con_la_ventana_de_la_operativa_y_devuelve_json(mundo):
    cfg, params, h1 = mundo
    r = ejecutar(cfg, params, "EURUSD", h1.index[cfg.velas_h1 + 50], h1.index[-1])
    assert set(r) == {"simbolo", "resumen", "tramos", "sin_dato"}
    assert r["simbolo"] == "EURUSD" and len(r["tramos"]) == params.tramos
    assert r["resumen"]["n"] == sum(t["n"] for t in r["tramos"])
    json.dumps(r)


def test_sin_spread_de_prueba_para_el_par_no_corre_y_lo_dice(mundo):
    cfg, params, h1 = mundo
    sin_spread = replace(params, spreads_pips={"GBPCAD": 2.0})
    with pytest.raises(ConfigError, match="PROBADOR_SPREADS_PIPS.*EURUSD"):
        ejecutar(cfg, sin_spread, "EURUSD", h1.index[0], h1.index[-1])


def test_sin_h1_del_simbolo_de_conversion_a_eur_no_corre_y_dice_cual(mundo, tmp_path):
    cfg, params, h1 = mundo
    escribir(tmp_path, "USDCHF", "H1", h1)  # el par existe, pero no su EURCHF_H1
    escribir(tmp_path, "USDCHF", "M1", h1)
    with pytest.raises(FileNotFoundError, match="EURCHF_H1"):
        ejecutar(cfg, replace(params, spreads_pips={"USDCHF": 1.0}), "USDCHF", h1.index[0], h1.index[-1])


def test_un_par_no_configurado_no_corre(mundo):
    cfg, params, h1 = mundo
    with pytest.raises(ConfigError, match="XAUUSD"):
        ejecutar(cfg, replace(params, spreads_pips={"XAUUSD": 1.0}), "XAUUSD", h1.index[0], h1.index[-1])
