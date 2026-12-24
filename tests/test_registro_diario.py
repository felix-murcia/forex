import asyncio
import json
from datetime import date

import pandas as pd
import pytest

from falsos import AlertasFalsas, PuenteFalso, RepoFalso, ONDAS
from src.application.alertas import Nivel
from src.application.registro_diario import RegistroDiario, foto_equity
from src.domain.registro_diario import CierreDia, ResumenEquity, resumen_dia
from src.infrastructure.registro_jsonl import RegistroJsonl

SABADO_0, LUNES_0 = (5, 0), (0, 0)


def utc(texto):
    return pd.Timestamp(texto, tz="UTC").timestamp()


CIERRES = [CierreDia("EURUSD", 10.0, "di"), CierreDia("EURUSD", -5.0, "di"), CierreDia("USDJPY", 3.0, "ruptura_h4"),
           CierreDia("GBPCAD", 1.0, None)]


def test_el_resumen_del_dia_por_par_y_estrategia_con_la_caida_a_precio_de_mercado():
    r = resumen_dia(date(2026, 12, 24), CIERRES, ResumenEquity(final=1050.0, minima=1045.0, maxima_hasta=1100.0))
    assert r["dia"] == "2026-12-24" and r["equity_eur"] == 1050.0
    assert (r["operaciones"], r["pnl_eur"], r["ganadoras"], r["perdedoras"]) == (4, 9.0, 3, 1)
    assert r["por_par"] == {"EURUSD": {"operaciones": 2, "pnl_eur": 5.0}, "USDJPY": {"operaciones": 1, "pnl_eur": 3.0},
                            "GBPCAD": {"operaciones": 1, "pnl_eur": 1.0}}
    assert r["por_estrategia"] == {"di": {"operaciones": 2, "pnl_eur": 5.0},
                                   "ruptura_h4": {"operaciones": 1, "pnl_eur": 3.0},
                                   "sin dato": {"operaciones": 1, "pnl_eur": 1.0}}
    assert r["caida_desde_maximo_pct"] == pytest.approx(5.0)


def test_un_dia_sin_operaciones_ni_fotos_no_inventa_nada():
    r = resumen_dia(date(2026, 12, 24), [], None)
    assert (r["operaciones"], r["pnl_eur"], r["ganadoras"], r["perdedoras"]) == (0, 0.0, 0, 0)
    assert r["equity_eur"] is None and r["caida_desde_maximo_pct"] is None and r["por_par"] == {}


class DestinoFalso:
    def __init__(self, ultimo=None):
        self.lineas, self.ultimo = [], ultimo

    def ultimo_dia(self):
        return self.ultimo

    def anadir(self, linea):
        self.lineas.append(linea)
        self.ultimo = date.fromisoformat(linea["dia"])


def registrar(ahora, destino=None, desfase=2):
    repo, alertas, destino = RepoFalso(offset=desfase), AlertasFalsas(), destino or DestinoFalso()
    repo.cierres_del_dia = {date(2026, 12, 24): CIERRES}
    repo.equity_del_dia = ResumenEquity(1050.0, 1045.0, 1100.0)
    asyncio.run(RegistroDiario(repo, destino, alertas, (SABADO_0, LUNES_0), lambda: ahora)())
    return repo, destino, alertas


def test_al_cambiar_el_dia_del_broker_se_escribe_el_de_ayer_una_sola_vez():
    repo, destino, _ = registrar(utc("2026-12-24 22:30"))                  # 25-12 00:30 del bróker
    (linea,) = destino.lineas
    assert linea["dia"] == "2026-12-24" and linea["operaciones"] == 4
    assert repo.consultas_equity == [(utc("2026-12-23 22:00"), utc("2026-12-24 22:00"))]   # el día del bróker, en UTC
    registrar(utc("2026-12-24 23:30"), destino)
    assert len(destino.lineas) == 1


def test_antes_de_cambiar_el_dia_no_se_escribe_nada():
    assert registrar(utc("2026-12-24 21:30"), DestinoFalso(ultimo=date(2026, 12, 23)))[1].lineas == []


def test_los_dias_de_mercado_cerrado_no_tienen_linea():
    assert registrar(utc("2026-12-20 10:00"), DestinoFalso(ultimo=date(2026, 12, 18)))[1].lineas == []   # ayer, sábado


def test_sin_desfase_del_reloj_no_se_sabe_que_dia_es_y_se_alerta():
    _, destino, alertas = registrar(utc("2026-12-24 22:30"), desfase=None)
    assert destino.lineas == [] and [(n, c) for n, c, _ in alertas.avisos] == [(Nivel.ERROR, "registro")]


def test_el_jsonl_solo_anade_y_lee_el_ultimo_dia(tmp_path):
    ruta = tmp_path / "registro_diario.jsonl"
    r = RegistroJsonl(ruta)
    assert r.ultimo_dia() is None
    r.anadir({"dia": "2026-12-23", "pnl_eur": 1.5})
    r.anadir({"dia": "2026-12-24", "pnl_eur": -2.0, "nota": "ñ"})
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["dia"] for x in lineas] == ["2026-12-23", "2026-12-24"] and "ñ" in lineas[1]
    assert RegistroJsonl(ruta).ultimo_dia() == date(2026, 12, 24)


def test_la_foto_de_equity_guarda_el_flotante():
    repo = RepoFalso()
    asyncio.run(foto_equity(PuenteFalso(ONDAS[:60], equity=1000.0, balance=990.0), repo))
    assert repo.fotos == [(1000.0, 990.0, 10.0)]


def test_los_importes_van_en_centimos_y_la_caida_en_centesimas():
    cierres = [CierreDia("EURUSD", 0.1, "di"), CierreDia("EURUSD", 0.2, "di")]
    r = resumen_dia(date(2026, 12, 24), cierres, ResumenEquity(1000.0, 999.0, 1003.0))
    assert r["pnl_eur"] == 0.3 and r["por_par"]["EURUSD"]["pnl_eur"] == 0.3 and r["por_estrategia"]["di"]["pnl_eur"] == 0.3
    assert r["caida_desde_maximo_pct"] == 0.4
