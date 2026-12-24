"""Calidad de la ejecución en MT5 frente a la decisión."""


def deslizamiento_pips(precio_entrada: float, referencia_precio: float, pip_precio: float) -> float:
    """Distancia sin signo entre el precio de entrada y el de la decisión (ask en compra, bid en venta), como legacy."""
    return abs(precio_entrada - referencia_precio) / pip_precio
