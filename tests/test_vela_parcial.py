import numpy as np
import pandas as pd
import pytest

from src.domain.vela_parcial import con_vela_en_formacion, puntos_intra


def velas(filas, inicio, freq):
    indice = pd.date_range(inicio, periods=len(filas), freq=freq)
    return pd.DataFrame(filas, index=indice, columns=["open", "high", "low", "close"])


def m1_de(inicio, cierres, ancho=0.0002):
    c = np.asarray(cierres, dtype=float)
    return velas(list(zip(c, c + ancho, c - ancho, c)), inicio, "1min")


H = pd.Timedelta("1h")
CERRADAS = velas([(1.0, 1.2, 0.9, 1.1), (1.1, 1.3, 1.0, 1.2)], "2026-12-22 13:00", "1h")  # 13:00 y 14:00


def test_la_vela_parcial_toma_maximo_minimo_y_ultimo_cierre():
    m1 = m1_de("2026-12-22 15:00", [1.2000 + 0.0001 * k for k in range(30)])  # 15:00 a 15:29
    r = con_vela_en_formacion(CERRADAS, m1, pd.Timestamp("2026-12-22 15:20"), H)
    assert list(r.columns) == ["high", "low", "close"] and len(r) == 3
    assert r.index[-1] == pd.Timestamp("2026-12-22 15:00")
    parcial = m1.iloc[:20]  # las M1 15:00 a 15:19: la de 15:20 todavía no existe
    assert r["high"].iloc[-1] == parcial["high"].max() and r["low"].iloc[-1] == parcial["low"].min()
    assert r["close"].iloc[-1] == parcial["close"].iloc[-1]
    assert r.iloc[:2].equals(CERRADAS[["high", "low", "close"]])


def test_la_vela_parcial_sirve_igual_en_un_par_jpy():
    m1 = m1_de("2026-12-22 15:00", [160.00 + 0.01 * k for k in range(30)], ancho=0.02)
    r = con_vela_en_formacion(CERRADAS, m1, pd.Timestamp("2026-12-22 15:10"), H)
    assert r["close"].iloc[-1] == pytest.approx(160.09) and r["high"].iloc[-1] == pytest.approx(160.11)


def test_en_el_minuto_cero_no_hay_vela_parcial():
    m1 = m1_de("2026-12-22 15:00", [1.2] * 5)
    r = con_vela_en_formacion(CERRADAS, m1, pd.Timestamp("2026-12-22 15:00"), H)
    assert r.equals(CERRADAS[["high", "low", "close"]])


def test_sin_m1_en_la_hora_no_se_inventa_la_vela():
    m1 = m1_de("2026-12-22 14:00", [1.2] * 30)  # nada desde las 15:00
    assert con_vela_en_formacion(CERRADAS, m1, pd.Timestamp("2026-12-22 15:20"), H) is None


def test_las_velas_que_se_pasan_como_cerradas_deben_estarlo():
    m1 = m1_de("2026-12-22 15:00", [1.2] * 30)
    sin_cerrar = velas([(1.0, 1.2, 0.9, 1.1)], "2026-12-22 15:00", "1h")
    with pytest.raises(ValueError, match="cerrada"):
        con_vela_en_formacion(sin_cerrar, m1, pd.Timestamp("2026-12-22 15:20"), H)


def arrays(df):
    return {"t": df.index.to_numpy().astype("datetime64[s]").astype("int64").astype(float),
            "o": df["open"].to_numpy(), "h": df["high"].to_numpy(), "l": df["low"].to_numpy(), "c": df["close"].to_numpy()}


def mundo(horas=4, quitar=()):
    m1 = m1_de("2026-12-22 12:00", 1.1 + 0.0001 * np.arange(horas * 60))
    m1 = m1.drop(m1.index[list(quitar)]) if len(quitar) else m1
    h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return arrays(h1), arrays(m1)


def test_un_punto_cada_x_minutos_dentro_de_cada_hora_con_entrada_en_su_minuto():
    h1, m1 = mundo()
    puntos, saltados = puntos_intra(h1, m1, cada_min=15, calentamiento=0)
    assert saltados == 0 and len(puntos) == 3 * 4  # horas 1 a 3, cuatro puntos cada una
    hora1 = puntos[:4]
    assert [p.t_entrada - h1["t"][1] for p in hora1] == [0.0, 900.0, 1800.0, 2700.0]
    assert [p.i_h1 for p in hora1] == [0, 0, 0, 0]
    assert hora1[0].t_decision == h1["t"][0] + 3600.0 and hora1[1].t_decision == hora1[1].t_entrada
    assert hora1[0].precio_apertura == h1["o"][1]
    assert hora1[2].precio_apertura == m1["o"][int((hora1[2].t_entrada - m1["t"][0]) // 60)]


def test_un_hueco_de_m1_salta_sus_puntos_y_los_cuenta():
    # hora 1 (minutos 60-119): faltan los minutos :30 a :59
    h1, m1 = mundo(quitar=range(90, 120))
    puntos, saltados = puntos_intra(h1, m1, cada_min=15, calentamiento=0)
    assert saltados == 2 and len(puntos) == 3 * 4 - 2


def test_si_faltan_m1_al_principio_de_la_hora_los_puntos_siguientes_no_tienen_vela_completa():
    # faltan los minutos :05 a :09 de la hora 1: la vela parcial de :15, :30 y :45 sería incompleta
    h1, m1 = mundo(quitar=range(65, 70))
    puntos, saltados = puntos_intra(h1, m1, cada_min=15, calentamiento=0)
    assert saltados == 3 and len(puntos) == 3 * 4 - 3


@pytest.mark.parametrize("regla", ["1h", "4h"])
def test_x_debe_dividir_la_vela(regla):
    h, m1 = mundo_de(regla)
    with pytest.raises(ValueError, match="no divide la vela"):
        puntos_intra(h, m1, cada_min=7, calentamiento=0)


def mundo_de(regla, velas_n=4):
    minutos = velas_n * int(pd.Timedelta(regla) / pd.Timedelta("1min"))
    m1 = m1_de("2026-12-22 00:00", 1.1 + 0.00001 * np.arange(minutos))
    v = m1.resample(regla).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return arrays(v), arrays(m1)


def test_puntos_intra_en_h4_cada_5_min():
    h4, m1 = mundo_de("4h")
    puntos, saltados = puntos_intra(h4, m1, cada_min=5, calentamiento=0)
    assert saltados == 0 and len(puntos) == 3 * 48


H4 = pd.Timedelta("4h")
CERRADAS_H4 = velas([(1.0, 1.2, 0.9, 1.1), (1.1, 1.3, 1.0, 1.2)], "2026-12-22 04:00", "4h")  # 04:00 y 08:00


def test_vela_h4_en_formacion_empieza_en_el_bloque_de_cuatro_horas():
    m1 = m1_de("2026-12-22 12:00", [1.2 + 0.0001 * k for k in range(180)])
    r = con_vela_en_formacion(CERRADAS_H4, m1, pd.Timestamp("2026-12-22 14:30"), H4)
    tramo = m1.iloc[:150]  # 12:00 a 14:29
    assert r.index[-1] == pd.Timestamp("2026-12-22 12:00") and len(r) == 3
    assert r["high"].iloc[-1] == tramo["high"].max() and r["close"].iloc[-1] == tramo["close"].iloc[-1]


def test_vela_h4_en_formacion_en_un_par_jpy():
    m1 = m1_de("2026-12-22 12:00", [160.0 + 0.01 * k for k in range(180)], ancho=0.02)
    r = con_vela_en_formacion(CERRADAS_H4, m1, pd.Timestamp("2026-12-22 14:30"), H4)
    assert r["close"].iloc[-1] == pytest.approx(161.49) and r["low"].iloc[-1] == pytest.approx(159.98)
