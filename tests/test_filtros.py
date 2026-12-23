import math

from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo

P = ParametrosFiltros(hora_desde=9, hora_hasta=21, spread_max_pips=2.0, rsi_max_compra=0.60, rsi_min_venta=0.40,
                      agotamiento_max_atr=1.5, adx_min=0.20)


def motivos(direccion=1, hora=12, spread=1.0, extension=0.0, rsi=0.5, lateral=False, adx=0.30):
    return motivos_bloqueo(direccion, hora, spread, extension, rsi, adx, lateral, P)


def test_adx_que_no_supera_el_minimo_bloquea():
    assert motivos(adx=0.21) == []
    assert motivos(adx=0.20) == ["ADX 0.20 no supera el mínimo 0.2"]
    assert motivos(direccion=-1, adx=0.15) == ["ADX 0.15 no supera el mínimo 0.2"]
    assert motivos(adx=math.nan) == ["sin dato: adx"]


def test_rsi_como_legacy_no_se_compra_por_encima_del_maximo_ni_se_vende_por_debajo_del_minimo():
    assert motivos(direccion=1, rsi=0.60) == [] and motivos(direccion=1, rsi=0.10) == []
    assert motivos(direccion=1, rsi=0.61) == ["RSI 0.61 por encima del máximo 0.6 para compra"]
    assert motivos(direccion=-1, rsi=0.40) == [] and motivos(direccion=-1, rsi=0.90) == []
    assert motivos(direccion=-1, rsi=0.39) == ["RSI 0.39 por debajo del mínimo 0.4 para venta"]


def test_el_rsi_no_exige_pendiente():
    import inspect
    assert "rsi_previo" not in inspect.signature(motivos_bloqueo).parameters


def test_sin_motivos_se_puede_abrir():
    assert motivos() == []


def test_horario_incluye_el_inicio_y_excluye_el_final():
    assert motivos(hora=9) == [] and motivos(hora=20) == []
    assert "horario" in motivos(hora=8)[0] and "horario" in motivos(hora=21)[0]


def test_spread_sobre_el_maximo():
    assert motivos(spread=2.0) == []
    assert "spread" in motivos(spread=2.1)[0]


def test_motivos_bloqueo_no_acepta_tendencia():
    import inspect
    assert "tendencia" not in inspect.signature(motivos_bloqueo).parameters


def test_agotamiento_solo_en_la_direccion_de_la_senal():
    assert "agotamiento" in motivos(direccion=1, extension=1.6)[0]
    assert "agotamiento" in motivos(direccion=-1, extension=-1.6)[0]
    assert motivos(direccion=1, extension=-1.6) == []


def test_lateral_va_primero_y_los_motivos_se_acumulan():
    assert motivos(lateral=True, hora=3)[0].startswith("mercado lateral")
    assert len(motivos(lateral=True, hora=3, spread=5.0)) == 3


def test_un_dato_que_falta_bloquea_y_se_nombra():
    for campo in ("spread", "extension", "rsi", "lateral"):
        valor = {campo: None if campo in ("spread", "lateral") else math.nan}
        assert f"sin dato: {campo}" in motivos(**valor)


def test_extension_en_precio_solo_suma_si_el_precio_avanza_a_favor():
    assert extension_en_precio(0.5, 1, 100.0, 101.0, 2.0) == 1.0
    assert extension_en_precio(0.5, 1, 100.0, 99.0, 2.0) == 0.5
    assert extension_en_precio(-0.5, -1, 100.0, 99.0, 2.0) == -1.0
