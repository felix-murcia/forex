import pandas as pd

from src.domain.bloqueo_perdida import BloqueoPerdida

H1 = pd.Timedelta("1h")
T = pd.Timestamp


def test_bloquea_el_resto_de_la_vela_de_la_perdida_y_las_velas_enteras_siguientes():
    b, perdida = BloqueoPerdida(velas=2, duracion=H1), T("2026-12-24 14:20")
    for ahora in ("2026-12-24 14:30", "2026-12-24 15:00", "2026-12-24 16:59"):
        assert b.motivo(T(ahora), perdida) == "pérdida reciente: cerró el 24/12 14:20, sin entradas hasta el 24/12 17:00"
    assert b.motivo(T("2026-12-24 17:00"), perdida) is None


def test_el_numero_de_velas_alarga_el_bloqueo():
    perdida = T("2026-12-24 14:20")
    assert BloqueoPerdida(1, H1).motivo(T("2026-12-24 16:00"), perdida) is None
    assert BloqueoPerdida(3, H1).motivo(T("2026-12-24 17:59"), perdida) is not None


def test_sin_perdidas_no_bloquea():
    assert BloqueoPerdida(2, H1).motivo(T("2026-12-24 15:00"), None) is None


def test_en_h4_las_velas_son_de_cuatro_horas():
    b, perdida = BloqueoPerdida(2, pd.Timedelta("4h")), T("2026-12-24 13:00")
    assert b.motivo(T("2026-12-24 23:59"), perdida) is not None
    assert b.motivo(T("2026-12-25 00:00"), perdida) is None
