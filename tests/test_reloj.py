import pytest

from src.domain.reloj import desfase_horas

UTC = 1_766_570_000.0   # un instante cualquiera
HORA, MINUTO = 3600.0, 60.0


@pytest.mark.parametrize("horas", [2, 3, 0, -5, 12, -12])
def test_el_desfase_son_las_horas_enteras_que_el_broker_va_por_delante(horas):
    assert desfase_horas(UTC + horas * HORA, UTC, tolerancia_min=5) == horas


def test_una_hora_del_broker_algo_vieja_cuenta_dentro_de_la_tolerancia():
    assert desfase_horas(UTC + 2 * HORA - 4 * MINUTO, UTC, tolerancia_min=5) == 2
    assert desfase_horas(UTC + 2 * HORA - 5 * MINUTO, UTC, tolerancia_min=5) == 2
    assert desfase_horas(UTC + 2 * HORA + 3 * MINUTO, UTC, tolerancia_min=5) == 2


def test_lejos_de_una_hora_entera_no_hay_desfase():
    assert desfase_horas(UTC + 2 * HORA - 6 * MINUTO, UTC, tolerancia_min=5) is None
    assert desfase_horas(UTC + 2 * HORA + 30 * MINUTO, UTC, tolerancia_min=5) is None


def test_un_desfase_de_mas_de_12_horas_no_es_creible():
    assert desfase_horas(UTC + 13 * HORA, UTC, tolerancia_min=5) is None
    assert desfase_horas(UTC - 13 * HORA, UTC, tolerancia_min=5) is None
