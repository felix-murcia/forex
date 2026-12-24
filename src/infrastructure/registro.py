"""Log de V3: un único fichero, rotado por tamaño, con todo lo que se registra (uvicorn, alertas), en UTC."""
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_log(ruta: Path, max_bytes: int, copias: int) -> None:
    raiz = logging.getLogger()
    destino = str(Path(ruta).resolve())
    if any(isinstance(h, RotatingFileHandler) and h.baseFilename == destino for h in raiz.handlers):
        return
    fichero = RotatingFileHandler(destino, maxBytes=max_bytes, backupCount=copias, encoding="utf-8")
    formato = logging.Formatter("%(asctime)s UTC %(levelname)s %(name)s %(message)s")
    formato.converter = time.gmtime
    fichero.setFormatter(formato)
    raiz.addHandler(fichero)
    raiz.setLevel(logging.INFO)
