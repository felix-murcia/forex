from src.domain.cuenta import EstadoCuenta, ParametrosCuenta, motivos_cuenta

P = ParametrosCuenta(perdida_diaria_max_frac=0.05, caida_max_frac=0.15, max_posiciones_par=1,
                     max_posiciones_total=3, max_misma_direccion=2, riesgo_total_max_frac=0.05)


def estado(**cambios):
    base = dict(equity=1000.0, equity_inicio_dia=1000.0, equity_maxima=1000.0, abiertas_par=0,
                abiertas_total=0, abiertas_misma_direccion=0, riesgo_abierto_eur=0.0)
    return EstadoCuenta(**{**base, **cambios})


def test_cuenta_sana_no_tiene_motivos():
    assert motivos_cuenta(estado(), P) == []


def test_perdida_diaria_en_el_limite_bloquea():
    assert motivos_cuenta(estado(equity=960.0), P) == []
    assert "pérdida diaria" in motivos_cuenta(estado(equity=950.0), P)[0]


def test_caida_desde_el_maximo_bloquea():
    assert "caída máxima" in motivos_cuenta(estado(equity=850.0, equity_maxima=1000.0, equity_inicio_dia=850.0), P)[0]


def test_cupos_de_posiciones():
    assert "por par" in motivos_cuenta(estado(abiertas_par=1), P)[0]
    assert "total" in motivos_cuenta(estado(abiertas_total=3), P)[0]
    assert "misma dirección" in motivos_cuenta(estado(abiertas_misma_direccion=2), P)[0]


def test_riesgo_agregado_en_el_tope_bloquea():
    assert motivos_cuenta(estado(riesgo_abierto_eur=49.0), P) == []
    assert "riesgo agregado" in motivos_cuenta(estado(riesgo_abierto_eur=50.0), P)[0]


def test_acumula_todos_los_motivos():
    assert len(motivos_cuenta(estado(abiertas_par=1, abiertas_total=3), P)) == 2


def test_un_equity_no_positivo_o_sin_base_bloquea_y_se_nombra():
    assert "sin equity" in motivos_cuenta(estado(equity=0.0), P)[0]
    assert "sin equity" in motivos_cuenta(estado(equity_inicio_dia=0.0), P)[0]


def test_un_pnl_inverosimil_mueve_mas_de_la_fraccion_del_equity():
    from src.domain.cuenta import pnl_inverosimil
    assert pnl_inverosimil(200.01, 1000.0, 0.2) and pnl_inverosimil(-200.01, 1000.0, 0.2)
    assert not pnl_inverosimil(200.0, 1000.0, 0.2) and not pnl_inverosimil(-50.0, 1000.0, 0.2)
