import logging

import pytest

from src.infrastructure.registro import configurar_log


@pytest.fixture
def raiz():
    antes = list(logging.getLogger().handlers)
    yield logging.getLogger()
    for h in logging.getLogger().handlers:
        if h not in antes:
            logging.getLogger().removeHandler(h)
            h.close()


def test_el_log_rota_por_tamano_y_guarda_las_copias(tmp_path, raiz):
    ruta = tmp_path / "v3.log"
    configurar_log(ruta, max_bytes=1000, copias=2)
    for i in range(200):
        logging.getLogger("uvicorn.access").info("linea %d %s", i, "x" * 40)
    assert ruta.exists() and (tmp_path / "v3.log.1").exists() and (tmp_path / "v3.log.2").exists()
    assert not (tmp_path / "v3.log.3").exists()
    assert ruta.stat().st_size <= 1100


def test_las_lineas_llevan_la_hora_utc_y_configurar_dos_veces_no_duplica(tmp_path, raiz):
    ruta = tmp_path / "v3.log"
    configurar_log(ruta, max_bytes=100000, copias=1)
    configurar_log(ruta, max_bytes=100000, copias=1)
    logging.getLogger("alertas").error("ciclo: x")
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 1 and " UTC ERROR alertas ciclo: x" in lineas[0]
