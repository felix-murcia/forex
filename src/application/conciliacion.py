"""Conciliación de órdenes frente a MT5: una orden `pending` sin posición abierta es un cierre que no ha llegado.
No se marca cerrada: se audita como `cierre_ausente` y se alerta una sola vez, para que lo resuelva una persona."""
from itertools import groupby
from typing import Callable

import pandas as pd

from src.application.alertas import Nivel
from src.application.puertos import Alertas, OrdenViva, PuenteMercado, Repositorio
from src.domain.cuenta import Posicion


def _clave(o) -> tuple:
    return o.simbolo, o.direccion


def ordenes_sin_posicion(vivas: list[OrdenViva], posiciones: list[Posicion], limite_s: float) -> list[OrdenViva]:
    """Por par y sentido: si hay más órdenes pendientes que posiciones abiertas, sobran las más antiguas. Solo cuentan
    las creadas antes de `limite_s` (UTC): una orden recién aprobada aún puede no verse en MT5."""
    abiertas = [_clave(p) for p in posiciones]
    ausentes = []
    for clave, grupo in groupby(sorted(vivas, key=_clave), key=_clave):
        grupo = sorted(grupo, key=lambda o: o.creada_s)
        ausentes += [o for o in grupo[:max(len(grupo) - abiertas.count(clave), 0)] if o.creada_s < limite_s]
    return ausentes


class Conciliador:
    def __init__(self, repo: Repositorio, puente: PuenteMercado, alertas: Alertas, gracia_min: float,
                 reloj_utc: Callable[[], float]):
        self._repo, self._puente, self._alertas, self._reloj_utc = repo, puente, alertas, reloj_utc
        self._gracia_s = pd.Timedelta(minutes=gracia_min).total_seconds()

    async def __call__(self) -> list[int]:
        """Los ids de los cierres ausentes nuevos. Cada uno se audita y se alerta una sola vez: la auditoría recuerda
        los ya avisados, también tras reiniciar."""
        vivas, posiciones = await self._repo.ordenes_abiertas(), await self._puente.posiciones()
        avisadas = await self._repo.cierres_ausentes_auditados()
        limite = self._reloj_utc() - self._gracia_s
        nuevas = [o for o in ordenes_sin_posicion(vivas, posiciones, limite) if o.id not in avisadas]
        for o in nuevas:
            await self._avisar(o)
        return [o.id for o in nuevas]

    async def _avisar(self, o: OrdenViva) -> None:
        creada = pd.Timestamp(o.creada_s, unit="s", tz="UTC").isoformat()
        await self._repo.auditar(o.ciclo, "cierre_ausente", {"order_db_id": o.id, "symbol": o.simbolo,
                                                             "direction": o.direccion, "created_at": creada})
        self._alertas.avisar(Nivel.CRITICO, "conciliacion", f"orden {o.id} {o.simbolo} ({o.direccion:+d}) pendiente "
                                                            f"desde {creada} sin posición en MT5: cierre ausente")
