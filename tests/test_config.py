from pathlib import Path

import pytest

from src.domain.filtros import (FiltroAdx, FiltroAgotamiento, FiltroCaidaSeparacionDI, FiltroHorario,
                                FiltroRecorrido, FiltroRsi, FiltroSeparacionDI)
from src.domain.ruptura import ParametrosRuptura
from src.application.noticias import ParametrosNoticias
from src.application.silencio import ParametrosSilencio
from src.infrastructure.config.campos import NOMBRES, NOMBRES_PROBADOR
from src.infrastructure.config.entorno import ConfigError, leer_env
from src.infrastructure.config.montaje import cargar, cargar_probador

EJEMPLO = Path(__file__).resolve().parent.parent / ".env.example"


def entorno(tmp_path, **cambios):
    return {**leer_env(EJEMPLO), "HISTORICOS_DIR": str(tmp_path), "LOG_RUTA": str(tmp_path / "v3.log"),
            "REGISTRO_DIARIO_RUTA": str(tmp_path / "registro_diario.jsonl"), **cambios}


def filtro(filtros, tipo):
    return next(f for f in filtros if isinstance(f, tipo))


def test_el_ejemplo_es_una_configuracion_valida(tmp_path):
    cfg = cargar(entorno(tmp_path))
    assert cfg.historicos_dir == tmp_path
    assert cfg.lectura.periodo_wilder == 14 and cfg.lectura.ema_periodo == 20
    eurusd, usdjpy = cfg.filtros_par("EURUSD"), cfg.filtros_par("USDJPY")
    assert filtro(eurusd, FiltroHorario) == FiltroHorario(9, 21) and filtro(usdjpy, FiltroHorario) == FiltroHorario(2, 21)
    assert cfg.riesgo.spread_max_frac_sl == 0.10
    assert filtro(usdjpy, FiltroAgotamiento) == filtro(eurusd, FiltroAgotamiento) == FiltroAgotamiento(2.5)
    assert cfg.lateral.senales[0].max_atr == 1.5 and filtro(eurusd, FiltroSeparacionDI).minimo == 0.05
    assert cfg.lateral.senales_min == 2


def test_los_filtros_van_en_el_orden_de_los_motivos(tmp_path):
    cfg = cargar(entorno(tmp_path))
    assert [type(f) for f in cfg.filtros_par("EURUSD")] == [
        type(cfg.lateral), FiltroSeparacionDI, FiltroCaidaSeparacionDI, FiltroAdx, FiltroHorario, FiltroAgotamiento,
        FiltroRecorrido, FiltroRsi]


def test_si_falta_un_parametro_no_arranca_y_dice_cual(tmp_path):
    e = entorno(tmp_path)
    del e["SPREAD_MAX_FRAC_SL"]
    with pytest.raises(ConfigError, match="SPREAD_MAX_FRAC_SL"):
        cargar(e)


def test_un_parametro_vacio_cuenta_como_ausente(tmp_path):
    with pytest.raises(ConfigError, match="HISTORICOS_DIR"):
        cargar(entorno(tmp_path, HISTORICOS_DIR="  "))


def test_informa_de_todos_los_fallos_a_la_vez(tmp_path):
    e = entorno(tmp_path, PERIODO_WILDER="catorce")
    del e["EMA_PERIODO"]
    with pytest.raises(ConfigError) as error:
        cargar(e)
    assert "PERIODO_WILDER" in str(error.value) and "EMA_PERIODO" in str(error.value)


def test_una_ruta_inexistente_no_es_valida(tmp_path):
    with pytest.raises(ConfigError, match="HISTORICOS_DIR.*no es una carpeta"):
        cargar(entorno(tmp_path, HISTORICOS_DIR=str(tmp_path / "nada")))


def test_leer_env_ignora_comentarios_y_quita_comillas(tmp_path):
    archivo = tmp_path / ".env"
    archivo.write_text('# comentario\n\nA=1\nB = "dos"\nC=a=b\n', encoding="utf-8")
    assert leer_env(archivo) == {"A": "1", "B": "dos", "C": "a=b"}


def test_leer_env_lee_utf8_aunque_el_sistema_no_lo_sea(tmp_path):
    archivo = tmp_path / ".env"
    archivo.write_text("# Índice de pérdidas\nA=1\n", encoding="utf-8")
    assert leer_env(archivo) == {"A": "1"}


def test_env_example_documenta_cada_parametro_con_un_comentario_encima():
    lineas = EJEMPLO.read_text(encoding="utf-8").splitlines()
    for nombre in NOMBRES + NOMBRES_PROBADOR:
        pos = next(i for i, l in enumerate(lineas) if l.startswith(f"{nombre}="))
        assert pos > 0 and lineas[pos - 1].startswith("#"), nombre


def test_env_example_no_tiene_parametros_que_nadie_lee():
    assert set(leer_env(EJEMPLO)) == set(NOMBRES) | set(NOMBRES_PROBADOR)


def test_la_operativa_arranca_sin_los_parametros_del_probador(tmp_path):
    e = entorno(tmp_path)
    for nombre in NOMBRES_PROBADOR:
        del e[nombre]
    cargar(e)


def test_los_parametros_del_probador_se_leen_aparte(tmp_path):
    p = cargar_probador(entorno(tmp_path))
    assert p.equity_eur > 0 and p.tramos > 0
    assert p.spreads_pips["EURUSD"] > 0 and p.spreads_pips["USDJPY"] > 0


def test_si_falta_un_parametro_del_probador_no_arranca_y_dice_cual(tmp_path):
    e = entorno(tmp_path)
    del e["PROBADOR_EQUITY_EUR"]
    with pytest.raises(ConfigError, match="PROBADOR_EQUITY_EUR"):
        cargar_probador(e)


@pytest.mark.parametrize("spreads", ["no es json", "[1, 2]", "{}", '{"EURUSD": 0}', '{"EURUSD": "ancho"}'])
def test_spreads_del_probador_mal_formados_no_arrancan(tmp_path, spreads):
    with pytest.raises(ConfigError, match="PROBADOR_SPREADS_PIPS"):
        cargar_probador(entorno(tmp_path, PROBADOR_SPREADS_PIPS=spreads))


def test_el_ejemplo_trae_la_tabla_de_pares_y_los_datos_de_la_api(tmp_path):
    cfg = cargar(entorno(tmp_path))
    eurusd = cfg.pares["EURUSD"]
    assert eurusd.habilitado and eurusd.pip_size == 0.0001 and eurusd.tamano_contrato == 100000
    assert eurusd.simbolo_eur == "EURUSD"
    assert cfg.pares["USDJPY"].pip_size == 0.01 and cfg.pares["USDJPY"].simbolo_eur == "EURJPY"
    assert cfg.mt5_http_url.startswith("http") and cfg.mt5_http_timeout_s > 0
    assert cfg.internal_token and cfg.database_url.startswith("postgresql://")


def test_par_domain_combina_la_tabla_con_los_parametros_globales(tmp_path):
    cfg = cargar(entorno(tmp_path))
    par = cfg.par("USDCHF")
    assert par.simbolo == "USDCHF" and par.pip_size == 0.0001
    assert par.lote_paso == cfg.lote_paso and par.lote_max == cfg.lote_max
    assert par.riesgo_pct == cfg.riesgo_pct and par.bloqueo_min_eur == cfg.bloqueo_min_eur


def test_un_par_no_configurado_o_deshabilitado_no_tiene_par_operable(tmp_path):
    cfg = cargar(entorno(tmp_path))
    with pytest.raises(KeyError):
        cfg.par("XAUUSD")


@pytest.mark.parametrize("pares", [
    "no es json",
    '[{"simbolo":"EURUSD"}]',
    '[{"simbolo":"EURUSD","habilitado":true,"pip_size":0,"tamano_contrato":100000,"simbolo_eur":"EURUSD"}]',
    '[{"simbolo":"EURUSD","habilitado":"si","pip_size":0.0001,"tamano_contrato":100000,"simbolo_eur":"EURUSD","hora_desde":9,"hora_hasta":21}]',
    '[{"simbolo":"EURUSD","habilitado":true,"pip_size":0.0001,"tamano_contrato":100000,"simbolo_eur":"EURUSD"}]',                                    # sin horario
    '[{"simbolo":"EURUSD","habilitado":true,"pip_size":0.0001,"tamano_contrato":100000,"simbolo_eur":"EURUSD","hora_desde":21,"hora_hasta":9}]',
    '[{"simbolo":"EURUSD","habilitado":true,"pip_size":0.0001,"tamano_contrato":100000,"simbolo_eur":"EURUSD","hora_desde":9,"hora_hasta":25}]',
    '[{"simbolo":"EURUSD","habilitado":true,"pip_size":0.0001,"tamano_contrato":100000,"simbolo_eur":"EURUSD","hora_desde":9.5,"hora_hasta":21}]',
])
def test_pares_mal_formados_no_arrancan(tmp_path, pares):
    with pytest.raises(ConfigError, match="PAIRS"):
        cargar(entorno(tmp_path, PAIRS=pares))


def test_la_configuracion_monta_los_pares_del_ciclo(tmp_path):
    cfg = cargar(entorno(tmp_path))
    pares = cfg.pares_ciclo()
    assert set(pares) == set(cfg.pares)
    chf = pares["USDCHF"]
    assert chf.simbolo_eur == "EURCHF" and chf.habilitado and chf.configuracion.par == cfg.par("USDCHF")
    assert chf.configuracion.lectura == cfg.lectura and chf.configuracion.cuenta == cfg.cuenta
    assert not pares["AUDNZD"].habilitado
    assert cfg.velas_h1 > 0 and cfg.velas_h4 > 0


def test_la_ruptura_h4_llega_al_ciclo(tmp_path):
    p = cargar(entorno(tmp_path)).parametros_ciclo()
    assert p.ruptura == ParametrosRuptura(velas=55, horas=(20, 0), entrada_min=60, sl_atr=2.0, tp_atr=2.0)
    assert p.velas_h4 == 200


@pytest.mark.parametrize("horas", ["20", "[24]", "[-1]", "[20.5]", '["20"]'])
def test_horas_de_ruptura_mal_formadas_no_arrancan(tmp_path, horas):
    with pytest.raises(ConfigError, match="RUPTURA_HORAS"):
        cargar(entorno(tmp_path, RUPTURA_HORAS=horas))


def test_la_temporalidad_es_obligatoria_y_llega_al_ciclo(tmp_path):
    cfg = cargar(entorno(tmp_path, TEMPORALIDAD="H1"))
    p = cfg.parametros_ciclo()
    assert p.temporalidad.nombre == "H1" and p.velas == cfg.velas_h1
    cfg = cargar(entorno(tmp_path, TEMPORALIDAD="H4"))
    p = cfg.parametros_ciclo()
    assert p.temporalidad.nombre == "H4" and p.velas == cfg.velas_h4


@pytest.mark.parametrize("valor", [None, "M15"])
def test_temporalidad_ausente_o_desconocida(tmp_path, valor):
    e = entorno(tmp_path)
    if valor is None:
        del e["TEMPORALIDAD"]
    else:
        e["TEMPORALIDAD"] = valor
    with pytest.raises(ConfigError, match="TEMPORALIDAD"):
        cargar(e)


def test_ya_no_hay_ventana_del_gatillo(tmp_path):
    e = entorno(tmp_path)
    e.pop("GATILLO_VENTANA_VELAS", None)
    assert not hasattr(cargar(e).pares_ciclo()["EURUSD"].configuracion, "gatillo_ventana_velas")


def test_la_separacion_de_los_di_es_un_filtro_obligatorio_y_llega_al_ciclo(tmp_path):
    cfg = cargar(entorno(tmp_path, DI_SEPARACION_MIN="0.25"))
    assert all(filtro(p.configuracion.filtros, FiltroSeparacionDI).minimo == 0.25 for p in cfg.pares_ciclo().values())
    assert not hasattr(cfg.pares_ciclo()["EURUSD"].configuracion, "gatillo_di_separacion_min")
    e = entorno(tmp_path)
    del e["DI_SEPARACION_MIN"]
    with pytest.raises(ConfigError, match="DI_SEPARACION_MIN"):
        cargar(e)


def test_el_lateral_no_tiene_senales_de_atr_ni_de_adx(tmp_path):
    e = entorno(tmp_path)
    e.pop("LATERAL_ADX_MAX", None)
    lateral = cargar(e).lateral
    assert not hasattr(lateral, "atr_pct_max") and not hasattr(lateral, "adx_max")


def test_el_horario_de_cada_par_llega_a_su_ciclo_y_ya_no_hay_horario_global(tmp_path):
    e = entorno(tmp_path)
    for k in ("HORA_APERTURA_DESDE", "HORA_APERTURA_HASTA"):
        e.pop(k, None)
    pares = cargar(e).pares_ciclo()
    horas = {s: filtro(pares[s].configuracion.filtros, FiltroHorario).desde for s in ("USDJPY", "EURUSD")}
    assert horas == {"USDJPY": 2, "EURUSD": 9}


def test_un_par_no_configurado_no_tiene_filtros(tmp_path):
    with pytest.raises(KeyError):
        cargar(entorno(tmp_path)).filtros_par("XAUUSD")


def test_la_ventana_de_entrada_ya_no_existe(tmp_path):
    e = entorno(tmp_path)
    e.pop("VENTANA_ENTRADA_MIN", None)
    assert not hasattr(cargar(e), "ventana_entrada_min")


def test_el_ejemplo_trae_donde_escucha_la_api(tmp_path):
    cfg = cargar(entorno(tmp_path))
    assert cfg.api_host and cfg.api_puerto > 0


def test_la_ventana_de_las_alertas_es_obligatoria(tmp_path):
    assert cargar(entorno(tmp_path)).alerta_ventana_s == 600.0
    e = entorno(tmp_path)
    del e["ALERTA_VENTANA_S"]
    with pytest.raises(ConfigError, match="ALERTA_VENTANA_S"):
        cargar(e)


def test_la_tolerancia_del_reloj_es_obligatoria(tmp_path):
    assert cargar(entorno(tmp_path)).reloj_tolerancia_min == 5.0
    e = entorno(tmp_path)
    del e["RELOJ_TOLERANCIA_MIN"]
    with pytest.raises(ConfigError, match="RELOJ_TOLERANCIA_MIN"):
        cargar(e)


def test_el_limite_de_pnl_de_un_cierre_es_obligatorio_y_llega_al_cierre(tmp_path):
    p = cargar(entorno(tmp_path)).parametros_cierre()
    assert p.pnl_max_frac_equity == 0.2 and p.comision_por_lote_eur == cargar(entorno(tmp_path)).riesgo.comision_por_lote_eur
    pares = cargar(entorno(tmp_path)).pares_ciclo()
    assert p.pip_precio == {s: par.configuracion.par.pip_size for s, par in pares.items()}
    e = entorno(tmp_path)
    del e["CIERRE_PNL_MAX_FRAC_EQUITY"]
    with pytest.raises(ConfigError, match="CIERRE_PNL_MAX_FRAC_EQUITY"):
        cargar(e)


@pytest.mark.parametrize("nombre", ["CONCILIACION_CADA_MIN", "CONCILIACION_GRACIA_MIN"])
def test_la_conciliacion_se_configura_entera(tmp_path, nombre):
    cfg = cargar(entorno(tmp_path))
    assert (cfg.conciliacion_cada_min, cfg.conciliacion_gracia_min) == (5.0, 10.0)
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


NOTICIAS = ["NOTICIAS_URL", "NOTICIAS_TIMEOUT_S", "NOTICIAS_IMPACTOS", "NOTICIAS_VENTANA_MIN", "NOTICIAS_CACHE_MIN",
            "NOTICIAS_REINTENTO_MIN"]


@pytest.mark.parametrize("nombre", NOTICIAS)
def test_las_noticias_se_configuran_enteras(tmp_path, nombre):
    cfg = cargar(entorno(tmp_path))
    assert cfg.parametros_noticias() == ParametrosNoticias(("High",), 15.0, 240.0, 10.0)
    assert cfg.noticias_url.startswith("https://") and cfg.noticias_timeout_s > 0
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


@pytest.mark.parametrize("impactos", ["High", "[]", '["Alto"]', "[1]"])
def test_los_impactos_son_una_lista_de_los_del_calendario(tmp_path, impactos):
    with pytest.raises(ConfigError, match="NOTICIAS_IMPACTOS"):
        cargar(entorno(tmp_path, NOTICIAS_IMPACTOS=impactos))


VIGILANCIA = ["SILENCIO_CADA_MIN", "SILENCIO_MAX_MIN", "MERCADO_CIERRE", "MERCADO_APERTURA", "SALUD_TIMEOUT_S",
              "LOG_RUTA", "LOG_MAX_BYTES", "LOG_COPIAS"]


@pytest.mark.parametrize("nombre", VIGILANCIA)
def test_la_vigilancia_se_configura_entera(tmp_path, nombre):
    cfg = cargar(entorno(tmp_path))
    assert cfg.parametros_silencio() == ParametrosSilencio(10.0, (5, 0), (0, 0))
    assert (cfg.silencio_cada_min, cfg.salud_timeout_s, cfg.log_max_bytes, cfg.log_copias) == (5.0, 5.0, 10_000_000, 5)
    assert cfg.log_ruta == tmp_path / "v3.log"
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


@pytest.mark.parametrize("valor", ["5", "[5]", "[7, 0]", "[5, 24]", "[5.5, 0]", '["sabado", 0]'])
def test_el_cierre_del_mercado_es_dia_y_hora_del_broker(tmp_path, valor):
    with pytest.raises(ConfigError, match="MERCADO_CIERRE"):
        cargar(entorno(tmp_path, MERCADO_CIERRE=valor))


def test_la_carpeta_del_log_debe_existir(tmp_path):
    with pytest.raises(ConfigError, match="LOG_RUTA"):
        cargar(entorno(tmp_path, LOG_RUTA=str(tmp_path / "no" / "v3.log")))


@pytest.mark.parametrize("nombre", ["EQUITY_FOTO_CADA_MIN", "REGISTRO_DIARIO_RUTA"])
def test_la_curva_y_el_registro_diario_se_configuran(tmp_path, nombre):
    cfg = cargar(entorno(tmp_path))
    assert cfg.equity_foto_cada_min == 1.0 and cfg.registro_diario_ruta == tmp_path / "registro_diario.jsonl"
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


@pytest.mark.parametrize("nombre", ["ORDEN_DESVIO_MAX_PIPS", "ORDEN_DUPLICADA_MAX_PIPS", "ORDEN_EDAD_MAX_H"])
def test_las_validaciones_de_la_orden_se_configuran(tmp_path, nombre):
    from src.application.ordenes import ParametrosOrden
    assert cargar(entorno(tmp_path)).parametros_orden() == ParametrosOrden(10.0, 1.0, 48.0)
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


def test_la_caida_de_la_separacion_se_configura(tmp_path):
    assert filtro(cargar(entorno(tmp_path)).filtros_par("GBPCAD"), FiltroCaidaSeparacionDI) == FiltroCaidaSeparacionDI(0.05)
    e = entorno(tmp_path)
    del e["DI_SEPARACION_CAIDA_MAX"]
    with pytest.raises(ConfigError, match="DI_SEPARACION_CAIDA_MAX"):
        cargar(e)


@pytest.mark.parametrize("valor", [None, ""])
def test_el_adx_minimo_es_obligatorio(tmp_path, valor):
    assert filtro(cargar(entorno(tmp_path)).filtros_par("EURUSD"), FiltroAdx) == FiltroAdx(0.0)
    e = entorno(tmp_path)
    if valor is None:
        del e["ADX_MIN"]
    else:
        e["ADX_MIN"] = valor
    with pytest.raises(ConfigError, match="ADX_MIN"):
        cargar(e)


@pytest.mark.parametrize("nombre", ["RSI_MAX_COMPRA", "RSI_MIN_VENTA"])
def test_el_rsi_se_configura_y_es_obligatorio(tmp_path, nombre):
    assert filtro(cargar(entorno(tmp_path)).filtros_par("USDJPY"), FiltroRsi) == FiltroRsi(0.65, 0.35)
    e = entorno(tmp_path)
    del e[nombre]
    with pytest.raises(ConfigError, match=nombre):
        cargar(e)


def test_el_bloqueo_tras_perdida_se_activa_con_su_numero_de_velas(tmp_path):
    import pandas as pd
    from src.domain.bloqueo_perdida import BloqueoPerdida
    activo = cargar(entorno(tmp_path, BLOQUEO_TRAS_PERDIDA="true", BLOQUEO_TRAS_PERDIDA_VELAS="3", TEMPORALIDAD="H1"))
    esperado = BloqueoPerdida(3, pd.Timedelta("1h"))
    assert all(p.configuracion.bloqueo_perdida == esperado for p in activo.pares_ciclo().values())
    apagado = cargar(entorno(tmp_path, BLOQUEO_TRAS_PERDIDA="false"))
    assert all(p.configuracion.bloqueo_perdida is None for p in apagado.pares_ciclo().values())


@pytest.mark.parametrize("nombre,valor", [("BLOQUEO_TRAS_PERDIDA", "si"), ("BLOQUEO_TRAS_PERDIDA", "1"),
                                          ("BLOQUEO_TRAS_PERDIDA_VELAS", "0"), ("BLOQUEO_TRAS_PERDIDA_VELAS", "2.5")])
def test_el_bloqueo_tras_perdida_solo_admite_true_o_false_y_velas_enteras_positivas(tmp_path, nombre, valor):
    with pytest.raises(ConfigError, match=f"{nombre}:"):
        cargar(entorno(tmp_path, **{nombre: valor}))


def test_el_ratio_tp_sl_minimo_se_configura_y_es_obligatorio(tmp_path):
    assert cargar(entorno(tmp_path)).riesgo.ratio_tp_sl_min == 1.0
    assert cargar(entorno(tmp_path, RATIO_TP_SL_MIN="1.2")).riesgo.ratio_tp_sl_min == 1.2
    e = entorno(tmp_path)
    del e["RATIO_TP_SL_MIN"]
    with pytest.raises(ConfigError, match="RATIO_TP_SL_MIN"):
        cargar(e)


def test_el_recorrido_maximo_se_configura_para_todos_los_pares_y_es_obligatorio(tmp_path):
    cfg = cargar(entorno(tmp_path))
    assert filtro(cfg.filtros_par("USDJPY"), FiltroRecorrido) == filtro(cfg.filtros_par("EURUSD"), FiltroRecorrido) == (
        FiltroRecorrido(3.0))
    otro = cargar(entorno(tmp_path, RECORRIDO_MAX_ATR="3.5"))
    assert filtro(otro.filtros_par("EURUSD"), FiltroRecorrido) == FiltroRecorrido(3.5)
    e = entorno(tmp_path)
    del e["RECORRIDO_MAX_ATR"]
    with pytest.raises(ConfigError, match="RECORRIDO_MAX_ATR"):
        cargar(e)
