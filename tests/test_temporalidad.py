import pandas as pd

from src.domain import temporalidad
from src.domain.temporalidad import TEMPORALIDADES


def test_temporalidades():
    assert TEMPORALIDADES["H1"].duracion == pd.Timedelta("1h")
    assert TEMPORALIDADES["H4"].duracion == pd.Timedelta("4h")
    assert set(TEMPORALIDADES) == {"H1", "H4"}


def test_sin_gatillo_no_hace_falta_contar_velas_cerradas():
    assert not hasattr(temporalidad, "velas_cerradas")
