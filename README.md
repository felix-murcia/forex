# V3

Sistema de trading simple: EA de MT5 → gatillo → filtros → riesgo → orden → base de datos.
Sin PPO, LLM, estrategias ni plugins de indicadores. Sustituye al proyecto `forex-ppo-llm` (legacy).

- Plan: `docs/PLAN_MIGRACION_V3.md`
- Registro de piezas migradas: `docs/MIGRACION.md`
- Tests: `PYTHONPATH=. pytest -q`

## Estado (2026-12-21)

| Fase | Contenido | Evidencia |
|---|---|---|
| 0-1 | Proyecto, configuración sin defaults, lector de velas | velas desde M1 = exportadas de MT5 |
| 2 | Indicadores, filtros, lateral | 0 diferencias de tendencia frente a legacy en 6000 H1 (USDCHF, GBPCAD) |
| 3 | Riesgo: niveles, stop, objetivo, lote y contrato; límites de cuenta | 1184 casos con el mismo ATR: mismo abrir/rechazar en todos; SL, TP y lote iguales salvo 1 (`docs/MIGRACION.md`) |
| 4 | Probador: simulador con SL/TP, bloqueo y trailing del EA; M1 o peor caso en H1 | Órdenes de legacy repetidas en V3: EURUSD 349/349 y USDJPY 373/373 idénticas (`docs/MIGRACION.md`) |
| 5 | Gatillo DI+/DI− y decisión común (gatillo → filtros → cuenta → riesgo) | Tests con series sintéticas; medición de extremo a extremo pendiente de la tabla de pares (fase 7) |
| 6 | Persistencia: puerto `Repositorio` y adaptador Postgres sobre las tablas de legacy | 5 pruebas contra Postgres 16 desechable, con el esquema de V3 y con el de legacy (`docs/MIGRACION.md`) |
| 7 | API: las cuatro rutas del EA, puente HTTP a MT5, ciclo de decisión y aprobación de órdenes | 170 pruebas pasadas con Postgres desechable, incluido el flujo `predict → prepare → filled` (`docs/MIGRACION.md`) |
| 8 | Ensayo del relevo: arranque de la API, proceso real contra MT5 falso y Postgres desechable, cierre de una orden de legacy | Ciclo completo por HTTP y 173 pruebas (`docs/MIGRACION.md`) |

Tests: 101 pasados y 3 saltados con `TEST_DATABASE_URL` (los de datos reales, sin `HISTORICOS_DIR`).
