"""Distancias de precio en pips: el deslizamiento de un cierre y el desvío o el duplicado de una orden."""


def distancia_pips(precio_a: float, precio_b: float, pip_precio: float) -> float:
    """Distancia sin signo entre dos precios, en pips del par."""
    return abs(precio_a - precio_b) / pip_precio
