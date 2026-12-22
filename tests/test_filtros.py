import math

from src.domain.filtros import ParametrosFiltros, extension_en_precio, motivos_bloqueo

P = ParametrosFiltros(hora_desde=9, hora_hasta=21, spread_max_pips=2.0, rsi_min_compra=0.40, rsi_max_compra=0.50,
                      rsi_min_venta=0.50, rsi_max_venta=0.60, agotamiento_max_atr=1.5)


def motivos(direccion=1, tendencia=1, hora=12, spread=1.0, extension=0.0, rsi=0.5, lateral=False, rsi_previo="a favor"):
    if rsi_previo == "a favor":  # por defecto, el RSI viene de más abajo (compra) o de más arriba (venta)
        rsi_previo = rsi - 0.01 * direccion
    return motivos_bloqueo(direccion, tendencia, hora, spread, extension, rsi, rsi_previo, lateral, P)


def test_sin_motivos_se_puede_abrir():
    assert motivos() == []


def test_horario_incluye_el_inicio_y_excluye_el_final():
    assert motivos(hora=9) == [] and motivos(hora=20) == []
    assert "horario" in motivos(hora=8)[0] and "horario" in motivos(hora=21)[0]


def test_spread_sobre_el_maximo():
    assert motivos(spread=2.0) == []
    assert "spread" in motivos(spread=2.1)[0]


def test_contra_la_tendencia_en_compra_y_en_venta():
    assert "tendencia" in motivos(direccion=1, tendencia=-1)[0]
    assert "tendencia" in motivos(direccion=-1, tendencia=1)[0]
    assert motivos(direccion=1, tendencia=0) == []


def test_agotamiento_solo_en_la_direccion_de_la_senal():
    assert "agotamiento" in motivos(direccion=1, extension=1.6)[0]
    assert "agotamiento" in motivos(direccion=-1, tendencia=-1, extension=-1.6)[0]
    assert motivos(direccion=1, extension=-1.6) == []


def test_rsi_compra_solo_entre_40_y_50_incluidos():
    assert motivos(direccion=1, rsi=0.50) == [] and motivos(direccion=1, rsi=0.40) == []
    assert "sobrecompra" in motivos(direccion=1, rsi=0.51)[0]
    assert "sobreventa" in motivos(direccion=1, rsi=0.39)[0]


def test_rsi_venta_solo_entre_50_y_60_incluidos():
    assert motivos(direccion=-1, tendencia=-1, rsi=0.50) == [] and motivos(direccion=-1, tendencia=-1, rsi=0.60) == []
    assert "sobreventa" in motivos(direccion=-1, tendencia=-1, rsi=0.49)[0]
    assert "sobrecompra" in motivos(direccion=-1, tendencia=-1, rsi=0.61)[0]


def test_rsi_compra_exige_que_suba_y_venta_que_baje():
    assert "no sube" in motivos(direccion=1, rsi=0.45, rsi_previo=0.46)[0]
    assert "no sube" in motivos(direccion=1, rsi=0.45, rsi_previo=0.45)[0]
    assert "no baja" in motivos(direccion=-1, tendencia=-1, rsi=0.55, rsi_previo=0.54)[0]
    assert "no baja" in motivos(direccion=-1, tendencia=-1, rsi=0.55, rsi_previo=0.55)[0]


def test_rsi_fuera_de_rango_y_sin_pendiente_da_los_dos_motivos():
    assert len(motivos(direccion=1, rsi=0.55, rsi_previo=0.56)) == 2


def test_lateral_va_primero_y_los_motivos_se_acumulan():
    assert motivos(lateral=True, hora=3)[0].startswith("mercado lateral")
    assert len(motivos(lateral=True, hora=3, spread=5.0)) == 3


def test_un_dato_que_falta_bloquea_y_se_nombra():
    for campo in ("spread", "extension", "rsi", "lateral"):
        valor = {campo: None if campo in ("spread", "lateral") else math.nan}
        assert f"sin dato: {campo}" in motivos(**valor)


def test_sin_rsi_previo_bloquea_y_se_nombra():
    assert "sin dato: rsi previo" in motivos(rsi_previo=math.nan)
    assert "sin dato: rsi previo" in motivos(rsi_previo=None)


def test_extension_en_precio_solo_suma_si_el_precio_avanza_a_favor():
    assert extension_en_precio(0.5, 1, 100.0, 101.0, 2.0) == 1.0
    assert extension_en_precio(0.5, 1, 100.0, 99.0, 2.0) == 0.5
    assert extension_en_precio(-0.5, -1, 100.0, 99.0, 2.0) == -1.0
