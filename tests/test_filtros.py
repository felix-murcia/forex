import math

from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo

P = ParametrosFiltros(hora_desde=9, hora_hasta=21, agotamiento_max_atr=1.5, di_separacion_min=0.10)


def motivos(direccion=1, hora=12, extension=0.0, separacion=0.5, lateral=False):
    return motivos_bloqueo(direccion, hora, extension, separacion, lateral, P)


def test_el_adx_ya_no_es_filtro():
    import inspect
    assert "adx" not in inspect.signature(motivos_bloqueo).parameters
    assert not hasattr(P, "adx_min")


def test_el_rsi_ya_no_es_filtro():
    import inspect
    assert "rsi" not in inspect.signature(motivos_bloqueo).parameters
    assert not hasattr(P, "rsi_max_compra") and not hasattr(P, "rsi_min_venta")


def test_sin_motivos_se_puede_abrir():
    assert motivos() == []


def test_horario_incluye_el_inicio_y_excluye_el_final():
    assert motivos(hora=9) == [] and motivos(hora=20) == []
    assert "horario" in motivos(hora=8)[0] and "horario" in motivos(hora=21)[0]


def test_el_spread_ya_no_es_un_filtro_sino_parte_del_riesgo():
    import inspect
    assert "spread_pips" not in inspect.signature(motivos_bloqueo).parameters and not hasattr(P, "spread_max_pips")


def test_motivos_bloqueo_no_acepta_tendencia():
    import inspect
    assert "tendencia" not in inspect.signature(motivos_bloqueo).parameters


def test_agotamiento_solo_en_la_direccion_de_la_senal():
    assert "agotamiento" in motivos(direccion=1, extension=1.6)[0]
    assert "agotamiento" in motivos(direccion=-1, extension=-1.6)[0]
    assert motivos(direccion=1, extension=-1.6) == []


def test_lateral_va_primero_y_los_motivos_se_acumulan():
    assert motivos(lateral=True, hora=3)[0].startswith("mercado lateral")
    assert len(motivos(lateral=True, hora=3, extension=3.0)) == 3


def test_la_separacion_de_los_di_debe_superar_el_minimo():
    assert motivos(separacion=0.11) == []
    assert "separación DI" in motivos(separacion=0.10)[0]
    assert "separación DI" in motivos(separacion=-0.3)[0]


def test_sin_separacion_de_los_di_bloquea_y_se_nombra():
    assert "sin dato: separación DI" in motivos(separacion=math.nan)
    assert "sin dato: separación DI" in motivos(separacion=None)


def test_un_dato_que_falta_bloquea_y_se_nombra():
    for campo in ("extension", "lateral"):
        valor = {campo: None if campo == "lateral" else math.nan}
        assert f"sin dato: {campo}" in motivos(**valor)


def test_extension_en_precio_solo_suma_si_el_precio_avanza_a_favor():
    assert extension_en_precio(0.5, 1, 100.0, 101.0, 2.0) == 1.0
    assert extension_en_precio(0.5, 1, 100.0, 99.0, 2.0) == 0.5
    assert extension_en_precio(-0.5, -1, 100.0, 99.0, 2.0) == -1.0
