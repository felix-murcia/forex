# Plan: entrada en contra de la ruptura en H4

Rama `plan-ruptura-h4`, un commit por fase. Fecha: 2026-12-24. Sigue a `docs/PLAN_SIN_GATILLO.md`.

**Estado:** fases 1 a 4 hechas; desplegado el 2026-12-24.

## Punto de partida

Análisis rápido con H4 de 7 pares (EURUSD, USDCHF, USDJPY, GBPCAD de 2015 y EURCAD, EURCHF, EURJPY de 2011 a 2026),
SL y TP a 2 ATR, costes incluidos: ir en contra de la ruptura de las 55 velas anteriores, solo cuando rompe la vela
H4 de las 20 h o de las 0 h (hora del bróker), acierta el 55,4 % antes de 2023 y el 55,5 % después, +0,07 R netos por
operación, positivo en 6 de los 7 pares. Unas 13 operaciones al año por par. Sin filtro de hora: 51,4 %, −0,01 R.

## Decisiones

- Es una segunda entrada junto a la actual, sin cambiar cómo decide la actual. Comparten el EA, la cuenta y sus
  límites (cupos, pérdida diaria, riesgo agregado): si una tiene la posición del par, la otra no abre.
- **Regla:** con las velas H4 cerradas, si la última (abierta a una de `RUPTURA_HORAS`) cierra por encima del máximo de
  las `RUPTURA_VELAS` anteriores, venta; por debajo del mínimo, compra. Solo la primera vela que rompe.
- **Cuándo:** solo en los `RUPTURA_ENTRADA_MIN` minutos tras el cierre de esa vela; fuera de esa ventana ni se piden
  velas H4. Dentro de la ventana manda la ruptura; si no abre (cuenta o riesgo), decide la entrada actual.
- **SL y TP:** fijos a `RUPTURA_SL_ATR` y `RUPTURA_TP_ATR` veces el ATR(14) de H4. Lote por riesgo y mismos
  invariantes que hoy (riesgo, bloqueo, TP que paga, spread como fracción del SL). Sin topes del SL por pips.
- **Filtros:** solo los de cuenta y el spread; ni lateral, ni agotamiento, ni separación de los DI (van al revés de
  esta entrada).
- **Registro:** la auditoría del ciclo lleva `estrategia` (`di` o `ruptura_h4`); por el `cycle_id` se llega a la orden
  y a su cierre en `trade_outcomes`. Sin cambios en el esquema.
- **Fuera de alcance:** el EA gestiona estas posiciones con el mismo bloqueo y trailing que las demás (en el análisis
  solo cerraban en SL o TP). El probador no simula esta entrada. Sin medir con el probador.

`.env`: `RUPTURA_VELAS=55`, `RUPTURA_HORAS=[20, 0]`, `RUPTURA_ENTRADA_MIN=60`, `RUPTURA_SL_ATR=2.0`,
`RUPTURA_TP_ATR=2.0`. Las velas H4 pedidas son `VELAS_H4`.

## Fase 1 — Regla de la ruptura

`src/domain/ruptura.py`: `ParametrosRuptura` y dos funciones puras:
- `en_ventana(ahora, p) -> bool`: si `ahora` cae en los `entrada_min` minutos tras el cierre de una vela H4 abierta a
  una de `horas`.
- `direccion_contra_ruptura(h4, ahora, p) -> int`: −1, 1 o 0 con las velas H4 cerradas en `ahora`.

Commit: `feat: regla de entrada en contra de la ruptura en H4`.

## Fase 2 — SL y TP fijos en ATR

`riesgo.preparar_atr(...)`: SL y TP a múltiplos del ATR; comparte con `preparar` el cálculo del lote y los
invariantes (se extraen a una función común, sin cambiar `preparar`).

Commit: `feat: operacion con SL y TP fijos en ATR`.

## Fase 3 — La ruptura en el ciclo

- `decision.decidir_ruptura(m, direccion, c)`: cuenta + `preparar_atr` con el ATR de H4.
- `Configuracion.ruptura` y los parámetros de `.env`.
- `ciclo`: tras «posición abierta», si `en_ventana`, pide las H4 y prueba la ruptura; si abre, responde con ella y
  audita `estrategia: ruptura_h4`; si no, sigue la decisión actual (`estrategia: di`).

Commit: `feat: entrada en contra de la ruptura H4 en el ciclo`.

## Fase 4 — Desplegar

1. Añadir los parámetros al `.env`.
2. Fusionar en `master`, reiniciar `forex-v3`, comprobar `/docs` y `audit_log`.
3. Anotar en `docs/MIGRACION.md`.

Commit: `docs: despliegue de la entrada en contra de la ruptura H4`.
