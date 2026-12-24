# Plan: funcionalidades de legacy que faltan en V3

Rama `refactor-clean-code`, un commit por fase. Fecha: 2026-12-24. Va junto a `docs/PLAN_REFACTOR_CLEAN_CODE.md`.

**Estado:** fase 1 (inventario) hecha; el resto pendiente de revisión por Félix.

## Punto de partida

El inventario completo está en `docs/MIGRACION.md`, «Inventario de legacy». Lo marcado como **falta** o **cambiado
sin declarar** es lo que recoge este plan. Pruebas principales:
- 10 órdenes del 1 de diciembre siguen `pending` sin posición ni cierre.
- `orders.mt5_order_id` y `mt5_position_id`: 84 % rellenos con legacy y 0 % con V3.
- `broker_clock_state` y `equity_snapshots` no se escriben desde el 21-12.
- `slippage_pips` es 0 en los 17 cierres de V3 por el valor por defecto de la columna.
- El bloqueo por noticias de legacy paró 255 ciclos (el último el 18-12) y V3 no lo tiene.
- V3 no emite ninguna alerta.

## Reglas de todo el plan

- TDD: primero el test, verlo fallar y luego el código. Siempre también con un par JPY.
- El código nuevo cumple desde el principio los límites de `tests/test_complejidad.py` (fase 1 del refactor). Por eso
  este plan arranca después de las fases 0 y 1 del refactor.
- Todo parámetro nuevo va en `.env` y `.env.example`, sin valores por defecto. Si falta, no arranca.
- Sin cambios de esquema: todas las tablas y columnas existen. Sin `except Exception` ni datos rellenados.
- Cada fase cambia comportamiento: se despliega y se comprueba en la base y en `audit_log` antes de la siguiente.
- Las tareas periódicas viven en infraestructura (`arranque`) y llaman a casos de uso de aplicación.

## Fase 1 — Inventario de legacy · HECHA

`docs/MIGRACION.md`, «Inventario de legacy».

## Fase 2 — Alertas

Las fases siguientes avisan a través de esta.
- Puerto `Alertas` con `avisar(nivel, componente, mensaje)` y niveles `AVISO`, `ERROR` y `CRITICO`.
- Adaptadores:
  - log: siempre;
  - Telegram: si Félix lo quiere, con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`.
- La misma alerta (nivel, componente y huella del mensaje) no se repite antes de `ALERTA_VENTANA_S`; las repeticiones
  se cuentan y se anexan a la siguiente. `CRITICO` nunca se limita.
- `.env`: `ALERTA_VENTANA_S` (y los de Telegram, si aplica).

Commit: `feat: alertas con nivel y limite de repeticion`.

## Fase 3 — Reloj del bróker

- `src/domain/reloj.py`:
  - `desfase_horas(hora_broker_s, ahora_utc_s, tolerancia_min) -> Optional[int]`: horas enteras, o `None` si la
    diferencia no cae cerca de una hora entera.
  - `a_utc(hora_broker_s, desfase_h) -> datetime`: la única conversión de V3.
- El ciclo detecta el desfase en cada `/predict` y lo guarda en `broker_clock_state` cuando cambia. Si no hay desfase
  válido, alerta `ERROR`.
- **Según decida Félix (decisión 2):**
  - convertir a UTC `entry_time` y `exit_time` de `trade_outcomes` (regla de `CLAUDE.md`);
  - o mantener el convenio de legacy (reloj del bróker) y declararlo en `puertos.py` y en la documentación.
  - Si se convierte y no hay desfase conocido, `/trade/filled` responde 503 y el EA reintenta desde su cola.
- `.env`: `RELOJ_TOLERANCIA_MIN`.

Commit: `feat: desfase del reloj del broker detectado y guardado`.

## Fase 4 — Cierre enlazado y cierres sospechosos

- `PeticionCierre` y `Cierre` aceptan `opening_order_ticket`.
- `registrar_cierre` llama a `confirmar_orden(order_db_id, opening_order_ticket, position_id)`.
- Si no llega `order_db_id`, casa la orden viva por el ticket de MT5 y, si no, por par y sentido, como
  `mark_order_filled` de legacy. Así no queda `pending` para siempre.
- **Cuarentena:** un cierre con `|pnl|` mayor que `CIERRE_PNL_MAX_FRAC_EQUITY` del equity no entra en
  `trade_outcomes`. Se guarda como `trade_quarantined` y alerta `CRITICO`. Si esa escritura falla, la petición falla y
  el EA reintenta.
- `.env`: `CIERRE_PNL_MAX_FRAC_EQUITY` (legacy: 0,2).

Commit: `feat: cierre enlazado con MT5 y cuarentena de cierres inverosimiles`.

## Fase 5 — Conciliación

- Caso de uso `conciliar`: cada orden `pending` con más de `CONCILIACION_GRACIA_MIN` minutos y sin posición abierta en
  MT5 (por ticket o, si no lo hay, por par) es un **cierre ausente**. Se audita `cierre_ausente` y alerta `CRITICO`.
  No se marca como cerrada.
- Tarea periódica cada `CONCILIACION_CADA_MIN`.
- Las 10 huérfanas del 1 de diciembre se revisan en el historial de MT5 (¿se ejecutaron?) y se resuelven con Félix.
- `.env`: `CONCILIACION_CADA_MIN` y `CONCILIACION_GRACIA_MIN`.

Commit: `feat: conciliacion de ordenes frente a MT5`.

## Fase 6 — Deslizamiento

- `ai_predict_cycle` audita también `bid`, `ask` y `mt5_time`.
- Al cerrar, con el `cycle_id` de la orden se guardan `quote_bid`, `quote_ask`, `quote_time` y `slippage_pips`
  = |`entry_price` − ask (compra) o bid (venta)| / pip, como legacy. Se prueba con un par JPY.
- Sin dato, `NULL` explícito, nunca el 0 por defecto.
- Los 17 ceros de V3 pasan a `NULL` (decisión 5).

Commit: `feat: deslizamiento de cada cierre frente al precio de la decision`.

## Fase 7 — Bloqueo por noticias

- Puerto `Calendario` con `eventos(desde, hasta) -> list[Evento]`, donde `Evento(hora_utc, divisa, impacto,
  titulo)`.
- Adaptador del calendario semanal de Forex Factory (el mismo espejo que usaba legacy), con caché de
  `NOTICIAS_CACHE_MIN`.
- `FiltroNoticias` (composición de la fase 1 del refactor): bloquea si hay un evento de alto impacto de una de las dos
  divisas del par a menos de `NOTICIAS_VENTANA_MIN`. Motivo: `noticia: <título>`. Se aplica también a la ruptura H4.
- Si el calendario no se puede leer: «sin dato: noticias» y no se abre.
- Se mide con el probador solo si hay histórico del calendario; si no, se declara sin medir.
- `.env`: `NOTICIAS_VENTANA_MIN` (legacy: 15) y `NOTICIAS_CACHE_MIN`.

Commit: `feat: bloqueo de aperturas por noticias de alto impacto`.

## Fase 8 — Vigilancia

- **Silencio del EA:** tarea cada `SILENCIO_CADA_MIN`. Si el último `ai_predict_cycle` tiene más de
  `SILENCIO_MAX_MIN`, alerta `ERROR`, salvo con el mercado cerrado (desde el viernes a la hora de cierre hasta el
  domingo a la de apertura, en `.env`).
- **`GET /salud`:** comprueba la base, MT5, el desfase del reloj y la edad del último ciclo en menos de
  `SALUD_TIMEOUT_S`. El vigilante de la tarea programada la consulta y relanza V3 si no responde, para detectar el
  proceso colgado y no solo el muerto.
- **Log rotado** con `LOG_MAX_MB` y `LOG_COPIAS`.
- **Base caída:** test de que `/trade/filled` falla (no 200) para que el EA conserve el cierre en su cola.
- **Pasos de Félix, guiados:** Docker después de Tailscale en Linux y prueba de reinicio del equipo Windows.

Commit: `feat: vigilancia del EA, salud y log rotado`.

## Fase 9 — Curva de equity y registro diario

- **Curva:** tarea cada `EQUITY_FOTO_CADA_MIN` → `foto_equity(equity, balance, flotante)`, con fuente `v3`. Su
  consumidor es la caída a precio de mercado del registro diario.
- **Registro diario:** al cerrar el día del bróker se añade una línea a `ops/registro_diario.jsonl`, sin reescribir
  nunca las anteriores y versionada en git: equity, operaciones y PnL del día por par y estrategia, ganadoras y
  perdedoras, y caída desde el máximo (de `equity_snapshots`). Sin las partes del PPO y el LLM.
- `.env`: `EQUITY_FOTO_CADA_MIN` y `REGISTRO_DIARIO_RUTA`.

Commit: `feat: curva de equity y registro diario inmutable`.

## Fase 10 — Validaciones al aprobar la orden

- **Precio coherente con el mercado:** la entrada no se aleja más de `ORDEN_DESVIO_MAX_PIPS` del bid o el ask
  actuales de MT5. Sustituye a los rangos fijos por símbolo de legacy.
- **Orden duplicada:** se rechaza si hay otra orden viva del mismo par con la entrada a menos de 1 pip, creada en las
  últimas `ORDEN_EDAD_MAX_H` horas. Cubre el hueco entre aprobar y ver la posición en MT5.
- **SL en pips:** según decida Félix (decisión 8), porque la ruptura H4 no tiene topes.
- `.env`: `ORDEN_DESVIO_MAX_PIPS` y `ORDEN_EDAD_MAX_H`.

Commit: `feat: validaciones de precio y duplicado al aprobar la orden`.

## Fase 11 — Cierres manuales

`PeticionCierre` acepta `magic_match` y `opening_magic`. Lo que se hace con un cierre manual depende de la
decisión 4.

Commit: `feat: los cierres manuales se distinguen de los del sistema`.

## Fase 12 — «Misma dirección» y panel

- **Misma dirección**, según la decisión 6:
  - por exposición al USD, como legacy;
  - o por sentido de la orden, como hoy, declarándolo.
- **Panel:** solo si Félix lo usa (decisión 7). Si lo usa, se reescribe sobre los datos de V3 (ciclos, motivos,
  resultados y equity). Si no, queda descartado y anotado.

Commit: según lo decidido.

## Decisiones de Félix

1. ~~Acceso al código de legacy~~: hecho (`U:\forex-ppo-llm`).
2. **Hora de los cierres:** convertir a UTC (regla de `CLAUDE.md`) o mantener el reloj del bróker como legacy. Si se
   convierte, qué hacer con las 93 filas ya guardadas.
3. **Alertas:** solo en el log, o también por Telegram. ¿Legacy tenía Telegram configurado y lo leías?
4. **Cierres manuales:** registrarlos marcados o no registrarlos.
5. **Los 17 deslizamientos a 0 de V3:** pasarlos a `NULL`.
6. **«Misma dirección»:** por exposición al USD o por sentido de la orden.
7. **Panel web de legacy:** ¿lo usabas?
8. **SL en pips al aprobar:** validarlo solo para la entrada DI, o no validarlo (la ruptura H4 no tiene topes).

## Orden

1. Fases 0 y 1 del refactor.
2. Este plan, de la fase 2 a la 12.
3. Fases 2 a 6 del refactor.

El refactor no cambia el comportamiento y puede esperar; estas carencias pierden datos o protecciones cada día.
