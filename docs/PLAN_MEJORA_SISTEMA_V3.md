# Plan de mejora del sistema, v3

Rama `plan-mejora-sistema-v3`, un commit por fase. Fecha: 2026-12-23. Sigue a `docs/PLAN_MEJORA_SISTEMA_V2.md`.

**Estado:** fases 1 a 4 hechas; desplegado el 2026-12-23.

## Punto de partida

Decisión completa al cierre de cada H1, 2023 a 2026, con las reglas del v2:

| | EURUSD | USDJPY |
|---|---|---|
| Velas con gatillo | 17,5 % | 18,7 % |
| Bloquea el lateral | 67 % (38 % como único motivo) | 65 % (33 %) |
| Fuera de horario (9–21 h del bróker) | 33 % | 43 % |
| Agotamiento | 17 % | 17 % |
| Riesgo (stop fuera de topes, TP que no paga, bloqueo) | ~13 % | ~10 % |
| Abren | 85 (2 %) | 121 (3 %) |

- Con datos reales, +DI y −DI se cruzan cada 5 velas de mediana y el 40 % de los cruces se deshace en 3 velas
  o menos. En el cruce los dos DI valen ~0,22: «DI dominante > 0,20» lo cumple el 84–90 % de los cruces.
- En el lateral, «ADX < 0,25» se cumple en el 80 % de los gatillos: el ADX va retrasado en un cruce reciente.

## Fase 1 — Gatillo: separación entre los DI

El gatillo exige que la separación entre el DI dominante y el contrario (+DI − −DI en compra, −DI − +DI en venta)
en la última vela cerrada supere `GATILLO_DI_SEPARACION_MIN=0.10`, en lugar del nivel absoluto `GATILLO_DI_MIN`.
En el cruce la separación es 0; solo crece si el movimiento sigue.

`.env`: añadir `GATILLO_DI_SEPARACION_MIN=0.10`; borrar `GATILLO_DI_MIN`.

Commit: `feat: gatillo con separacion minima entre los DI`.

## Fase 2 — Lateral sin la señal de ADX

Se quita «ADX < `LATERAL_ADX_MAX`» del lateral: quedan desplazamiento, Bollinger, MACD y SMA plana, «3 de 4»
(`LATERAL_SENALES_MIN=3`). `adx()` se quita de los indicadores si se queda sin consumidor.

`.env`: borrar `LATERAL_ADX_MAX`.

Commit: `feat: lateral sin la senal de ADX`.

## Fase 3 — Horario por par

El horario de apertura pasa de `HORA_APERTURA_DESDE`/`HORA_APERTURA_HASTA` a cada par de `PAIRS`
(`hora_desde`, `hora_hasta`, hora del bróker, la final excluida). USDJPY y AUDNZD de 2 a 21 (incluye Tokio);
EURUSD, USDCHF y GBPCAD de 9 a 21.

`.env`: borrar `HORA_APERTURA_DESDE` y `HORA_APERTURA_HASTA`; añadir `hora_desde` y `hora_hasta` a cada par de
`PAIRS`.

Commit: `feat: horario de apertura por par`.

## Fase 4 — Desplegar

1. Félix actualiza el `.env` (fases 1 a 3).
2. Fusionar en `master`, reiniciar `forex-v3`, comprobar `/docs` y los motivos en `audit_log`.
3. Anotar en `docs/MIGRACION.md`.

Commit: `docs: despliegue del plan de mejora v3`.
