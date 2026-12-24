import pandas as pd
import pytest

from src.infrastructure.velas_csv import a_marco, leer_velas

CABECERA = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n"


def escribir(carpeta, nombre, filas):
    (carpeta / nombre).write_text(CABECERA + "".join("\t".join(map(str, f)) + "\n" for f in filas), encoding="utf-8")


def test_lee_un_csv_de_mt5(tmp_path):
    escribir(tmp_path, "XX_H1_a_b.csv", [("2020.01.02", "09:00:00", 1.0, 1.5, 0.5, 1.2, 10, 0, 3)])
    v = leer_velas(tmp_path, "XX", "H1")
    assert list(v.columns) == ["open", "high", "low", "close", "tickvol", "spread"]
    assert v.index[0] == pd.Timestamp("2020-01-02 09:00:00")
    assert v.iloc[0]["close"] == 1.2


def test_sin_archivo_falla_diciendo_cual_busca(tmp_path):
    with pytest.raises(FileNotFoundError, match="XX_H1"):
        leer_velas(tmp_path, "XX", "H1")


def test_con_varios_archivos_no_elige_y_los_nombra(tmp_path):
    for n in ("XX_M1_a.csv", "XX_M1_b.csv"):
        escribir(tmp_path, n, [("2020.01.02", "09:00:00", 1, 1, 1, 1, 1, 0, 0)])
    with pytest.raises(ValueError, match="XX_M1_a.csv.*XX_M1_b.csv"):
        leer_velas(tmp_path, "XX", "M1")


def test_construye_h1_desde_m1(tmp_path):
    escribir(tmp_path, "XX_M1_a.csv", [
        ("2020.01.02", "09:00:00", 1.0, 1.4, 0.9, 1.1, 5, 0, 3),
        ("2020.01.02", "09:01:00", 1.1, 1.6, 1.0, 1.3, 7, 0, 4),
        ("2020.01.02", "10:00:00", 1.3, 1.3, 1.2, 1.25, 2, 0, 5),
    ])
    h1 = a_marco(leer_velas(tmp_path, "XX", "M1"), "H1")
    assert len(h1) == 2
    primera = h1.iloc[0]
    assert (primera["open"], primera["high"], primera["low"], primera["close"], primera["tickvol"]) == (1.0, 1.6, 0.9, 1.3, 12)
