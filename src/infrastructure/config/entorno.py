"""Lectura del `.env` y de sus campos. Sin valores por defecto: si falta o no es válido uno, no se arranca."""
from pathlib import Path
from typing import Callable, Mapping


class ConfigError(Exception):
    pass


def leer_env(ruta: Path) -> dict[str, str]:
    valores = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        nombre, valor = linea.split("=", 1)
        valores[nombre.strip()] = valor.strip().strip("\"'")
    return valores


def leer_campos(campos: Mapping[str, Callable[[str], object]], entorno: Mapping[str, str]) -> dict:
    valores, errores = {}, []
    for nombre, convertir in campos.items():
        texto = entorno.get(nombre, "").strip()
        if not texto:
            errores.append(f"{nombre}: falta")
            continue
        try:
            valores[nombre] = convertir(texto)
        except ValueError as error:
            errores.append(f"{nombre}: {error}")
    if errores:
        raise ConfigError("; ".join(errores))
    return valores
