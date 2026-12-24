"""Sentido de la operación: el DI dominante de la lectura (con la vela en formación). No hay gatillo."""
from src.domain.lectura import Lectura


def sentido(l: Lectura) -> int:
    """1 compra si +DI > −DI, -1 venta si −DI > +DI, 0 si empatan o falta alguno."""
    if l.mas_di is None or l.menos_di is None:
        return 0
    return (l.mas_di > l.menos_di) - (l.mas_di < l.menos_di)
