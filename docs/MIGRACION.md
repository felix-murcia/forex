# Registro de migración

Una línea por pieza de legacy, con la respuesta a «¿se puede simplificar sin perder la funcionalidad?».

| Pieza de legacy | Se trae | Se quita | Por qué |
|---|---|---|---|
| `config.Settings` de legacy (pydantic, decenas de campos con defaults) | `infrastructure/config.py`: una función, sin defaults, error que nombra lo que falta | pydantic-settings, defaults, parámetros sin consumidor | Se añade cada parámetro con su fase; `.env.example` y un test lo vigilan |
| `_leer` de `ops/probar_estrategia.py` y lectores sueltos | `infrastructure/velas_csv.py`: `leer_velas` y `a_marco` | Un archivo por temporalidad como fuente; elegir «el primero que case» | H1 y H4 desde M1 coinciden con las exportadas (0 diferencias en GBPCAD H1, USDCHF H1 y H4); con varios archivos por par falla en vez de elegir |
| `wilder.py` (330 líneas), `_atr_di`, `trend_series`, `rsi_series`, `extension_series` | `domain/indicadores.py`: `wilder`, `atr`, `direccion_di`, `adx`, `rsi`, `ema` (una función por dato, un solo ATR) | Normalizaciones y clips para la red neuronal, `fillna(0.5)`, el segundo ATR (media simple de TR/cierre), `+1e-10` | Frente a legacy sobre 6000 H1 de USDCHF y GBPCAD: 0 velas con tendencia distinta, RSI ≤ 4e-7 de diferencia (el épsilon de legacy), extensión ≤ 1e-12: ningún bloqueo por agotamiento cambia |
| `entry_filters.entry_block_reasons`, `entry_gate.py`, `within_open_hours` | `domain/filtros.py`: `motivos_bloqueo` (lista única, de más a menos restrictivo) y `extension_en_precio` | `STRETCHED_ATR`, `LOOKBACK`, `exhaustion_line`, `exhaustion_signal_line`, `exhausted_toward` (solo LLM); la hora UTC→bróker pasa a quien llama | Un dato que falta bloquea y se nombra (`sin dato: …`); antes se dejaba pasar o se rellenaba |
| `detect_lateral`, `market_is_lateral`, `_displacement_24h_atr`, `_lateral_now` | `domain/lateral.py`: `es_lateral` (devuelve `None` si falta dato) | El ADX H1 (nunca se usaba), `slope_h1_ratio`/pendiente SMA200 como señal alternativa, el ATR relativo de la media simple; los umbrales a `.env` | **Diferencia declarada:** legacy daba lateral si el desplazamiento ≤ 1,5 ATR **o** la SMA200 era plana; V3 exige el desplazamiento (una sola señal). Y `atr_pct` usa el ATR de Wilder. Se medirá con el probador en la fase 4 |
| `target_level_candidates`, `nearest_significant_levels`, columnas `swing_high/swing_low` | `domain/niveles.py`: `swings` y `swings_cercanos` (un solo fractal confirmado, sin DataFrame) | Las columnas precalculadas del `df`, el suelo/techo como pareja, `fillna`/`bfill`, el segundo cálculo de swings de `market_features.py` | Los niveles del stop y los del objetivo salen de la misma función; la ventana cuenta posiciones que ya pueden ser swing (igual que legacy) |
| `prepare_trade`, `production_sl`, `effective_sl_pips`, `sl_cap_geom_pips`, `evaluate_trade`, `_select_position_contract`, `size_ppo_position`, `pip_value_eur_per_lot`, `expected_close_eur` | `domain/riesgo.py`: `preparar` (stop, objetivo, lote por riesgo y contrato I1/I2/I3 en una función) y `valor_pip_eur` | El camino duplicado `ComputePositionSize` y su interruptor, `volume_norm` del PPO, `production_tp`/`production_stops*`, la tabla de conversión por símbolo (`_USD_BASE`, `_PIP_10_QUOTE`…), el `lot_lo/lot_hi` con épsilon, los 10/50/200/1,5/2,0 a fuego | El lote es el máximo por riesgo (con `volume_norm`=1 era lo que hacía legacy): I2 e I3 crecen con el lote, así que si no pasan con el máximo no pasan con ninguno. La conversión a EUR es una división: el llamador da las unidades de la divisa de cotización por euro (EURUSD: su precio; USDJPY y USDCHF: precio × EURUSD; GBPCAD: EURCAD). Todos los números, a `.env` |
| `risk_guardian.py` y `AccountRiskState`/`RiskState` | `domain/cuenta.py`: `motivos_cuenta` (función pura sobre un estado) | El estado en memoria y su persistencia, el rollover, las alertas con cooldown, las rachas, `None`/`0` = apagado | Sin interruptores: un límite que no se quiere se deja en un valor que no muerde (`.env.example`). El estado vendrá de la BBDD en la fase 6 |

## Fase 3: verificación contra legacy

Mismo ATR de entrada (el de legacy, media simple de TR/cierre, pasado como dato a las dos), 4 pares (EURUSD, USDJPY, USDCHF, GBPCAD), 4000 H1 cada uno, una vela de cada 25 y las dos direcciones: **1184 casos**, equity 1000 €, riesgo 1 %, bloqueo 4 €, comisión 5 €/lote.

| Medida | Resultado |
|---|---|
| Abre o rechaza igual | 1184 de 1184 |
| SL, TP y lote iguales (donde abren los dos) | todos salvo 1 caso |

El caso distinto (EURUSD, SL 15,9 en legacy y 16,7 en V3): legacy usa un extremo de ventana distinto para el suelo del stop (`nearest_significant_levels`) que para los objetivos (`target_level_candidates`); V3 aplica el de los objetivos a ambos.

Diferencias declaradas:

- **Stop con un solo nivel:** legacy exigía suelo y techo a la vez para poner el stop en un nivel; V3 solo necesita el nivel de su lado.
- **Banda del nivel del stop:** legacy usaba 0,75 ATR; V3 usa `max(0,75 ATR, NIVEL_MIN_PIPS)`, la misma que los objetivos.
- **Con un solo ATR** (el de Wilder) cambiarán los stops, lotes y bloqueos respecto a legacy; se medirá con el probador en la fase 4.
- **Valores por par** (`pip_size`, tamaño de contrato, `riesgo_pct` y bloqueo propios): hoy son globales en `.env`; los de cada símbolo llegan en la fase 7 con `PAIRS`.

## Fase 4: probador

| Pieza de legacy | Se trae | Se quita | Por qué |
|---|---|---|---|
| `ops/simulador_operaciones.py` (`simular`, `Orden`, `resumen`) | `domain/simulador.py`: igual, puro (numpy); `application/probador.py`: `probar` (arrays desde `leer_velas`, M1 opcional, reparto por tramos) | El `EPS` a fuego (ahora `TOLERANCIA_PIPS` en `.env`), el cálculo del paso con 3600 s por defecto, el `resumen` duplicado por lado | Una sola función de bloque; con una tolerancia exacta los empates de nivel en JPY (3 decimales) se perdían: 373 operaciones de USDJPY pasaron de 8 idénticas a 373 al añadirla |
| Dos aseguramientos sueltos en `probar()` (`lock_trigger_eur`, `early_trigger_ratio`) | `domain/salidas.py`: `bloqueos_ea` = bloqueo (`LockReached` del EA) + **trailing al 1R** (`ManageTrailingStop`), con 6 parámetros en `.env` | `ops/probar_estrategia.py` (CLI y `_entorno`), el spread por par en una tabla del script | El simulador de legacy no modelaba el trailing del EA; V3 sí |

**Verificación contra legacy** (órdenes grabadas de legacy y repetidas en V3, con el simulador de V3): EURUSD con M1, **349 de 349 operaciones idénticas** (razón, euros e índice; total −47,42 €); USDJPY solo H1, **373 de 373** (total −159,60 €). Los 339 y +24,3 € de EURUSD y los 326 y −100,8 € de USDCHF del plan no se pudieron reproducir porque no estaba grabada la estrategia que los produjo; se sustituyó por la regla de tendencia DI de legacy con su geometría real.

Diferencias declaradas:

- **Trailing sin el ATR de M5**: el EA toma el mayor de `TRAIL_MIN_PIPS` y 2 ATR de M5; el probador solo tiene `TRAIL_MIN_PIPS`. Tampoco modela el swap en contra ni el nivel mínimo de stops del bróker.
- La **decisión de apertura** (gatillo + filtros + riesgo → `Orden`) no está en esta fase: `probar` la recibe inyectada. Se construye en la fase 5 y es la misma función que usará la operativa.
- El **spread** del probador es un argumento; el de cada par llega con `PAIRS` en la fase 7.

## Fase 5: gatillo y decisión común

**Gatillo elegido por el propietario (2026-12-21): DI+/DI−.** Compra si +DI > −DI, vende si −DI > +DI, sin señal si empatan o no hay historia (`domain/gatillo.py`, 1 función). Es la dirección que ya usaba el filtro de tendencia de legacy, así que no añade parámetros ni indicadores.

| Pieza | Dónde | Nota |
|---|---|---|
| Gatillo | `domain/gatillo.py` | Reutiliza `direccion_di` de la fase 2 |
| Decisión común | `application/decision.py` (`decidir(Mercado, Configuracion) → Decision`) | Gatillo → filtros (con extensión llevada al precio de entrada) → límites de cuenta → `preparar`. Devuelve todos los motivos, no solo el primero |
| Puente al probador | `application/probador.py` (`a_orden`, `adx_h4_por_barra`) | `Operacion` + aseguramientos del EA = `Orden` del simulador; el ADX H4 usa solo la H4 ya cerrada |

Diferencias declaradas:

- Con este gatillo el filtro «contra tendencia (DI+/DI−)» nunca se activa (la dirección sale de la misma señal). Se quitó de `motivos_bloqueo` (parámetro `tendencia` y su rama): era código muerto.
- `adx_h4_por_barra` usa la última H4 **cerrada** (legacy usaba la H4 en curso en vivo). Es más conservador en el probador y evita mirar el futuro.
- Verificación: cada pieza ya está comprobada contra legacy (filtros y lateral en la fase 2, riesgo en la fase 3, simulador en la fase 4). La **medición de extremo a extremo** (resultado en euros de gatillo + filtros + riesgo sobre los CSV) necesita la tabla de pares (pip, contrato, spread), que llega con `PAIRS` en la fase 7; hasta entonces `decidir` se prueba con series sintéticas.

## Fase 6: base de datos

V3 comparte la BBDD de legacy: mismas tablas y columnas, sin cambios de esquema.

| Tabla de legacy | V3 | Por qué |
|---|---|---|
| `orders`, `trade_outcomes`, `audit_log` | Se usan | Cada operación y cada cierre se persisten (regla crítica) |
| `risk_account_state`, `equity_snapshots`, `broker_clock_state` | Se usan | Día de la cuenta y caída desde el máximo; foto de equity; offset del reloj del bróker |
| `risk_pair_state` | No | La racha de pérdidas no es un límite de V3 |
| `model_registry`, `training_experiments`, `retrain_state` | No | Son del PPO |
| `trade_insights` | No | Es del LLM |

- `db/schema.sql`: subconjunto copiado de legacy (con las columnas de costes ya dentro de `CREATE TABLE`). Sirve para una BBDD nueva; en producción no se aplica porque las tablas ya existen.
- `application/puertos.py`: puerto `Repositorio` (11 operaciones). `infrastructure/repositorio_postgres.py`: adaptador con `asyncpg`. Un cierre repetido (mismo `deal_ticket`) devuelve `False` y no duplica; un campo de cierre desconocido lanza `ValueError`.
- `orders.status` mantiene la convención de legacy: `pending` = abierta, `filled` = cerrada.
- **Verificación:** 5 pruebas contra un Postgres 16 desechable (contenedor sin volumen, ya parado), pasadas con el esquema de V3 **y** con el `schema.sql` completo de legacy. Se activan con `TEST_DATABASE_URL`; sin ella se saltan. No se ha tocado la BBDD real ni su volumen.
- Pendiente de la fase 7: calcular `EstadoCuenta` (abiertas por par, total y dirección, riesgo abierto) desde `ordenes_abiertas()`.

## Fase 7: API

V3 habla con el EA por las mismas cuatro rutas y cabecera `X-Internal-Token` que legacy; MT5 no nota el cambio. El adaptador (`infrastructure/api/app.py`) solo traduce JSON a casos de uso.

| Ruta | Caso de uso | Respuesta que lee el EA |
|---|---|---|
| `POST /api/v1/ai/predict` | `application/ciclo.py` (`ciclo`) | `decision`, `cycle_id`, `volume`, `sl_pips`, `tp_pips`, `sl_price` (+ `reasons`) |
| `POST /v1/orders/prepare` | `application/ordenes.py` (`aprobar_orden`) | `approved`, `order_db_id`, `approved_volume`, `rejection_reason` |
| `POST /api/v1/ai/trade/filled` | `application/ordenes.py` (`registrar_cierre`) | `{"status": recorded \| duplicate \| ignored_open_deal}`; incoherente → 422 |
| `POST /api/v1/ai/ea/decision` | auditoría | `{"status": "ok"}` |

- `infrastructure/mt5_http.py`: `PuenteMt5Http`, el mismo puente HTTP de legacy (velas, cuenta, posiciones). Las horas de vela son las del bróker, en bruto.
- Posiciones y estado de cuenta salen de MT5 en cada llamada (todas, también las de otro magic), no de `orders`.
- `VELAS_H1` (500) y `VELAS_H4` (200) están en `.env.example`; son valores de partida **sin medir**.

Diferencias declaradas con legacy:

- Decide con velas **cerradas**, coherente con el probador (entra en la apertura siguiente). Legacy usaba la vela en curso.
- Sin firma HMAC ni `order_payload`: el EA no los necesita en V3.
- Nunca envía CLOSE: solo SL/TP cierran.
- Se omiten el rechazo por reloj del bróker y los audits auxiliares de legacy.
- `spread_pips` se audita en cada ciclo (sirve para el p75 del spread de cada par).
- Un cierre repetido (reintento del EA) devuelve `duplicate`, no duplica fila.

Hallazgo de la verificación: Postgres devuelve `Decimal` en `orders.volume`; `volumen_orden` ahora entrega `float` (lo destapó el flujo completo, no las pruebas unitarias).

- **Verificación:** 170 pruebas pasadas con Postgres desechable (162 con 11 saltadas sin él), incluido el flujo `predict → prepare → filled` y el reintento del cierre contra la BBDD. No se ha arrancado V3 ni tocado MT5 ni la BBDD real.
- **Pendiente (fase 8):** el arranque (`uvicorn`, host y puerto en `.env`) y el ensayo del relevo, porque aún no tienen consumidor.
- **Riesgos abiertos:** confirmar que el formato real de `/api/v1/positions` coincide con los alias aceptados; confirmar que `preparar` (fase 3) calcula `sl_price` igual que legacy; `HISTORICOS_DIR` sigue siendo obligatorio en `Config` aunque la API no lo use.

## Fase 8: ensayo del relevo

- `infrastructure/api/arranque.py`: raíz de composición (`python -m src.infrastructure.api.arranque [ruta .env]`). Escucha en `API_HOST`/`API_PORT` (8090 en el ejemplo: el mismo puerto que legacy). `uvicorn` entra en `requirements.txt`.
- **Ensayo con proceso real:** V3 arrancada con un `.env` de prueba, un MT5 falso por HTTP (puerto 18091, velas H1/H4 sintéticas) y un Postgres desechable. Un cliente HTTP hizo lo que el EA: `predict` (sin 401 con token; 401 sin él) → señal BUY → `prepare` aprobada → `trade/filled` → fila en `trade_outcomes` con comisión simulada, orden `filled` y 147 ciclos auditados. El MT5 falso y el cliente viven fuera del repositorio (carpeta temporal): no son código de V3.
- **Cierre de una operación abierta por legacy:** `tests/test_api_postgres.py` inserta una orden como la deja legacy (`placed`, con `mt5_order_id` y `mt5_position_id`) y V3 la cierra: orden `filled`, cierre enlazado por `order_db_id`, comisión descontada.
- **Hallazgo:** el arranque exige todo el `.env`, incluido `HISTORICOS_DIR` (carpeta existente), aunque la API no lo use. En el relevo el `.env` de V3 debe llevarlo, o se separa en una tarea aparte.
- **No cubierto por el ensayo (solo se ve en el relevo):** el formato real de `/api/v1/positions`, el EA real, y la copia de la BBDD de legacy (no se ha leído; las pruebas usan el esquema de V3 y el de legacy cargados vacíos).
- **Verificación:** 173 pruebas pasadas con Postgres desechable. Procesos y contenedor de ensayo parados.

## Fase 9: relevo (2026-12-21)

- **Fecha del relevo:** 2026-12-21, ~18:20 UTC (mercado abierto, a petición del propietario porque legacy fallaba: `strategy_v5.j2` pedía `liquidity_line` indefinida, el EA recibía 500 en `/predict`). Las operaciones de `orders`/`trade_outcomes` posteriores a esa hora son de V3 (los ids de orden ≥ 84 son V3; hasta el 83, legacy).
- **Copia de seguridad previa:** `~/backups-forex/trading_20261221_191430.dump` (`pg_dump -Fc`, solo lectura). Referencia: 76 `trade_outcomes`, 83 `orders`, 29.407 `audit_log`.
- **Pasos:** `docker stop trading-fastapi` (parado, no borrado) → V3 con `python -m src.infrastructure.api.arranque .env` en el host, `0.0.0.0:8090` (mismo puerto que legacy). El `.env` de V3 se generó desde el de legacy sin mostrar secretos (token, URL de MT5, comisión, habilitación de pares, clave de la BBDD en `127.0.0.1:5435`); `LOTE_MAX=0.1` (legacy tenía tope por par, V3 uno global).
- **Verificación:** el puente MT5 real responde (cuenta, posiciones, velas H1/H4); el EA llama a V3 y recibe 200 (los 500 de legacy desaparecen); V3 aprobó y abrió 2 órdenes (ids 84 USDJPY SELL 0,06 y 85 AUDNZD BUY 0,07, `pending`) y audita `ai_predict_cycle`, `order_approved` y `ea_decision`.
- **Pendiente de verificar:** que el primer cierre real llegue a `trade_outcomes` (la verificación final de la fase).
- **Diferencia a tener en cuenta:** el payload de `ai_predict_cycle` de V3 es plano (`data->>'symbol'`), el de legacy iba anidado (`data->'data'->>'symbol'`); las consultas históricas de spread deben contemplar ambos.
- **Riesgo operativo:** V3 corre con `nohup` en el host, sin servicio: un reinicio del servidor la para y el EA volvería a recibir errores. Falta un servicio (systemd de usuario o contenedor).
- **Vuelta atrás:** parar V3 (`systemctl --user stop forex-v3`) y `docker start trading-fastapi`.

### Servicio y causa del error de legacy

- V3 corre como servicio de usuario `forex-v3.service` (`~/.config/systemd/user/forex-v3.service`, `Restart=always`, `Linger=yes`): sobrevive a un reinicio. Registros: `journalctl --user -u forex-v3`. Vuelta atrás: `systemctl --user stop forex-v3` y `docker start trading-fastapi`.
- **Causa del error de legacy (`liquidity_line` indefinida):** `src/` se monta desde la carpeta de trabajo. El contenedor arrancó a las 17:01 (hora local) con el código antiguo en memoria; a las 17:15 se cambió a la rama `refactor/indicadores-hasta-plantilla`, cuyas plantillas ya llamaban a `liquidity_line` mientras el proceso en marcha tenía el cargador antiguo. No hay defecto en el código: las 12 pruebas de igualdad del prompt (`test_prompt_indicadores_golden.py`) pasan en esa rama. Basta con **arrancar el contenedor de nuevo** (`docker start trading-fastapi` carga el código del disco); no hace falta cambiar ninguna plantilla. Regla: tras cambiar de rama en legacy, reiniciar el contenedor.

## Filtro de RSI con recorrido (rama `cambio-rsi-recorrido`, 2026-12-21, NO activado)

Decisión del propietario: sustituye el filtro anterior (no comprar > 0,60 ni vender < 0,40). Ahora se **compra** con RSI entre `RSI_MIN_COMPRA` (0,40) y `RSI_MAX_COMPRA` (0,50), incluidos, y **subiendo** respecto a la vela cerrada anterior; se **vende** entre `RSI_MIN_VENTA` (0,50) y `RSI_MAX_VENTA` (0,60) y **bajando**. Fuera de 0,40–0,60 no se opera en ninguna dirección. Un RSI previo que falta bloquea (`sin dato: rsi previo`).

Medición con el probador (6000 H1, ~1 año; spread 1 pip; cambio a EUR aproximado y fijo; equity fijo 1000 €; USDJPY sin M1, peor caso en la H1; antes = RSI ≤ 0,60 compra / ≥ 0,40 venta, sin pendiente):

| Par | Antes: ops / total € | Después: ops / total € |
|---|---|---|
| USDJPY | 295 / −28,9 | 49 / −12,2 |
| USDCHF | 280 / −145,3 | 34 / −20,4 |
| GBPCAD | 373 / −143,8 | 44 / −1,2 |

Lectura: quita ~87 % de las operaciones y pierde menos en euros en los tres pares, pero ninguno es rentable y la media por operación empeora en USDCHF y USDJPY (−0,60 y −0,25 € frente a −0,52 y −0,10): menos pérdida total por operar menos, no por operar mejor. Con 34–49 operaciones la muestra es corta. EURUSD no se midió (hay tres CSV M1 y el lector falla). Falta activarlo: el `.env` de V3 necesita `RSI_MIN_COMPRA` y `RSI_MAX_VENTA`.

### Ajuste del 2026-12-22: umbrales relajados 5 puntos

Decisión del propietario: `RSI_MAX_COMPRA` 0,50 → 0,55 y `RSI_MIN_VENTA` 0,50 → 0,45. Ahora se compra con RSI entre 0,40 y 0,55 y subiendo; se vende entre 0,45 y 0,60 y bajando. La medición de la tabla anterior es con 0,50/0,50; medición del ajuste en la tabla siguiente (mismas condiciones: 6000 H1, spread 1 pip, cambio fijo aproximado).

| Par | 0,60/0,40 sin pendiente | 0,50/0,50 | 0,55/0,45 |
|---|---|---|---|
| USDJPY | 295 / −28,9 | 49 / −12,2 | 109 / −48,4 |
| USDCHF | 280 / −145,3 | 34 / −20,4 | 91 / −21,0 |
| GBPCAD | 373 / −143,8 | 44 / −1,2 | 114 / +7,7 |

(operaciones / total en €). Media por operación con 0,55/0,45: USDJPY −0,44, USDCHF −0,23, GBPCAD +0,07.

## Adaptador directo de MT5 (rama `mt5-directo`, 2026-12-22, sin conectar)

`src/infrastructure/mt5_directo.py`: `PuenteMt5Directo(mt5)` implementa `PuenteMercado` (`velas`, `cuenta`, `posiciones`) sobre la librería `MetaTrader5` (solo Windows). Recibe el módulo ya iniciado, así que no se importa aquí y Linux sigue funcionando. Un resultado `None` o sin velas lanza `RuntimeError` con `last_error()`; un timeframe o tipo de posición desconocido lanza `ValueError`. Pruebas: `tests/test_mt5_directo.py` (10, con un MT5 simulado); suite 178 pasadas, 12 saltadas. **Sin verificar contra un MT5 real.** Falta: elegir el adaptador en `arranque.py`, `mt5.initialize()`, y comprobar en Windows que `positions_get()` sin posiciones devuelve una tupla vacía y no `None`.

Conexión (2026-12-22): variable nueva `MT5_PUENTE=http|directo` (obligatoria, sin valor por defecto) y `crear_puente(cfg)` en `src/infrastructure/api/arranque.py`. Con `directo` importa `MetaTrader5`, llama a `initialize()` y, si falla, no arranca y muestra `last_error()`; cualquier otro valor no arranca. El `.env` real de V3 ya lleva `MT5_PUENTE=http`, así que el servicio actual no cambia (copia anterior en `~/forex-v3-datos/env.antes_mt5puente`). Pruebas: 4 nuevas en `tests/test_arranque.py`; suite 182 pasadas, 12 saltadas.

## Revisión del filtro (plan `docs/superpowers/plans/2026-12-22-filtro-y-chequeo-intra-h1.md`)

### Fase 0: calentamiento de indicadores (2026-12-22)
El `.env` real lleva `PERIODO_WILDER=14`, `EMA_PERIODO=20`, `VELAS_H1=500` y `VELAS_H4=200`. Con 500 velas H1, la semilla de la EMA(20) pesa (19/21)^480 < 1e-20 y la de Wilder(14) (13/14)^486 < 1e-15; con 200 velas H4, el ADX (doble suavizado de Wilder) queda por debajo de 1e-5. La operativa y el probador dan por tanto los mismos indicadores aunque la operativa solo pida 500 velas: **punto cerrado sin cambios de código**. Además, la tarea 5 del plan dará al probador la misma ventana de `VELAS_H1` que a la operativa.

Pendiente para la tarea 5: el `.env` real tiene `HISTORICOS_DIR` apuntando a `resultadosBT` y no a `resultadosBT\bars`, que es donde están los CSV (`.env.example` la define como la carpeta que contiene los `{PAR}_{MARCO}_*.csv`). Hoy ningún código de `src/` la usa; el script del probador sí la usará.

### Fase 1: limpieza del filtro (2026-12-22)
- Quitada la comprobación «contra tendencia» de `motivos_bloqueo`: `decidir` pasaba la dirección como tendencia, así que nunca bloqueaba (el gatillo ya es DI+/DI-). Sin cambio de comportamiento.
- Motivos de RSI fuera de rango: «RSI 0.56 por encima del rango 0.4–0.55 para compra» en lugar de «sobrecompra/sobreventa», que no lo eran. Solo cambia el texto de `audit_log`.
- `rsi()` devuelve NaN, no 0,5, cuando el periodo no tiene ni ganancias ni pérdidas (14 H1 idénticas): es un dato que falta y el filtro ya lo bloquea con «sin dato: rsi». Cambio de regla sin efecto medible con datos reales.

### Fase 2: ventana de entrada (2026-12-22)
La operativa decidía con la última vela H1 cerrada, pero el EA consulta cada par cada ~5 min (mediana medida en `audit_log`, 24 h, uniforme a lo largo de la hora), así que una señal podía abrir en cualquier minuto de la hora o reabrir tras un TP dentro de la misma hora. El probador solo entra en la apertura de la vela siguiente. Ahora `ciclo` solo decide dentro de `VENTANA_ENTRADA_MIN` minutos tras el cierre de la vela (`dentro_de_ventana`: incluye el cierre, excluye su final); fuera, responde HOLD con «fuera de ventana de entrada: N min tras el cierre (máx. M)» sin consultar cuenta ni posiciones. `.env.example` lleva 10 (dos consultas por par con el intervalo medido); el valor debe ser ≥ intervalo del EA. Efecto esperado: la operativa deja de abrir en los 50 minutos siguientes a la ventana; las operaciones que sigan abriendo lo hacen en el mismo punto que el probador, con precio de unos minutos después en lugar de la apertura de la vela.

### Fase 3: medición de A, B y C (2026-12-22)
Probador de V3 (`python -m src.infrastructure.cli.probar PAR --desde 2025-01-01 --hasta 2026-01-01 --variante X [--cada-min 15]`), un año (2025), M1 reales para resolver SL/TP, equity fijo 1000 €, spread fijo por par (EURUSD 0,4; USDJPY 0,9: media de `audit_log`, solo ~24 h), cambio a EUR real desde el H1 de EURUSD/EURJPY. A = decide al cierre de cada H1 (la operativa de hoy); B = cada 15 min con la vela en formación también para el gatillo y el lateral; C = cada 15 min con la vela en formación solo para ATR, EMA y RSI.

| Par | Variante | Ops | Ganadoras | Total € | Media €/op | Peor caída € | Tramos (ops / €) | Compra € | Venta € |
|---|---|---|---|---|---|---|---|---|---|
| EURUSD | A | 112 | 51 | −95,0 | −0,85 | −129,9 | 56 / −11,5 · 56 / −83,5 | −84,0 | −11,0 |
| EURUSD | B 15 | 220 | 123 | +27,7 | +0,13 | −69,3 | 110 / −16,3 · 110 / +43,9 | −33,6 | +61,2 |
| EURUSD | C 15 | 198 | 104 | −37,5 | −0,19 | −71,1 | 99 / −33,2 · 99 / −4,3 | −46,0 | +8,5 |
| USDJPY | A | 120 | 62 | −19,7 | −0,16 | −75,0 | 60 / +0,4 · 60 / −20,1 | −19,2 | −0,5 |
| USDJPY | B 15 | 221 | 112 | −71,6 | −0,32 | −104,7 | 110 / −64,8 · 111 / −6,8 | −20,3 | −51,2 |
| USDJPY | C 15 | 201 | 104 | −37,4 | −0,19 | −79,0 | 100 / −43,6 · 101 / +6,1 | −14,6 | −22,9 |

Puntos saltados por falta de M1: ~2 % (467 en EURUSD, 535 en USDJPY de ~24 000); sin datos de conversión a EUR perdidos.

Lectura: ninguna variante es rentable en los dos pares a la vez (A −115 € en 232 ops; B −44 € en 441; C −75 € en 399). B y C operan el doble, pero la diferencia por operación (−0,50 / −0,10 / −0,19 €) está dentro del ruido con ~200–440 operaciones, y los tramos no son estables (EURUSD B: −16 y +44; USDJPY B: −65 y −7). **No hay evidencia de que operar dentro de la vela mejore a A.** Limitaciones: un solo año, spread fijo estimado con un día de datos, y el desfase conocido de `adx_h4_por_barra` (el probador usa la H4 anterior a la que contiene cada H1; la operativa ya cuenta la H4 que acaba de cerrar), que afecta por igual a las tres variantes.

#### Repetición tras corregir el ADX H4 (2026-12-22)
`adx_h4_por_barra` usaba para la vela que cierra junto con una H4 la H4 anterior; la operativa ya cuenta la que acaba de cerrar. Con datos reales de EURUSD (ene–feb 2025) difería en el 25 % de las velas (horas 3, 7, 11, 15, 19 y 23); corregido, 0 %. Solo interviene en el filtro de lateral. Mismas condiciones que la tabla anterior:

| Par | Variante | Ops | Total € antes → después | Media €/op | Tramos (ops / €) |
|---|---|---|---|---|---|
| EURUSD | A | 112 | −95,0 → −95,0 | −0,85 | 56 / −11,5 · 56 / −83,5 |
| EURUSD | B 15 | 220 | +27,7 → +27,5 | +0,12 | 110 / −16,4 · 110 / +43,9 |
| EURUSD | C 15 | 198 | −37,5 → −37,7 | −0,19 | 99 / −33,4 · 99 / −4,3 |
| USDJPY | A | 119 (antes 120) | −19,7 → −22,9 | −0,19 | 59 / +5,2 · 60 / −28,1 |
| USDJPY | B 15 | 221 | −71,6 → −71,6 | −0,32 | 110 / −64,8 · 111 / −6,8 |
| USDJPY | C 15 | 201 | −37,4 → −37,4 | −0,19 | 100 / −43,6 · 101 / +6,1 |

Conclusión sin cambios: el desfase no explicaba nada; ninguna variante es rentable en ambos pares y las diferencias entre A, B y C siguen dentro del ruido.

### Fase 4: variante elegida (2026-12-22)
Decisión del propietario: **se queda la variante A** (decidir con la última vela H1 cerrada, y solo dentro de `VENTANA_ENTRADA_MIN` minutos tras su cierre; fase 2). No hay cambios de código: `ciclo.py` sigue pasando `h1_actual=h1`. B y C no mejoraron a A con la medición de la fase 3 (un año, EURUSD y USDJPY), y el probador solo modela A con fiabilidad. El script `src/infrastructure/cli/probar.py` conserva `--variante B|C` y `DecisorHistorico.en_punto` para repetir la medición con otros años o con cambios de regla; no hay interruptor en la operativa. Plan cerrado: `docs/superpowers/plans/2026-12-22-filtro-y-chequeo-intra-h1.md`.

Pendiente fuera del plan: el servicio `forex-v3` corre desde el reinicio de la fase 2; el código de las fases 3 y 4 no cambia sus decisiones (huella de `decidir` idéntica en los tests), así que se carga solo en el siguiente reinicio.

## Fase 5: decisión con la vela en formación (variante B), H1 o H4 (2026-12-23)

La operativa decide en cada consulta del EA (~cada 5 min por par) con la vela en formación, sin ventana de entrada; `TEMPORALIDAD=H1|H4` en `.env` (el ADX del lateral sale de H4 o de D1). El probador simula solo esto (`--cada-min 5`), con la vela en formación que incluye el precio del instante, como MT5. Paridad probador–operativa comprobada en `tests/test_paridad.py`.

Medición (equity 1000 €, spread fijo, cada 5 min; se cortó antes de terminar USDJPY H4):

| Par | Temp. | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| EURUSD | H1 | 539 ops, −53,8 € | 547 ops, −302,0 € | 533 ops, −221,7 € |
| EURUSD | H4 | 160 ops, +13,7 € | 175 ops, −44,0 € | 196 ops, −5,7 € |
| USDJPY | H1 | 480 ops, −181,3 € | 444 ops, −227,5 € | 465 ops, −178,4 € |

Referencia 2025 con la operativa anterior (decidir al cierre de H1): EURUSD 112 ops, −95,0 €; USDJPY 119 ops, −22,9 €. Félix despliega con H1. Las tareas 8 (parámetros en H4) y 9 (reentrada) se omiten por decisión suya; la 7 no se volvió a medir.

## Fase 6: reglas de legacy recuperadas (2026-12-23, sin medir)

A partir de `docs/filtros-legacy.txt` y de operaciones reales perdedoras (USDCHF, GBPCAD, USDJPY, AUDNZD):
- `ADX_MIN=0.20`, estricto como legacy: con ADX de las velas de operar igual o inferior no se abre.
- Lateral por señales mínimas: bastan `LATERAL_SENALES_MIN=4` de 6 (ADX, desplazamiento, Bollinger, ATR, MACD y la
  SMA200 plana de legacy, `LATERAL_SMA_PERIODO=200`, `LATERAL_SMA_PENDIENTE_MAX_ATR=0.5`, este último sin medir).
  Legacy era (desplazamiento o SMA200 plana) y el resto, con veto del ADX H4; el «4 de 6» es nuevo.
- RSI como legacy: no se compra por encima de `RSI_MAX_COMPRA=0.60` ni se vende por debajo de `RSI_MIN_VENTA=0.40`;
  se quita la banda con pendiente de `cambio-rsi-recorrido`.
Desplegado sin medir con el probador (incumple la norma); lo mide la fase 2 del plan de mejora.

## EA: una consulta por minuto, todos los pares a la vez (2026-12-23)

`mql5/AI_Quant_Terminal.mq5`: consulta en el primer tick de cada vela de `PollTimeframe` (M1); se quita
`PollOffsetSeconds`. Instalado y comprobado en los cinco gráficos (copia del anterior:
`MQL5\Experts\AI_Quant_Terminal.ex5.bak-20261223`). Los límites de cuenta no cuentan órdenes aprobadas aún sin abrir;
con los valores actuales (1 por par, 5 en total, misma dirección 5, riesgo total 1,0) no importa.

## Plan de mejora, fase 1: el probador hace lo mismo que la operativa (2026-12-23)

Plan: `docs/PLAN_MEJORA_SISTEMA.md`.
- Una decisión por minuto (`--cada-min 1`), como el EA.
- Trailing como el EA: asegura al menos `TRAIL_ATR_MULT` (2) × ATR(14) del gráfico. El EA usa `iATR(PERIOD_CURRENT)`
  con gráficos H1, no un ATR de M5 como se creía.
- Tipo EUR del precio del cruce en el instante (sus M1), como la H1 en curso que lee la operativa. M1 de EURCHF,
  EURJPY y EURCAD exportadas de MT5 desde 2022-12 (EURUSD usa las suyas).
- Ciclo de decisión de ~8 a ~2,1 ms sin cambiar ninguna decisión (semana real de EURUSD y USDJPY a 1 min: mismas
  7055 y 6657 decisiones). Un año-par a 1 min ≈ 13 min.
- Paridad minuto a minuto en `tests/test_paridad.py` (USDCHF y USDJPY, cruce EUR variable).

Diferencias que quedan:
- Spread fijo por par (`PROBADOR_SPREADS_PIPS`) frente al real.
- Sin latencia, deslizamiento ni swap.
- El ATR del trailing es el del momento de decidir; el EA usa el del momento de mover el SL.
- Límites de cuenta por par en el probador frente a cuenta global (hoy no bloquean).
- AUDNZD no se puede medir: faltan sus M1/H1 y las de EURNZD.

## Plan de mejora, fases 2 a 5 (2026-12-23)

- Fase 2 (línea base): parada a petición de Félix tras 4 de 12 ejecuciones (reglas de la fase 6, 1 consulta por
  minuto, equity 1000 €): EURUSD 2023 389 ops −8,9 € (FB 0,99); 2024 335 ops −186,2 € (FB 0,77); 2025 328 ops
  −19,3 € (FB 0,97); USDCHF 2023 369 ops −94,9 € (FB 0,88).
- Fase 3 (gatillo por evento, variante C elegida por Félix): se entra solo si +DI y -DI se cruzaron en una de las
  últimas `GATILLO_VENTANA_VELAS=3` velas (la actual incluida), siguen así y el ADX sube respecto a la vela
  anterior. Sin medir.
- Fase 3, ajuste de Félix: el «ADX subiendo» se sustituye por «DI dominante > `GATILLO_DI_MIN=0.20`» (+DI en compra,
  -DI en venta). Motivo: en un giro de tendencia el ADX baja durante el cruce y tarda unas 8 velas en volver a
  subir, así que con ventana de 3 velas solo se entraba en rupturas desde lateral. El filtro `ADX_MIN` no cambia.
  Sin medir.
- Fase 4 (validar parámetros): omitida; era solo medición.
- Fase 5 (SL/TP, regla de Félix en lugar del RR mínimo): SL `NIVEL_MARGEN_PIPS=3` pips tras el soporte/resistencia
  más cercano y TP 3 pips antes del nivel más cercano por delante, ambos a 0,75 ATR o más. Sin nivel de stop
  (`sin_nivel_stop`) u objetivo (`sin_nivel_objetivo`), o con el SL fuera de `SL_MIN_PIPS`, `SL_MAX_PIPS` o
  `SL_ATR_TOPE` x ATR (`stop_fuera_de_topes`), no se abre. Solo vale el nivel más cercano: si no paga la ganancia
  mínima, `tp_no_paga`. Se quitan `BUFFER_SPREAD_PIPS`, `SL_ATR_FALLBACK` y `MAX_CANDIDATOS`. Sin medir.
- Tests: los escenarios sintéticos (`ONDAS`, mundos del probador y de la paridad) pasan a oscilación dominante con
  tendencia suave, para que haya cruces de DI y niveles a los dos lados; los del probador y la paridad, sin mínimos
  de ganancia ni de bloqueo (prueban mecánica, no rentabilidad).
- Fase 6 (despliegue, 2026-12-23 16:45): `plan-mejora-sistema` fusionada en `master` (avance rápido hasta `c05c748`),
  `.env` de Félix con `GATILLO_VENTANA_VELAS=3`, `GATILLO_DI_MIN=0.20` y `NIVEL_MARGEN_PIPS=3.0`; `forex-v3`
  reiniciado, `/docs` 200, los 5 pares deciden cada minuto. Primer ciclo (16:46): GBPCAD con gatillo de venta
  bloqueado por ADX y RSI; resto «sin señal» o «posición abierta». Todo lo adoptado está sin medir.

## Plan de mejora v2 (2026-12-23)

Detalle en `docs/PLAN_MEJORA_SISTEMA_V2.md`.
- Fase 1: lateral sin la señal ATR/precio (siempre verdadera: máximo histórico 0,0064 frente a 0,015), «3 de 5»;
  `LATERAL_ADX_H4_TENDENCIA_MIN` pasa a `LATERAL_ADX_MAX`. Mismas decisiones.
- Fase 2: fuera el filtro `ADX_MIN` (bloqueaba el 60–64 % de los gatillos por el retraso del ADX).
- Fase 3: fuera el filtro RSI 60/40 (bloqueaba el 23–29 %); la sobreextensión la vigila el agotamiento.
- Fase 4: el gatillo (cruce de DI y DI mínimo) solo mira velas cerradas; filtros, precio y SL/TP con la vela actual.
- Fase 5: desplegado a las 17:03 (`master` en `f4558f7`, `.env` de Félix actualizado, `forex-v3` reiniciado,
  `/docs` 200). Primer ciclo (17:04): GBPCAD pasa los filtros y para en `sin_nivel_objetivo`; el resto «sin señal»
  o «posición abierta».

## Plan de mejora v3 (2026-12-23)

Detalle en `docs/PLAN_MEJORA_SISTEMA_V3.md`.
- Fase 1: el gatillo exige que el DI dominante supere al contrario en más de `GATILLO_DI_SEPARACION_MIN=0.10` en la
  última vela cerrada (sustituye a `GATILLO_DI_MIN`: en el cruce los dos DI valen ~0,22 y el nivel absoluto lo
  cumplía el 84–90 % de los cruces).
- Fase 2: lateral sin la señal de ADX («ADX < 0,25» se cumplía en el 80 % de los gatillos); «3 de 4». Fuera
  `LATERAL_ADX_MAX` y `adx()`.
- Fase 3: horario por par en `PAIRS` (`hora_desde`, `hora_hasta`); USDJPY y AUDNZD de 2 a 21, el resto de 9 a 21.
  Fuera `HORA_APERTURA_DESDE` y `HORA_APERTURA_HASTA`.
- Fase 4: desplegado a las 17:19 (`master` en `f7f1d9a`, `.env` de Félix actualizado, `forex-v3` reiniciado,
  `/docs` 200). Primer ciclo (17:20): «sin señal» en todos menos EURUSD («posición abierta»).
- Tras el v3 (2026-12-23): `AGOTAMIENTO_MAX_ATR` de 1,5 a 2,5. Con el gatillo por separación de los DI, la
  distancia a favor a la EMA20 en el gatillo tiene mediana ~1,7 ATR: con 1,5 el agotamiento bloqueaba el 58–64 % de
  los gatillos (47–58 % como único motivo); con 2,5 bloquea el ~18 % más extendido.

## Plan sin gatillo (2026-12-24)

Detalle en `docs/PLAN_SIN_GATILLO.md`. El cruce de DI acertaba un 49,6 % (+1 ATR antes que −1 ATR, 2015–2026) frente
a un 49,3 % al azar, y ningún otro gatillo probado cubría los costes con varias operaciones al día. Decisión de Félix
(cuenta demo): sin gatillo; cada consulta del EA decide y solo los filtros dicen si se abre. Sin medir con el
probador.
- Fase 1: la separación de los DI pasa a filtro, con la vela en formación (`GATILLO_DI_SEPARACION_MIN` →
  `DI_SEPARACION_MIN`).
- Fase 2: fuera el gatillo; el sentido es el DI dominante en la vela en formación. Fuera `GATILLO_VENTANA_VELAS`,
  `Mercado.cerradas` y `velas_cerradas`. Motivo sin sentido: «sin dirección».
- Fase 3: lateral sin Bollinger (se cumplía en el 76–77 % de las velas), «2 de 3». Fuera `BOLLINGER_PERIODO`,
  `BOLLINGER_DESVIACIONES` y `LATERAL_BB_POS_MAX`.
- Fase 4: histograma del MACD del lateral en ATR (`LATERAL_MACD_HIST_MAX_ATR=0.15`; sobre el precio la señal iba del
  52 % al 68 % según el par).
- Fase 5: `DI_SEPARACION_MIN=0.05` (con 0,10 bloqueaba el 53–57 % de las velas; con 0,05, el 28–31 %).
- Fase 6: spread máximo como fracción del SL (`SPREAD_MAX_FRAC_SL=0.10`, sustituye a `SPREAD_MAX_PIPS`); se comprueba
  en `preparar`, tras el SL (motivo `spread_caro`).
- Fase 7: desplegado a las 12:12 (`master` en `089d70c`, `.env` actualizado por Claude con permiso de Félix,
  `forex-v3` reiniciado, `/docs` 200). Primer ciclo (12:13): GBPCAD BUY; EURUSD y USDCHF «mercado lateral»,
  USDJPY «separación DI 0.04 <= 0.05», AUDNZD lateral, separación y fuera de horario.
- Tras el plan sin gatillo (2026-12-24): se estudió añadir el ADX(14) H4 (última H4 cerrada, < 0,25) como cuarta
  señal del lateral. Con H1 2023–2026 de 4 pares, comparando el rango de las 24 h siguientes en las velas que no son
  laterales y en las que sí: el ADX H4 bajo marca justo las que luego se mueven más (−0,29 ATR, en los 4 pares y los
  dos tramos); con él, «2 de 4» −0,09, «3 de 4» 0,00 y «4 de 4» +0,10. Sin él, «2 de 3» +0,10 y «3 de 3» +0,28
  (marca el 11 % de las velas frente al 40 %). No se añade. «3 de 3» se descartó antes de desplegarlo: es más
  permisivo y no habría parado la compra de GBPCAD de las 12:13 en pleno rango (solo 1 de 3 señales decía lateral).
  Sigue `LATERAL_SENALES_MIN=2`.

## Entrada en contra de la ruptura H4 (2026-12-24)

Plan: `docs/PLAN_RUPTURA_H4.md`. Segunda entrada junto a la del DI dominante, sin cambiar `decidir` ni el probador:
en los 60 minutos tras el cierre de las velas H4 de las 20 h y las 0 h (bróker), si esa vela rompe el máximo o el
mínimo de las 55 anteriores (solo la primera), se entra en contra con SL y TP a 2 ATR de H4; solo cuenta y riesgo.
Si no abre, decide la entrada de siempre. Simplificaciones: sin tabla ni columna nuevas (la auditoría del ciclo lleva
`estrategia` y se llega a la orden y al cierre por el `cycle_id`); reutiliza el contrato de dinero de `preparar`
(`_con_dinero`). Pendiente fuera de alcance: el EA les aplica el mismo bloqueo y trailing que a las demás.

## Inventario de legacy (2026-12-24)

Leído en `U:\forex-ppo-llm` (solo código; sin `.env`): rutas de `fastapi/main.py` y routers, bucles de fondo de
`_start_background_tasks`, escrituras en tablas, servicios de `fastapi/services` y vigilantes externos. Contrastado
con la base (qué escribía legacy hasta el 21-12 y qué escribe V3) y con los campos del EA.

| Función de legacy | Dónde | Estado en V3 |
|---|---|---|
| `/predict`, `/orders/prepare`, `/trade/filled`, `/ea/decision` | routers | **Migrado** (`app.py`) |
| Filtros, lateral, riesgo, lote, límites de cuenta | `entry_gate`, `risk_guardian`, `trade_setup` | **Migrado**, salvo lo de abajo |
| Racha de pérdidas (`risk_pair_state`), firma HMAC, rechazo por reloj | `risk_guardian`, `order_manager` | **Descartado** y declarado |
| PPO, LLM, reentreno, deriva, copia de modelos, autoridad del LLM, replay del LLM, diario e insights, rutas de modelo y `smc` | `ml/`, `services/qwen_*`, `drift_monitor`, `llm_replay`, `trade_journal`… | **Descartado** (plan de migración) |
| Auditoría cruzada | `cross_audit` | **Descartado**: sus comprobaciones son del PPO y el LLM |
| Rotura y parcheo del feed MCP | `feed_breaker`, `feed_patcher` | **Descartado**: V3 usa la librería de MT5 directa |
| Bloqueo por noticias: calendario de Forex Factory, alto impacto, divisas del par, ±15 min | `news_filter` (`_check_news_blackout`) | **Falta**. Estaba activo: 255 ciclos bloqueados, el último el 18-12 |
| Alertas con nivel (log + Telegram) y límite de repetición | `alerting` | **Falta**: V3 no avisa de nada |
| Aviso de silencio del EA (45 min sin `ai_predict_cycle`, salvo fin de semana) | `predict_silence` | **Falta** |
| Vigilante externo: salud, edad del último ciclo, equity y caída, latencia | `monitor_nocturno.py` | **Falta** |
| `/health` con el estado del reloj y de MT5 | `main.py` | **Falta** |
| Base de tiempos y desfase del bróker detectado y guardado | `timebase`, `broker_clock_store` | **Falta** (`broker_clock_state` sin escribir desde el 21-12) |
| Curva de equity: una foto por minuto, para auditar la caída a precio de mercado | `equity_curve` | **Falta** (`equity_snapshots` sin escribir desde el 21-12) |
| Registro diario inmutable (equity, operaciones y PnL del día, caída) | `daily_ledger` (`ops/daily_ledger.jsonl`, 1.559 líneas) | **Falta** (salvo las partes del LLM y el PPO) |
| Orden enlazada con su orden y posición de MT5 al cerrar; si falta `order_db_id`, casa por ticket o por par y sentido | `mark_order_filled` | **Falta**: V3 solo cierra por `order_db_id`; si falta, la orden se queda `pending` |
| Cuarentena de cierres con PnL inverosímil (más de 1/5 del equity) | `trades._quarantine` | **Falta** |
| Deslizamiento frente al precio de la decisión | `trades._slippage`, `decision_quote` | **Falta** (V3 guarda 0 por defecto) |
| Validaciones al aprobar: precio dentro de rango, SL en pips dentro de límites, orden duplicada (mismo par y entrada ±1 pip) | `order_validator` | **Falta**: V3 tiene idempotencia por ciclo, geometría, volumen y cupos |
| «Misma dirección» por exposición al USD (EURUSD compra y USDCHF venta son el mismo lado) | `usd_exposure`, `risk_guardian` | **Cambiado y declarado** (Félix, 2026-12-24): V3 cuenta por compra y venta, no por exposición al USD |
| Panel web (`frontend/`, rutas `/now`, `/decisions`, `/results`) | `dashboard` | **Descartado** (Félix, 2026-12-24: de momento no se usa) |
| Métricas de latencia | `performance_metrics`, `/api/v1/metrics` | **Falta**; lo cubre el vigilante |

Nota: legacy guardaba `trade_outcomes` en el reloj del bróker **a propósito** (`timebase.py`). No es una regresión de V3,
pero choca con la regla de un único módulo de conversión. Decisión de Félix (2026-12-24): se mantiene la hora del
bróker en `trade_outcomes`; la única conversión vive en `src/domain/reloj.py`.

- Refactor, fase 0 (2026-12-24): fuera `simulador.simular` y `simulador.puntos_h1`. Solo los usaban los tests; el probador
  decide en cada minuto con `simular_puntos`. Los tests construyen sus puntos con `falsos.puntos_al_cierre`.
- Refactor, fase 1 (2026-12-24): filtros y lateral por composición. `domain/lectura.py` calcula los indicadores una sola
  vez por decisión (`Lectura`, con `None` si falta un dato). Cada filtro (`FiltroLateral`, `FiltroSeparacionDI`,
  `FiltroHorario`, `FiltroAgotamiento`) y cada señal del lateral (`SenalDesplazamiento`, `SenalMacdPlano`,
  `SenalSmaPlana`) es una pieza con una sola responsabilidad; `motivos_bloqueo` las recorre en orden. Fuera
  `ParametrosFiltros`, `ParametrosLateral` y `es_lateral`. Mismos motivos y misma huella de decisiones.
  `tests/test_complejidad.py` fija complejidad ≤ 6, ≤ 25 líneas y ≤ 5 argumentos; las 38 excepciones llevan su fase.
- Funcionalidades, fase 2 (2026-12-24): alertas. Puerto `Alertas`, `application/alertas.py` (`Nivel`,
  `AlertasLimitadas`: la misma alerta no se repite antes de `ALERTA_VENTANA_S` y las repeticiones van en la siguiente;
  las críticas nunca se limitan) y `infrastructure/alertas_log.py` (logger `alertas`, en UTC, a `v3.log`). Legacy
  además mandaba a Telegram: descartado por decisión de Félix. Primer consumidor: el cierre rechazado con 422, que no
  llega a `trade_outcomes`, es alerta `CRITICO`.
- Despliegue (2026-12-24, 13:09:40 UTC): `master` avanza a la rama `refactor-clean-code` (refactor fases 0 y 1 y
  funcionalidades fase 2). `/docs` 200; los ciclos de USDJPY y AUDNZD de las 13:10 dan los mismos motivos que los de las
  13:09 con el código anterior.
- Funcionalidades, fase 3 (2026-12-24): reloj del bróker. `domain/reloj.py` (`desfase_horas`, el único módulo de
  conversión; mismo criterio que `timebase._offset_from_price` de legacy: horas enteras, ±12 h como máximo y
  `RELOJ_TOLERANCIA_MIN` = 5, los 300 s de `QUOTE_MAX_AGE_S`) y `application/reloj.py` (`VigiaReloj`, en cada `/predict`,
  guarda en `broker_clock_state` cuando cambia). Convenio declarado y fijado en un test: `trade_outcomes.entry_time` y
  `exit_time` llevan la hora del bróker en bruto, como legacy. Legacy medía además con las velas H1 si faltaba el precio;
  V3 siempre tiene `mt5_time`, así que no hace falta.
- Despliegue (2026-12-24, 13:15:04 UTC): funcionalidades fase 3. `/docs` 200; los 5 `/predict` de las 13:16 responden 200
  sin alertas del reloj (desfase medido de 2 h, igual al guardado por legacy, así que `broker_clock_state` no se
  reescribe) y con los mismos motivos que antes del reinicio.
- Funcionalidades, fase 4 (2026-12-24): cierre enlazado y cuarentena. Con `order_db_id`, la orden guarda su ticket y su
  posición de MT5 (`confirmar_orden`, con `COALESCE`) y se cierra. Sin él no se toca ninguna orden y se alerta `ERROR`,
  como legacy (`mark_order_filled` no casa por par y sentido). Un cierre con |PnL| mayor que `CIERRE_PNL_MAX_FRAC_EQUITY`
  (0,2) del equity va a `audit_log` como `trade_quarantined`, no a `trade_outcomes`, con alerta `CRITICO` y respuesta
  `quarantined`. Diferencia con legacy: sin equity de MT5 la petición falla y el EA reintenta. Con los 93 cierres
  guardados no cambia nada: el mayor |PnL| es 23,12 € y ninguno de V3 llegó sin `order_db_id`.
- Despliegue (2026-12-24, 13:22:40 UTC): funcionalidades fase 4. `/docs` 200; los 5 `/predict` de las 13:23 responden 200
  sin alertas y con los motivos de siempre. El enlace del cierre se comprueba con el próximo cierre real (EURUSD, USDCHF
  y GBPCAD siguen abiertas): `orders.mt5_order_id` y `mt5_position_id` deben quedar rellenos.
- Funcionalidades, fase 5 (2026-12-24): conciliación (nueva; legacy no la tenía). `Conciliador` cada
  `CONCILIACION_CADA_MIN` = 5 con gracia `CONCILIACION_GRACIA_MIN` = 10; cuenta por par y sentido y señala las órdenes
  `pending` más antiguas que sobran como `cierre_ausente` (audit_log y alerta `CRITICO`), sin cerrarlas.
  `ordenes_abiertas` devuelve `OrdenViva`. Prueba en seco con datos reales: las 10 huérfanas del 1 de diciembre.
- Datos (2026-12-24, decisión de Félix): órdenes 18–26 `cancelled` (el EA informó `error_buy`, nunca llegaron a MT5);
  cierre manual de la 27 guardado en `trade_outcomes` (+0,07 €, deal 11445305272). Script: `ops/resolver_huerfanas_2026-12-24.py` (local, sin versionar).
  Tras ello, la conciliación en seco no da ningún cierre ausente.
- `/ea/decision` con `error_buy` o `error_sell`: la orden del ciclo pasa a `rejected` (`registrar_decision_ea`) con alerta
  `ERROR`. Funcionalidad nueva: legacy tampoco lo hacía y de ahí salieron las nueve huérfanas.
- Despliegue (2026-12-24, 13:34:03 UTC): conciliación y rechazo por error del EA. `/docs` 200; los `/predict` de las 13:35
  responden 200 con los motivos de siempre; la primera conciliación no da ningún `cierre_ausente`.
- Funcionalidades, fase 6 (2026-12-24): deslizamiento. `ai_predict_cycle` audita `bid`, `ask` y `mt5_time`; al cerrar,
  `cotizacion_orden` los lee de la auditoría del ciclo de la orden (legacy usaba una caché en memoria que se perdía al
  reiniciar) y se guardan `quote_*` y `slippage_pips` = |entrada − ask (compra) o bid (venta)| / pip
  (`domain/ejecucion.py`). Sin dato, `NULL` explícito (la columna tiene `DEFAULT 0`, que ya no se usa).
  - Base real (decisión 4): `UPDATE trade_outcomes SET slippage_pips = NULL WHERE slippage_pips = 0 AND quote_bid IS NULL`
    → 18 filas (ids 77–94: los 17 ceros de V3 y el cierre manual de la 27). Quedan 5 ceros de legacy con cotización.
- Despliegue (2026-12-24, 13:43:11 UTC): deslizamiento. `/docs` 200; los 5 `/predict` de las 13:44 responden 200 con los
  motivos de siempre y su `ai_predict_cycle` ya lleva `bid`, `ask` y `mt5_time`.
- Funcionalidades, fase 7 (2026-12-24): noticias. Legacy (`services/news_filter.py`): High y Medium, ±15 min, caché de
  4 h y, si fallaba, abría igual (fail-open). V3: `domain/noticias.py` (`Evento`, `noticia_cercana`, `cubre`; las
  divisas salen del símbolo en lugar de la tabla de legacy), `application/noticias.py` (`VigiaNoticias`, un cerrojo
  para que los 5 pares hagan una sola descarga), `infrastructure/calendario_ff.py`. Solo High, puerta antes de las dos
  estrategias, último calendario válido si falla la descarga y, si no lo hay, se opera sin él (como legacy, por
  decisión de Félix: una API externa no puede parar la operativa), reintento a los 10 min.
- Arreglo (2026-12-24, 14:32 UTC): la fase 6 mandaba `slippage_pips` y `quote_*` a `registrar_cierre` y el repositorio
  Postgres los rechazaba (`CAMPOS_CIERRE`): los cierres de las 13:45–13:51 (órdenes 100, 102 y 103) dieron 422. El EA
  solo reintenta el último: el de la 102 entró tras el arreglo; los de la 100 (deal 11815904732, SL) y la 103
  (deal 11815991624, TP) siguen fuera de `trade_outcomes` por decisión de Félix. La conciliación los detectó.
  Test nuevo: todo lo que se guarda de un cierre está en `CAMPOS_CIERRE` (el repositorio falso aceptaba cualquier campo).
- Funcionalidades, fase 8 (2026-12-24): silencio del EA, `GET /salud`, log rotado y test de base caída (ver el plan).
  Legacy lo hacía con `monitor_nocturno.py` externo; V3 lo hace dentro del servicio, sin vigilante del proceso colgado.
- Despliegue (2026-12-24, 14:44 UTC): vigilancia. La acción de la tarea `forex-v3` lleva ahora la salida suelta a
  `v3.salida.log` (antes `v3.log`; disparador y `IgnoreNew` intactos). `/salud` da 200 con las cuatro comprobaciones
  en `ok`; `v3.log` lo escribe V3 en UTC con el nombre del registro; los `/predict` responden 200.
- Funcionalidades, fase 9 (2026-12-24): curva de equity (una foto por minuto, `source='v3'`; legacy dejó de hacerlas el
  21-12) y registro diario en `%LOCALAPPDATA%orex-v3
egistro_diario.jsonl`, solo añadiendo. Prueba en seco con
  datos reales del 18, 23 y 24-12; el 23 y el 24 salen sin equity ni caída porque no hay fotos esos días.
- Despliegue (2026-12-24, 14:54 UTC): curva de equity y registro diario. Una foto `v3` por minuto desde las 14:54; el
  registro escribió al arrancar la línea del 23-12 (sin equity: no había fotos). `/salud` 200; `/predict` 200.
- Funcionalidades, fase 10 (2026-12-24): desvío de la entrada frente a la cotización de su ciclo (sustituye a los rangos
  fijos `VALID_RANGES` de legacy) y duplicado (otra orden `pending` del par a ≤ 1 pip en 48 h, como `check_duplicate`
  de legacy). Prueba en seco: la orden 105 entró al ask exacto de su ciclo (0 pips).
- Despliegue (2026-12-24, 15:04 UTC): validaciones de precio y duplicado. `/salud` 200; los `/predict` de las 15:05 y
  15:06 responden 200. Ese arranque cargó también `DI_SEPARACION_MIN=0.10` (antes 0.05), cambiado en el `.env` entre
  las 14:49 y las 15:02 UTC fuera de estas fases.
- Funcionalidades, fase 11 (2026-12-24): cierres manuales marcados con `cierre_manual` en `audit_log`. Para separarlos:
  `SELECT t.* FROM trade_outcomes t JOIN audit_log a ON a.event = 'cierre_manual' AND a.cycle_id = t.deal_ticket::text`.
  Hasta hoy hay 20 cierres con `exit_reason` `manual` y un solo evento (orden 27); los anteriores no se marcan.
- Despliegue (2026-12-24, 15:12 UTC): cierres manuales marcados. `/salud` 200; `/predict` 200.
- Filtro nuevo (2026-12-24, decisión de Félix tras la orden 104 de GBPCAD): `FiltroCaidaSeparacionDI`. Con la vela
  en formación, la separación de los DI en el sentido de la operación no puede caer más de
  `DI_SEPARACION_CAIDA_MAX=0.05` frente a la de la última vela cerrada. La orden 104 compró a las 15:46 del bróker
  con la separación cayendo de 0,13 a 0,05 y la vela −1 ATR desde su apertura; tocó el SL por 0,6 pips. Reproducida
  con las M1 de MT5: hoy la bloquean este filtro y `DI_SEPARACION_MIN=0.10`. Sobre velas H1 completas de 2025–2026
  (EURUSD, USDCHF, GBPCAD, EURJPY), una caída de más de 0,05 se da en el 6 % de las que pasan la separación mínima.
  Sin dato de la vela cerrada, no se abre. Lo usan por igual la operativa y el probador (`filtros_par`).
- Despliegue (2026-12-24, 15:26 UTC): filtro de caída de la separación de los DI. `/salud` 200; 15 `/predict` con 200
  de 15:27 a 15:29, todos HOLD por otros motivos (el filtro nuevo aún no ha saltado).
- Filtro nuevo (2026-12-24, petición de Félix): `FiltroAdx`. No se abre si el ADX(14) de las velas de operar, con la
  vela en formación y en escala 0 a 1, es menor que `ADX_MIN`. Félix pidió 0 por defecto; por la norma de «sin
  valores por defecto en el código» se decidió `ADX_MIN=0` obligatorio en `.env` (con 0 no bloquea nada; sin dato
  de ADX, «sin dato: ADX»). Vuelve el ADX que quitó `03ef476`, ahora con `<` (antes `<=`) y como filtro propio. Se
  borra `test_adx_min_ya_no_existe`. Referencia H1 2025–2026 (EURUSD, USDCHF, GBPCAD, EURJPY): mediana 0,23–0,24;
  por debajo de 0,20 el 34–39 % de las velas.
- Despliegue (2026-12-24, 15:34 UTC): filtro de ADX mínimo con `ADX_MIN=0`. `/salud` 200; 15 `/predict` con 200 de
  15:35 a 15:37, sin motivos de ADX.
- Filtro recuperado (2026-12-24, petición de Félix): `FiltroRsi`. No se compra con RSI(14) > `RSI_MAX_COMPRA=0.65` ni
  se vende con RSI < `RSI_MIN_VENTA=0.35` (0 a 1, con la vela en formación). Vuelven `rsi()` (sin movimiento, NaN) y
  los motivos que quitó `54eea50`; se borra `test_el_rsi_ya_no_se_configura`. Va el último, como en legacy. Sobre
  velas H1 de 2025–2026 (EURUSD, USDCHF, GBPCAD, EURJPY) bloquea el 21–22 % de las velas con sentido.
- Despliegue (2026-12-24, 15:40 UTC): filtro RSI 0,65/0,35. `/salud` 200; 10 `/predict` con 200 de 15:41 a 15:42.
  El filtro ya bloquea: EURUSD «RSI 0.67 por encima del máximo 0.65 para compra» y USDCHF «RSI 0.29 por debajo del
  mínimo 0.35 para venta».
- Refactor, fase 2 (2026-12-24): `decidir` solo orquesta. `sentido(Lectura)` en `domain/sentido.py`; `Mercado` lleva
  la `Lectura`, que el ciclo y el probador calculan una vez; `Decision.atr`; `Posicion` y `riesgo_posicion_eur` en
  `domain/cuenta.py`. Se borra `direccion_di`. Huella de `test_decision` sin cambios (`5269828e…`).
- Despliegue (2026-12-24, 15:48 UTC): refactor fase 2. `/salud` 200; 15 `/predict` con 200 de 15:49 a 15:51. Ese
  arranque cargó también los cambios de Félix en el `.env` de las 15:48 UTC: `DI_SEPARACION_MIN=0.05`,
  `RSI_MAX_COMPRA=0.68`, `RSI_MIN_VENTA=0.32`. A las 15:51 abrió la orden 107 (EURUSD BUY a 1,07081, SL 13,6 pips,
  TP 6,9 pips).
- Refactor, fase 3 (2026-12-24): objetos de parámetros en riesgo (`Entrada`, `Cuenta`, `Niveles`, `Distancias`),
  niveles (`Busqueda`), simulador (`Costes`), probador (`DatosHistoricos`, `ParametrosPrueba`, `ContextoOrden`), CLI
  (`Prueba`) y repositorio (`OrdenNueva`). Sin excepciones de la fase 3 en `test_complejidad`; huella sin cambios.
- Despliegue (2026-12-24, 16:00 UTC): refactor fase 3. `/salud` 200; 15 `/predict` con 200 de 16:01 a 16:03. Aún sin
  `/v1/orders/prepare` con el código nuevo (`registrar_orden(OrdenNueva)`): se comprueba con la próxima orden.
- Refactor, fase 4 (2026-12-24): `Ciclo` con pasos de una tarea, `LectorCuenta` compartido con la aprobación de
  órdenes, puertos `Auditoria`, `EstadoDiario` y `Ordenes`, y `crear_app` con los casos de uso montados (`CasosEa`).
- Refactor, fase 5 (2026-12-24): complejidad 6 o menos en simulador, cuenta, órdenes, riesgo, niveles, vela parcial y
  `crear_app`. Solo quedan en `test_complejidad` las excepciones de `config.py` (fase 6).
- Refactor, fase 6 (2026-12-24): `src/infrastructure/config/` con `entorno`, `campos` y `montaje`; sin excepciones en
  `test_complejidad`.
- Despliegue (2026-12-24, 16:19 UTC): refactor fases 4, 5 y 6 juntas. `/salud` 200; 15 `/predict` con 200 de 16:20 a
  16:22, sin respuestas distintas de 200; motivos de HOLD como antes. Sigue sin `/v1/orders/prepare` con el código
  nuevo: se comprueba con la próxima orden.
- Despliegue (2026-12-24, 16:31 UTC): `leer_env` lee el `.env` en UTF-8. `/salud` 200; 15 `/predict` con 200 de 16:31
  a 16:33, sin respuestas distintas de 200; motivos de HOLD como antes.
- Bloqueo tras pérdida (2026-12-24): tras un cierre con `pnl < 0` en `trade_outcomes`, ese par no abre (ni por DI ni
  por ruptura H4) el resto de la vela del cierre y `BLOQUEO_TRAS_PERDIDA_VELAS` velas enteras más. Se activa con
  `BLOQUEO_TRAS_PERDIDA=true`. El probador lo aplica con sus propias pérdidas (`DecisorHistorico.cerrada`). Legacy no
  lo tenía. Probador EURUSD 2-16/11/2026 cada 15 min: con bloqueo 17 operaciones y −21,24 EUR; sin él, 20 y −4,75.
- Despliegue (2026-12-24, 16:50 UTC): bloqueo tras pérdida activo (`BLOQUEO_TRAS_PERDIDA=true`, 2 velas) y `.env`
  ordenado por bloques con un comentario por variable. `/salud` 200; 15 `/predict` con 200 de 16:51 a 16:53, sin
  respuestas distintas de 200. USDCHF llegó al riesgo (consulta de su última pérdida, del 21/12: no bloquea).
- Ratio TP/SL mínimo (2026-12-25): `preparar` no abre si el TP queda por debajo de `RATIO_TP_SL_MIN` veces el SL
  (motivo `ratio_tp_sl_bajo`; 0 no limita). No se aplica a la ruptura H4 (`preparar_atr`: SL y TP fijos del `.env`).
  Origen: la orden 109 (GBPCAD BUY del 24/12 a 1,83619, TP 15,1 y SL 17,5 pips, comprada 1,3 pips bajo el máximo del
  día) y la 107. En el probador, el 78-83 % de las operaciones tenía TP < SL y eran las que perdían. Probador cada 5
  min con `ADX_MIN=0`, GBPCAD 16/09-16/12/2026 y EURUSD 23/08-23/11/2026 (operaciones y EUR): sin la regla 121 y
  −256,36, y 109 y −144,27; con 0,8, 88 y −80,65, y 55 y −58,31; con 1,0, 60 y +38,10, y 37 y +83,52; con 1,2, 41 y
  +33,48, y 26 y +67,74. Elegido 1,0. Descartadas en la misma medición: no abrir con un swing a favor más cerca que
  la banda del TP (mejora GBPCAD y empeora EURUSD, también a 0,25 ATR) y `ADX_MIN=0.20` (efecto pequeño y opuesto
  en los dos pares).
- Despliegue (2026-12-25, 11:21 UTC): ratio TP/SL mínimo activo (`RATIO_TP_SL_MIN=1.0`). Durante el trabajo
  `ADX_MIN` cambió en el `.env` desde fuera (0 → 0.20 → 0.25); Félix pidió volver a 0 antes de desplegar. Arranque
  sin errores; `/salud` 503 solo por `ciclo`, igual que antes del reinicio: es Navidad, el mercado está cerrado y el
  EA no consulta desde las 22:05 UTC del 24. El primer `/predict` con la regla llegará con la reapertura.
- Salidas del EA (2026-12-25): no se cambian. Probador cada 5 min con la configuración en vivo (`ADX_MIN=0`,
  `RATIO_TP_SL_MIN=1.0`) en EURUSD, GBPCAD, USDJPY y USDCHF, con las mismas entradas para todas las variantes, en
  dos periodos de 6 meses: A 23/05-23/11/2026 (GBPCAD 16/06-16/12) y B los 6 meses anteriores. Actual: A 432
  operaciones y −810 EUR (bruto −27, costes 783); B 560 y −820 (bruto +98, costes 919). Con TP = SL, sin
  aseguramientos ni costes, las entradas aciertan el 48,3 % en A y el 50,4 % en B (433 de 875): lo del azar. Para
  cubrir los costes (~1,7 EUR por operación, ~0,09 R) harían falta ~54,5 %. Seis variantes (sin bloqueo, bloqueo a
  1R, disparo a 16 EUR, asegurar 8 EUR, sin trailing, trailing a 1 ATR) y la de solo SL/TP: frente a la actual, por
  par y mes (51), t entre −0,65 y +1,04; las que empeoran en A mejoran en B y al revés. `TrailingATRMult=1` pasa el
  criterio del diseño (+142 EUR en A y +23 en B, 3 de 4 pares en cada uno) pero mejora solo en 25 de 51 pares-mes:
  ruido. Con entradas sin ventaja las salidas solo reparten el resultado; la pérdida son los costes. Diseño en
  `docs/superpowers/specs/2026-12-25-salidas-del-ea-design.md`.
- Ventaja de las entradas (2026-12-25): ninguna pieza de la entrada por DI cubre los costes. Decisión al cierre de cada
  H1 con las funciones del dominio (lectura igual a `leer`: diferencia máxima 7e-15), 01/03/2015-23/11/2026, EURUSD,
  GBPCAD, USDJPY y USDCHF, una posición a la vez, TP y SL de 1 ATR y costes incluidos. Toda la dirección acierta el
  50,0 % en 2015-2020 y el 48,7 % en 2021-2026, con 54,7 % necesario; el sistema (filtros + niveles), el 50,0 % y el
  50,3 % (4.680 operaciones, −0,08 R netos por operación). Ningún filtro, hora, lado ni par pasa del 52,4 % en ningún
  periodo; con TP de 0,5, 2 y 3 ATR y con el TP/SL de `preparar`, ninguno es positivo en los dos periodos. Ruptura H4
  (mismo simulador que el probador, solo sus entradas, 538 operaciones): sin las salidas del EA, +0,049 y +0,035 R
  netos por operación (52,9 % y 52,3 % ganadoras), z = 0,98; con las salidas del EA, +0,052 y −0,007. Positiva, pero
  no se distingue del azar; el estudio del 24/12 (+0,07 R, 55,4 %) no se reproduce con esa fuerza. Diseño en
  `docs/superpowers/specs/2026-12-25-ventaja-de-las-entradas-design.md`.
- Ventaja de las entradas en D1 (2026-12-25): tampoco hay ventaja. Mismo método con velas diarias: CSV diario desde
  2011 (igual al H1 agrupado por día), lectura igual a `leer`, resultados con velas H1, sin filtro de horario,
  referencia del lateral a 24 velas, sin el tope de pips del SL y sin swap. El coste baja a ~0,017 R por operación
  (ATR D1 mediano de 65 a 131 pips frente a 1-2 pips de coste). Dirección con TP = SL = 1 ATR: 48,5 % y 50,3 %
  (necesario 50,8 %), −0,046 y −0,012 R netos. Sistema con su TP/SL de niveles: −0,008 y −0,014 R (218 y 250
  operaciones de unos 6 días). Ninguno pasa. Lo mejor, cuando el lateral bloquea con el TP/SL de niveles (+0,072 y
  +0,051 R, z = 1,55) y las compras (+0,039 y +0,115 R, z = 1,71): lo esperable por azar en un centenar de pruebas.
- Recorrido máximo a favor (2026-12-25): filtro nuevo `FiltroRecorrido`, tras el agotamiento. No se abre si el precio
  ya ha avanzado a favor más de `RECORRIDO_MAX_ATR` (3,0) ATR desde el cierre de hace `LATERAL_VENTANA_HORAS` (la
  referencia del lateral), con la vela en formación; motivo `recorrido: 4.2 ATR a favor (máx. 3.0)` y, sin dato, no se
  abre. No se aplica a la ruptura H4, que no pasa por los filtros. Origen: la orden 107 (EURUSD, +4,2 ATR en 24 h y
  1,94 ATR sobre la EMA). En 2015-2026, al cierre de cada H1 en los 4 pares, quita el 31 % de las entradas del sistema;
  las que quedan aciertan el 50,6 % y el 51,3 % con TP = SL (antes, 50,0 % y 50,3 %) y pierden −0,094 y −0,079 R con
  el TP/SL de niveles (antes, −0,105 y −0,086). Probador cada 5 min (`ADX_MIN=0`, `RATIO_TP_SL_MIN=1.0`) en los
  periodos A y B de las salidas del EA (operaciones y EUR): sin el filtro, 432 y −810, y 560 y −820; con 3,0, 343 y
  −804, y 419 y −421; con 3,5, 368 y −925, y 464 y −414; con 4,0, 394 y −919, y 498 y −487. Con 3,0 mejoran 7 de los 8
  pares-periodo (GBPCAD en A pierde 6 EUR más). Buena parte de la mejora viene de abrir un 21-25 % menos. Descartado:
  limitar la distancia a la EMA a 1,5-2,0 ATR (no mejora). Con el filtro ya en el código, el probador reproduce A:
  EURUSD 53 y +46,22, GBPCAD 97 y −139,93, USDJPY 139 y −309,63, USDCHF 54 y −400,43.
- Despliegue (2026-12-25, 12:47 UTC): recorrido máximo activo (`RECORRIDO_MAX_ATR=3.0`) en los 5 pares. Desde la
  copia del inicio, el `.env` solo cambió en esa variable. Arranque sin errores; `/salud` 503 solo por `ciclo`, igual
  que antes del reinicio: el mercado está cerrado por Navidad. Las alertas de conciliación de las órdenes 100 y 103
  (cierre ausente) vienen del 24/12 a las 13:48 UTC, no de este cambio.
- Cierre ausente con un solo aviso (2026-12-25): la conciliación recordaba en memoria los cierres ausentes avisados,
  así que cada reinicio repetía la alerta crítica y la auditoría. Las órdenes 100 (GBPCAD) y 103 (EURUSD), `pending`
  sin posición desde el 24/12, sumaban 17 filas de auditoría cada una. Ahora lee de la auditoría las órdenes ya avisadas
  (`cierres_ausentes_auditados`): cada cierre ausente se avisa una sola vez, también tras reiniciar. Siguen `pending`
  hasta que las resuelva una persona. Desplegado a las 12:57 UTC: sin líneas de conciliación al arrancar ni filas
  nuevas de auditoría.
