import pandas as pd

from src.domain.temporalidad import TEMPORALIDADES


def test_temporalidades():
    assert TEMPORALIDADES["H1"].superior == "H4" and TEMPORALIDADES["H4"].superior == "D1"
    assert TEMPORALIDADES["H1"].duracion == pd.Timedelta("1h")
    assert TEMPORALIDADES["H4"].duracion == pd.Timedelta("4h")
    assert TEMPORALIDADES["H1"].duracion_superior == pd.Timedelta("4h")
    assert TEMPORALIDADES["H4"].duracion_superior == pd.Timedelta("1D")
