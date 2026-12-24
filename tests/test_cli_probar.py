import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from src.infrastructure.cli.probar import Prueba, ejecutar, main
from src.infrastructure.config.entorno import ConfigError, leer_env
from src.infrastructure.config.montaje import cargar, cargar_probador
from src.infrastructure.velas_csv import a_marco
from test_config import EJEMPLO, entorno

HORAS = 700
A = dict(cada_min=5)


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
    pares = json.loads(leer_env(EJEMPLO)["PAIRS"])
    for p in pares:
        p.update(hora_desde=0, hora_hasta=24)                    # sin horario, spread ni agotamiento que bloqueen
    cfg = cargar(entorno(tmp_path, PAIRS=json.dumps(pares), SPREAD_MAX_FRAC_SL="100", AGOTAMIENTO_MAX_ATR="100"))
    return cfg, cargar_probador(entorno(tmp_path)), a_marco(m1, "H1")


def test_ejecuta_el_probador_con_la_temporalidad_de_la_operativa_y_devuelve_json(mundo):
    cfg, params, h1 = mundo
    r = ejecutar(cfg, params, Prueba("EURUSD", h1.index[cfg.velas_h1 + 50], h1.index[-1], 5))
    assert set(r) == {"simbolo", "temporalidad", "cada_min", "puntos", "puntos_saltados", "resumen", "tramos",
                      "sin_dato"}
    assert (r["simbolo"], r["temporalidad"], r["cada_min"]) == ("EURUSD", "H1", 5)
    assert len(r["tramos"]) == params.tramos and r["resumen"]["n"] == sum(t["n"] for t in r["tramos"])
    json.dumps(r)


def test_decide_en_cada_punto_de_la_vela_y_los_cuenta(mundo):
    cfg, params, h1 = mundo
    desde, hasta = h1.index[cfg.velas_h1 + 50], h1.index[-1]
    por_vela = ejecutar(cfg, params, Prueba("EURUSD", desde, hasta, 60))
    r = ejecutar(cfg, params, Prueba("EURUSD", desde, hasta, 5))
    assert r["puntos"] == 12 * por_vela["puntos"] and r["puntos_saltados"] == 0


def test_en_h4_lee_las_velas_h4(mundo, tmp_path):
    cfg, params, h1 = mundo
    h4_cfg = replace(cfg, temporalidad="H4", velas_h4=100)
    desde = h1.index[4 * 120]
    with pytest.raises(FileNotFoundError, match="EURUSD_H4"):
        ejecutar(h4_cfg, params, Prueba("EURUSD", desde, h1.index[-1], 5))
    escribir(tmp_path, "EURUSD", "H4", h1.resample("4h").agg({"open": "first", "high": "max", "low": "min",
                                                               "close": "last"}).dropna())
    hasta = h1.index[-1].floor("4h")  # la última H4 que las M1 cubren entera
    r = ejecutar(h4_cfg, params, Prueba("EURUSD", desde, hasta, 5))
    assert r["temporalidad"] == "H4" and r["puntos"] > 0 and r["puntos_saltados"] == 0
    json.dumps(r)


def test_cada_min_es_obligatorio(tmp_path):
    with pytest.raises(SystemExit):
        main(["EURUSD", "--desde", "2025-01-01", "--hasta", "2025-02-01", str(EJEMPLO)])


def test_sin_spread_de_prueba_para_el_par_no_corre_y_lo_dice(mundo):
    cfg, params, h1 = mundo
    sin_spread = replace(params, spreads_pips={"GBPCAD": 2.0})
    with pytest.raises(ConfigError, match="PROBADOR_SPREADS_PIPS.*EURUSD"):
        ejecutar(cfg, sin_spread, Prueba("EURUSD", h1.index[0], h1.index[-1], 5))


def test_sin_m1_del_simbolo_de_conversion_a_eur_no_corre_y_dice_cual(mundo, tmp_path):
    cfg, params, h1 = mundo
    escribir(tmp_path, "USDCHF", "H1", h1)  # el par existe, pero no su EURCHF_M1
    escribir(tmp_path, "USDCHF", "M1", h1)
    with pytest.raises(FileNotFoundError, match="EURCHF_M1"):
        ejecutar(cfg, replace(params, spreads_pips={"USDCHF": 1.0}), Prueba("USDCHF", h1.index[0], h1.index[-1], 5))


def test_un_par_no_configurado_no_corre(mundo):
    cfg, params, h1 = mundo
    with pytest.raises(ConfigError, match="XAUUSD"):
        ejecutar(cfg, replace(params, spreads_pips={"XAUUSD": 1.0}), Prueba("XAUUSD", h1.index[0], h1.index[-1], 5))
