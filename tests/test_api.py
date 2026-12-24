import pytest
from fastapi.testclient import TestClient

from falsos import sin_noticias, ONDAS, VELAS, AlertasFalsas, PuenteFalso, RepoFalso, ahora_tras, pares
from src.application.ordenes import ParametrosCierre, ParametrosOrden
from src.application.reloj import VigiaReloj
from src.infrastructure.api.app import crear_app

TOKEN = "token-de-prueba"
COMISION = 5.0
CIERRE = ParametrosCierre(COMISION, 0.2, {"EURUSD": 0.0001})
ORDEN = ParametrosOrden(10, 1, 48)
CABECERA = {"X-Internal-Token": TOKEN}


def cliente(cierres=ONDAS[:100], repo=None, alertas=None, utc=None, **puente):
    repo, alertas = repo or RepoFalso(), alertas or AlertasFalsas()
    vigia = VigiaReloj(repo, alertas, 5, lambda: utc if utc is not None else 0.0)
    app = crear_app(repo, PuenteFalso(cierres, **puente), alertas, vigia, sin_noticias, pares(), VELAS, CIERRE, ORDEN,
                    TOKEN,
                    lambda: "ciclo-fijo")
    return TestClient(app), repo


def predict(n, **cambios):
    precio = float(ONDAS[n - 1])
    return {"symbol": "EURUSD", "timeframe": "M5", "position": 0, "bid": precio, "ask": precio + 0.00005,
            "mt5_time": ahora_tras(n), "magic": 1, **cambios}


def primera_compra():
    for n in range(60, 160):
        c, _ = cliente(ONDAS[:n])
        r = c.post("/api/v1/ai/predict", json=predict(n), headers=CABECERA)
        if r.json()["decision"] == "BUY":
            return n, r.json()
    pytest.fail("ninguna vela de la serie produjo una compra")


RUTAS = [("/api/v1/ai/predict", predict(100)),
         ("/v1/orders/prepare", {"cycle_id": "c", "symbol": "EURUSD", "type": "BUY", "entry": 1.1, "sl": 1.09,
                                 "tp": 1.12, "volume": 0.1}),
         ("/api/v1/ai/trade/filled", {}), ("/api/v1/ai/ea/decision", {})]


@pytest.mark.parametrize("ruta,cuerpo", RUTAS)
@pytest.mark.parametrize("cabecera", [{}, {"X-Internal-Token": "otro"}])
def test_sin_el_token_correcto_no_se_entra(ruta, cuerpo, cabecera):
    c, repo = cliente()
    assert c.post(ruta, json=cuerpo, headers=cabecera).status_code == 401
    assert repo.auditoria == [] and repo.ordenes == []


def test_predict_responde_lo_que_lee_el_ea():
    n, r = primera_compra()
    assert r["decision"] == "BUY" and r["cycle_id"] == "ciclo-fijo"
    assert r["volume"] > 0 and r["sl_pips"] > 0 and r["tp_pips"] > 0 and r["sl_price"] > 0 and r["reasons"] == []


def test_predict_con_posicion_abierta_es_hold_nunca_close():
    c, _ = cliente()
    r = c.post("/api/v1/ai/predict", json=predict(100, position=1), headers=CABECERA).json()
    assert r["decision"] == "HOLD" and r["volume"] == 0 and r["reasons"] == ["posición abierta"]


def test_predict_ignora_los_campos_de_diagnostico_del_ea():
    c, _ = cliente()
    cuerpo = predict(100, entry_price=0.0, sl_price=0.0, tp_price=0.0, steps_in_trade=0, my_positions=0,
                     foreign_positions=0, quote_time=1.0)
    assert c.post("/api/v1/ai/predict", json=cuerpo, headers=CABECERA).status_code == 200


def test_predict_sin_hora_del_bróker_no_se_inventa_una():
    c, _ = cliente()
    cuerpo = predict(100)
    del cuerpo["mt5_time"]
    assert c.post("/api/v1/ai/predict", json=cuerpo, headers=CABECERA).status_code == 422


PREPARE = {"cycle_id": "c1", "symbol": "EURUSD", "type": "BUY", "entry": 1.1, "sl": 1.09, "tp": 1.12, "volume": 0.2}


def con_cotizacion(repo, ciclo="c1"):
    repo.auditoria.append((ciclo, "ai_predict_cycle", {"symbol": "EURUSD", "bid": 1.0999, "ask": 1.1, "mt5_time": 1.0}))


def test_prepare_aprueba_y_devuelve_el_id_de_la_orden():
    c, repo = cliente()
    con_cotizacion(repo)
    r = c.post("/v1/orders/prepare", json=PREPARE, headers=CABECERA).json()
    assert r == {"approved": True, "order_db_id": 1, "approved_volume": 0.2, "rejection_reason": ""}
    assert len(repo.ordenes) == 1


def test_prepare_rechaza_con_motivo_y_sin_id():
    c, _ = cliente()
    r = c.post("/v1/orders/prepare", json={**PREPARE, "sl": 1.11}, headers=CABECERA).json()
    assert r == {"approved": False, "order_db_id": 0, "approved_volume": 0.0, "rejection_reason": "geometria_invalida"}


FILLED = {"symbol": "EURUSD", "entry_time": "1000", "exit_time": "2000", "pnl": "10.5", "pnl_pct": 1.0,
          "direction": "BUY", "sl_hit": False, "tp_hit": True, "exit_reason": "tp", "deal_ticket": "55",
          "position_id": 66, "order_db_id": None, "entry_price": 1.1, "commission": None, "fee": None,
          "swap": -0.1, "magic_match": True}


def test_filled_guarda_el_cierre_una_sola_vez_aunque_el_ea_reintente():
    c, repo = cliente()
    assert c.post("/api/v1/ai/trade/filled", json=FILLED, headers=CABECERA).json() == {"status": "recorded"}
    assert c.post("/api/v1/ai/trade/filled", json=FILLED, headers=CABECERA).json() == {"status": "duplicate"}
    assert len(repo.cierres) == 1 and repo.cierres[0]["deal_ticket"] == 55 and repo.cierres[0]["direction"] == "LONG"


def test_filled_con_un_cierre_incoherente_es_422_y_no_se_guarda():
    alertas = AlertasFalsas()
    c, repo = cliente(alertas=alertas)
    r = c.post("/api/v1/ai/trade/filled", json={**FILLED, "exit_reason": "raro"}, headers=CABECERA)
    assert r.status_code == 422 and repo.cierres == [] and len(alertas.avisos) == 1


def test_el_reporte_de_apertura_se_ignora_con_200():
    c, repo = cliente()
    abierta = {**FILLED, "entry_time": 1000, "exit_time": 1000, "pnl": 0, "pnl_pct": 0}
    assert c.post("/api/v1/ai/trade/filled", json=abierta, headers=CABECERA).json() == {"status": "ignored_open_deal"}
    assert repo.cierres == []


def test_la_decision_del_ea_solo_se_audita():
    c, repo = cliente()
    cuerpo = {"cycle_id": "c1", "symbol": "EURUSD", "received_decision": "BUY", "action": "opened",
              "reason": None, "raw_response": "{}", "mt5_time": 1.0}
    assert c.post("/api/v1/ai/ea/decision", json=cuerpo, headers=CABECERA).json() == {"status": "ok"}
    ciclo, evento, datos = repo.auditoria[-1]
    assert (ciclo, evento, datos["action"], datos["received_decision"]) == ("c1", "ea_decision", "opened", "BUY")


def test_cada_predict_vigila_el_desfase_del_reloj_del_broker():
    repo = RepoFalso()
    cuerpo = predict(100)
    c, _ = cliente(repo=repo, utc=cuerpo["mt5_time"] - 2 * 3600)
    assert c.post("/api/v1/ai/predict", json=cuerpo, headers=CABECERA).status_code == 200
    assert repo.offsets == [(2, "v3:predict")]


def test_filled_enlaza_la_orden_con_el_ticket_de_apertura():
    c, repo = cliente()
    cuerpo = {**FILLED, "order_db_id": 3, "opening_order_ticket": 777}
    assert c.post("/api/v1/ai/trade/filled", json=cuerpo, headers=CABECERA).json() == {"status": "recorded"}
    assert repo.confirmadas == [(3, "777", 66)]


def test_filled_con_un_pnl_inverosimil_queda_en_cuarentena():
    c, repo = cliente()                                       # equity del puente falso: 1000
    r = c.post("/api/v1/ai/trade/filled", json={**FILLED, "pnl": "250"}, headers=CABECERA)
    assert r.json() == {"status": "quarantined"} and repo.cierres == []


def test_un_error_del_ea_al_colocar_rechaza_la_orden_del_ciclo():
    c, repo = cliente()
    repo.ordenes.append(("c9", "EURUSD", "SELL", 1.1, 1.11, 1.09, 0.1))
    cuerpo = {"cycle_id": "c9", "symbol": "EURUSD", "received_decision": "SELL", "action": "error_sell"}
    assert c.post("/api/v1/ai/ea/decision", json=cuerpo, headers=CABECERA).json() == {"status": "ok"}
    assert repo.rechazadas == [1]


def test_salud_no_pide_el_token_y_las_rutas_del_ea_si():
    from src.infrastructure.api.salud import anadir_salud
    c, _ = cliente()

    async def bien():
        return True
    anadir_salud(c.app, {"base": bien}, timeout_s=1.0)
    assert c.get("/salud").status_code == 200
    assert c.post("/api/v1/ai/predict", json=predict(100)).status_code == 401


class RepoSinBase(RepoFalso):
    async def registrar_cierre(self, **c):
        raise OSError("la base no responde")


def test_con_la_base_caida_el_cierre_no_responde_200_y_el_ea_lo_conserva():
    c, _ = cliente(repo=RepoSinBase())
    c = TestClient(c.app, raise_server_exceptions=False)
    cuerpo = {"symbol": "EURUSD", "entry_time": 1000, "exit_time": 2000, "pnl": 1.0, "pnl_pct": 0.1,
              "direction": "BUY", "sl_hit": False, "tp_hit": True, "exit_reason": "tp", "deal_ticket": 9}
    assert c.post("/api/v1/ai/trade/filled", json=cuerpo, headers=CABECERA).status_code == 500


def test_el_cierre_acepta_el_magic_y_marca_el_manual():
    c, repo = cliente()
    cuerpo = {**FILLED, "deal_ticket": 31, "magic_match": False, "opening_magic": 0}
    assert c.post("/api/v1/ai/trade/filled", json=cuerpo, headers=CABECERA).status_code == 200
    assert [d["deal_ticket"] for _, e, d in repo.auditoria if e == "cierre_manual"] == [31]
