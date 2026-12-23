import pandas as pd

from src.domain.temporalidad import TEMPORALIDADES, velas_cerradas


def test_temporalidades():
    assert TEMPORALIDADES["H1"].duracion == pd.Timedelta("1h")
    assert TEMPORALIDADES["H4"].duracion == pd.Timedelta("4h")
    assert set(TEMPORALIDADES) == {"H1", "H4"}


def test_velas_cerradas_son_las_que_terminan_antes_del_instante():
    indice = pd.date_range("2026-01-05 00:00", periods=4, freq="1h")    # 00, 01, 02 y 03
    hora = pd.Timedelta("1h")
    assert velas_cerradas(indice, pd.Timestamp("2026-01-05 03:05"), hora) == 3   # la de las 03 está en formación
    assert velas_cerradas(indice, pd.Timestamp("2026-01-05 04:00"), hora) == 4   # a las 04:00 ya cerró
    assert velas_cerradas(indice, pd.Timestamp("2026-01-05 06:00"), hora) == 4
    assert velas_cerradas(indice, pd.Timestamp("2026-01-05 00:30"), hora) == 0
