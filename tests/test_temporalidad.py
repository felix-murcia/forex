import pandas as pd

from src.domain.temporalidad import TEMPORALIDADES


def test_temporalidades():
    assert TEMPORALIDADES["H1"].duracion == pd.Timedelta("1h")
    assert TEMPORALIDADES["H4"].duracion == pd.Timedelta("4h")
    assert set(TEMPORALIDADES) == {"H1", "H4"}
