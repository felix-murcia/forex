from dataclasses import replace

from src.domain.filtros import (Contexto, FiltroAdx, FiltroAgotamiento, FiltroCaidaSeparacionDI, FiltroHorario,
                                FiltroRecorrido, FiltroRsi, FiltroSeparacionDI,
                                extension_en_precio,
                                motivos_bloqueo)
from src.domain.lectura import Lectura

BASE = Lectura(cierre=1.1, atr=0.001, mas_di=0.30, menos_di=0.10, ema=1.1, macd_hist=0.0, sma=1.1,
               sma_referencia=1.1, cierre_referencia=1.1, mas_di_cerrada=0.30, menos_di_cerrada=0.10,
               adx=0.25, rsi=0.50)
FILTROS = (FiltroSeparacionDI(0.10), FiltroHorario(9, 21), FiltroAgotamiento(1.5))


class Fijo:
    """Filtro de prueba que siempre da el mismo motivo."""
    def __init__(self, motivo):
        self._motivo = motivo

    def motivo(self, c):
        return self._motivo


def contexto(direccion=1, hora=12, precio=None, **lectura):
    l = replace(BASE, **lectura)
    return Contexto(l, direccion, hora, l.cierre if precio is None else precio)


def motivos(**kw):
    return motivos_bloqueo(FILTROS, contexto(**kw))


def test_sin_motivos_se_puede_abrir():
    assert motivos() == []


def test_motivos_bloqueo_recorre_los_filtros_en_orden_y_acumula():
    filtros = (Fijo("a"), Fijo(None), Fijo("b"))
    assert motivos_bloqueo(filtros, contexto()) == ["a", "b"]


def test_horario_incluye_el_inicio_y_excluye_el_final():
    assert motivos(hora=9) == [] and motivos(hora=20) == []
    assert motivos(hora=8) == ["fuera de horario: 8h del bróker (se abre de 9 a 21)"]
    assert "horario" in motivos(hora=21)[0]


def test_agotamiento_solo_en_la_direccion_de_la_senal():
    assert motivos(direccion=1, ema=1.1 - 0.0016) == ["agotamiento: 1.6 ATR de la EMA (máx. 1.5)"]
    assert motivos(direccion=-1, ema=1.1 + 0.0016, mas_di=0.10, menos_di=0.30) == [
        "agotamiento: 1.6 ATR de la EMA (máx. 1.5)"]
    assert motivos(direccion=1, ema=1.1 + 0.0016) == []


def test_el_agotamiento_se_mide_en_el_precio_de_entrada():
    assert motivos(direccion=1, ema=1.1 - 0.0010, precio=1.1006) != []     # 1,0 ATR al cierre, 1,6 al precio


def test_la_separacion_de_los_di_debe_superar_el_minimo():
    assert motivos(mas_di=0.21) == []
    assert motivos(mas_di=0.20) == ["separación DI 0.10 <= 0.1"]
    assert "separación DI" in motivos(direccion=-1)[0]


def test_un_dato_que_falta_bloquea_y_se_nombra():
    assert motivos(mas_di=None) == ["sin dato: separación DI"]
    assert motivos(atr=None) == ["sin dato: extension"]


def test_extension_en_precio_solo_suma_si_el_precio_avanza_a_favor():
    assert extension_en_precio(0.5, 1, 100.0, 101.0, 2.0) == 1.0
    assert extension_en_precio(0.5, 1, 100.0, 99.0, 2.0) == 0.5
    assert extension_en_precio(-0.5, -1, 100.0, 99.0, 2.0) == -1.0


CAIDA = FiltroCaidaSeparacionDI(0.05)


def test_la_separacion_que_cae_desde_la_vela_cerrada_bloquea():
    # GBPCAD 24-12 15:46: de 0,133 en la vela cerrada a 0,054 con la vela en formación
    c = contexto(mas_di=0.245, menos_di=0.191, mas_di_cerrada=0.272, menos_di_cerrada=0.139)
    assert CAIDA.motivo(c) == "separación DI cayendo: 0.13 -> 0.05 (caída máx. 0.05)"


def test_una_caida_pequena_o_una_subida_dejan_pasar():
    assert CAIDA.motivo(contexto(mas_di=0.35, menos_di=0.10)) is None
    assert CAIDA.motivo(contexto(mas_di=0.26, menos_di=0.10)) is None          # cae 0,04


def test_en_venta_la_separacion_es_la_del_menos_di():
    venta = dict(direccion=-1, mas_di=0.10, menos_di=0.30, mas_di_cerrada=0.10, menos_di_cerrada=0.40)
    assert CAIDA.motivo(contexto(**venta)).startswith("separación DI cayendo: 0.30 -> 0.20")
    assert CAIDA.motivo(contexto(**{**venta, "menos_di_cerrada": 0.32})) is None


def test_sin_los_di_de_la_vela_cerrada_no_se_abre():
    assert CAIDA.motivo(contexto(mas_di_cerrada=None)) == "sin dato: separación DI de la vela cerrada"
    assert CAIDA.motivo(contexto(menos_di=None)) == "sin dato: separación DI de la vela cerrada"


def test_adx_por_debajo_del_minimo_bloquea():
    assert FiltroAdx(0.20).motivo(contexto(adx=0.15)) == "ADX 0.15 < 0.2"
    assert FiltroAdx(0.20).motivo(contexto(adx=0.20)) is None and FiltroAdx(0.20).motivo(contexto()) is None


def test_adx_minimo_0_nunca_bloquea_con_dato():
    assert FiltroAdx(0.0).motivo(contexto(adx=0.0)) is None


def test_sin_adx_no_se_abre():
    assert FiltroAdx(0.0).motivo(contexto(adx=None)) == "sin dato: ADX"


RSI = FiltroRsi(0.65, 0.35)


def test_no_se_compra_con_sobrecompra_ni_se_vende_con_sobreventa():
    assert RSI.motivo(contexto(rsi=0.65)) is None and RSI.motivo(contexto(rsi=0.10)) is None
    assert RSI.motivo(contexto(rsi=0.66)) == "RSI 0.66 por encima del máximo 0.65 para compra"
    assert RSI.motivo(contexto(direccion=-1, rsi=0.35)) is None and RSI.motivo(contexto(direccion=-1, rsi=0.90)) is None
    assert RSI.motivo(contexto(direccion=-1, rsi=0.34)) == "RSI 0.34 por debajo del mínimo 0.35 para venta"


def test_sin_rsi_no_se_abre():
    assert RSI.motivo(contexto(rsi=None)) == "sin dato: RSI"


RECORRIDO = FiltroRecorrido(3.0)


def test_un_recorrido_a_favor_mayor_que_el_maximo_bloquea():
    # EURUSD, orden 107: compró tras subir 4,2 ATR desde el cierre de hace 24 h
    assert RECORRIDO.motivo(contexto(cierre_referencia=1.1 - 0.0042)) == "recorrido: 4.2 ATR a favor (máx. 3.0)"
    assert RECORRIDO.motivo(contexto(direccion=-1, cierre_referencia=1.1 + 0.0042)) == (
        "recorrido: 4.2 ATR a favor (máx. 3.0)")


def test_un_recorrido_en_contra_no_bloquea():
    assert RECORRIDO.motivo(contexto(cierre_referencia=1.1 + 0.0042)) is None
    assert RECORRIDO.motivo(contexto(direccion=-1, cierre_referencia=1.1 - 0.0042)) is None


def test_en_usdjpy_un_recorrido_justo_en_el_maximo_deja_pasar():
    assert RECORRIDO.motivo(contexto(cierre=150.0, atr=0.5, cierre_referencia=148.5)) is None        # 3,0 ATR
    assert RECORRIDO.motivo(contexto(cierre=150.0, atr=0.5, cierre_referencia=148.25)) == (
        "recorrido: 3.5 ATR a favor (máx. 3.0)")


def test_sin_cierre_de_referencia_o_sin_atr_no_se_abre():
    assert RECORRIDO.motivo(contexto(cierre_referencia=None)) == "sin dato: recorrido"
    assert RECORRIDO.motivo(contexto(atr=None)) == "sin dato: recorrido"
