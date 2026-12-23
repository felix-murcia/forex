# Plan de mejora del sistema, v2

Rama `plan-mejora-sistema-v2`, un commit por fase. Fecha: 2026-12-23. Sigue a `docs/PLAN_MEJORA_SISTEMA.md`.

**Estado:** fases 1 a 5 hechas; desplegado el 2026-12-23.

## Punto de partida

Recuento con H1 cerradas de 2023 a 2026 (EURUSD, USDCHF, USDJPY, GBPCAD), con el gatillo de hoy (cruce de DI en
las últimas 3 velas y DI dominante > 0,20):

| | EURUSD | USDCHF | USDJPY | GBPCAD |
|---|---|---|---|---|
| Velas con gatillo | 17,3 % | 19,0 % | 18,4 % | 17,1 % |
| Bloquea ADX_MIN (ADX ≤ 0,20) | 60 % | 64 % | 61 % | 61 % |
| Bloquea RSI 60/40 | 23 % | 25 % | 25 % | 29 % |
| Bloquea agotamiento (> 1,5 ATR de la EMA20) | 16 % | 16 % | 16 % | 19 % |
| Pasan ADX, RSI, agotamiento y hora | 20 % | 17 % | 17 % | 18 % |
| ATR/precio máximo (umbral del lateral 0,015) | 0,0050 | 0,0058 | 0,0064 | 0,0032 |

## Fase 1 — Lateral: quitar la señal que siempre se cumple

1. La señal «ATR/precio ≤ `LATERAL_ATR_PCT_MAX` (0,015)» es siempre verdadera: el máximo histórico es 0,0064. El
   «4 de 6» es en la práctica «3 de 5».
2. Se quita la señal y `LATERAL_ATR_PCT_MAX`; `LATERAL_SENALES_MIN` pasa a 3 (de 5). Ninguna decisión cambia.
3. `LATERAL_ADX_H4_TENDENCIA_MIN` se llama «H4» pero usa el ADX de las velas de operar: pasa a `LATERAL_ADX_MAX`.

`.env`: borrar `LATERAL_ATR_PCT_MAX`; `LATERAL_SENALES_MIN=3`; renombrar `LATERAL_ADX_H4_TENDENCIA_MIN` a
`LATERAL_ADX_MAX` (mismo valor).

Commit: `refactor: lateral sin la senal de ATR/precio, que siempre se cumple`.

## Fase 2 — Quitar el filtro ADX_MIN

El ADX va retrasado: en un cruce reciente aún está bajo, el mismo motivo por el que el gatillo dejó de exigir «ADX
subiendo». Bloquea el 60–64 % de los gatillos. La fuerza ya la exige el gatillo (DI dominante > `GATILLO_DI_MIN`) y
el ADX sigue como señal del lateral.

`.env`: borrar `ADX_MIN`.

Commit: `feat: sin filtro ADX_MIN; la fuerza la exige el gatillo`.

## Fase 3 — Quitar el filtro RSI

El gatillo pide impulso y el RSI 60/40 rechaza precisamente los movimientos con impulso (23–29 % de los gatillos).
La sobreextensión ya la vigila el agotamiento. Se quita `rsi()` de los indicadores si se queda sin consumidor.

`.env`: borrar `RSI_MAX_COMPRA` y `RSI_MIN_VENTA`.

Commit: `feat: sin filtro RSI; la sobreextension la vigila el agotamiento`.

## Fase 4 — Gatillo con velas cerradas

Hoy el cruce de DI y el DI > 0,20 se miran con la vela en formación, cada minuto: un cruce que aparece a mitad de
vela y desaparece al cierre ya ha abierto. El gatillo pasa a mirar solo las velas cerradas (ventana de
`GATILLO_VENTANA_VELAS` velas cerradas); los filtros, el precio y el SL/TP siguen con la vela actual.

- `Mercado` lleva cuántas de sus velas están cerradas; una sola función da el gatillo a decisión, ciclo y probador.
- Ciclo: velas cerradas = las que terminan antes de la hora de la consulta. Probador: todas menos la de formación.

Commit: `feat: gatillo con velas cerradas`.

## Fase 5 — Desplegar

1. Félix actualiza el `.env` (fases 1 a 3).
2. Fusionar en `master`, reiniciar `forex-v3`, comprobar `/docs` y los motivos en `audit_log`.
3. Anotar en `docs/MIGRACION.md`.

Commit: `docs: despliegue del plan de mejora v2`.
