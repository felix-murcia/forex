# Plan: funcionalidades de legacy que faltan en V3

Rama `refactor-clean-code`, un commit por fase. Fecha: 2026-12-24. Va junto a `docs/PLAN_REFACTOR_CLEAN_CODE.md`.

**Estado:** pendiente de revisión por Félix.

## Cómo se han encontrado

No hay acceso al código de legacy desde Windows (SSH a `asus` sin clave). Se ha comparado lo que sí se puede
comprobar:
- Qué tablas y columnas rellenaba legacy y V3 ya no.
- Qué eventos auditaba legacy y V3 ya no.
- Qué campos envía el EA y V3 descarta.
- Lo que `docs/PLAN_MIGRACION_V3.md` declaró que se migraba.
- Las reglas de `CLAUDE.md`.

Por eso la fase 1 es un inventario de legacy completo: lo de abajo es lo encontrado, no necesariamente todo.

| Carencia | Prueba | Regla o plan que la exige |
|---|---|---|
| Ninguna comprobación de que cada orden acabe en `trade_outcomes` | 10 órdenes (de la 18 a la 27, del 1 de diciembre) siguen `pending` sin posición en MT5 ni cierre | «Cada cierre debe quedar en `trade_outcomes`; si no, es un error crítico» |
| Orden sin enlace con su posición de MT5 | `orders.mt5_order_id` y `mt5_position_id`: 84 % rellenos con legacy, 0 % con V3. El EA ya envía `opening_order_ticket` y `position_id` en cada cierre y V3 los descarta | Órdenes y cierres (`PLAN_MIGRACION_V3`) |
| Desfase del reloj del bróker sin detectar | `broker_clock_state` sin escribir desde el 21-12. `trade_outcomes` guarda la hora del bróker como si fuera UTC, con 2 h de más (orden 101: creada a las 12:00 UTC, `entry_time` 14:00) | «El desfase se detecta, nunca se fija»; «un único módulo de conversión» |
| Sin deslizamiento | `quote_bid`, `quote_ask` y `quote_time`: 74 % con legacy, 0 % con V3. `slippage_pips` sale 0 en los 17 cierres de V3 por el valor por defecto de la columna (dato falso). Con legacy, media de 0,63 pips y máximo de 2,2 | «Un dato que falta no se rellena» |
| Sin curva de equity | `equity_snapshots` sin escribir desde el 21-12 (legacy guardó 12.515 fotos) | «Infraestructura: … curva de equity» (`PLAN_MIGRACION_V3`) |
| Bloqueo por noticias sin revisar | El plan lo dejó para la fase 2 («migraré lo que no dependa del LLM») y no hay rastro en `docs/MIGRACION.md`. `exit_reason` admite `news` | «Bloqueo por noticias y por sesión» (`PLAN_MIGRACION_V3`) |
| Cierres manuales mezclados con los del sistema | El EA envía `magic_match` y `opening_magic` y V3 los descarta. Hay 2 cierres manuales (`magic=0`) en `trade_outcomes` sin distinguir | Estadísticas del sistema sin contaminar |
| Proceso colgado sin detectar; log sin rotar; reinicio del equipo sin probar | `docs/MIGRACION_WINDOWS.md`, «Límites que quedan» | Fiabilidad de la operativa |

## Reglas de todo el plan

- TDD: primero el test, verlo fallar y luego el código. Siempre también con un par JPY.
- El código nuevo cumple desde el principio los límites de `tests/test_complejidad.py` (fase 1 del refactor). Por eso
  este plan arranca después de las fases 0 y 1 del refactor.
- Todo parámetro nuevo va en `.env` y `.env.example`, sin valores por defecto. Si falta, no arranca.
- Sin cambios de esquema: todas las columnas y tablas ya existen. Sin `except Exception` ni datos rellenados.
- Cada fase cambia comportamiento: se despliega y se comprueba en `audit_log` y en la base antes de la siguiente.

## Fase 1 — Inventario de legacy

Requiere acceso de lectura al código de legacy (clave SSH a `asus` o una copia). Sale una tabla en
`docs/MIGRACION.md`, «Inventario de legacy», con cada ruta HTTP, tarea periódica, escritura en tabla, evento de
auditoría y campo del EA. Cada uno queda marcado como **migrado** (dónde), **descartado** (por qué) o **falta**.
Lo que salga como **falta** se añade a este plan como fase nueva antes de seguir.

Commit: `docs: inventario de funciones de legacy frente a V3`.

## Fase 2 — Reloj del bróker

- `src/domain/reloj.py`:
  - `desfase_horas(hora_broker_s, ahora_utc_s, tolerancia_min) -> Optional[int]`: horas enteras. Devuelve `None` si
    la diferencia no cae a menos de `tolerancia_min` de una hora entera.
  - `a_utc(hora_broker_s, desfase_h) -> datetime`: la única conversión de todo V3.
- Puerto `Reloj` (`leer_offset_reloj` y `guardar_offset_reloj`). El ciclo detecta el desfase en cada `/predict`, con
  `mt5_time` y la hora UTC del servidor, y lo guarda solo cuando cambia (fuente `predict`). Así el cambio de horario
  se detecta solo.
- `registrar_cierre` convierte `entry_time` y `exit_time` a UTC. Si no hay desfase conocido, responde 503 y el EA
  reintenta desde su cola: nunca se guarda una hora sin convertir.
- Se corrige el docstring de `puertos.py` («reloj del bróker, en bruto»).
- `.env`: `RELOJ_TOLERANCIA_MIN`.

Commit: `feat: desfase del reloj del broker detectado y cierres en UTC`.

## Fase 3 — Orden enlazada con su posición

- `PeticionCierre` y `Cierre` aceptan `opening_order_ticket`.
- `registrar_cierre` llama a `confirmar_orden(order_db_id, opening_order_ticket, position_id)` antes de
  `cerrar_orden`.
- Se comprueba si los dos puentes de MT5 dan el ticket de cada posición abierta. Si lo dan, `Posicion` pasa a llevar
  `ticket`, que usa la fase 4.

Commit: `feat: cada orden queda enlazada con su orden y su posicion de MT5`.

## Fase 4 — Conciliación de órdenes y cierres

- Caso de uso `conciliar(repo, puente, ahora)`: cada orden `pending` con más de `CONCILIACION_GRACIA_MIN` minutos y
  sin posición abierta en MT5 (por ticket o, si no hay ticket, por símbolo) es un **cierre ausente**.
  - Queda auditada como `cierre_ausente`, con nivel de error en el log.
  - No se marca como cerrada: sigue avisando hasta que llegue su cierre o alguien la resuelva.
- Lo lanza una tarea periódica de infraestructura (`arranque`) cada `CONCILIACION_CADA_MIN`.
- Las 10 órdenes huérfanas del 1 de diciembre se revisan una por una en el historial de MT5: si se ejecutaron y su
  cierre no llegó, o si nunca se ejecutaron. Se resuelven con Félix y queda anotado.
- `.env`: `CONCILIACION_CADA_MIN` y `CONCILIACION_GRACIA_MIN`.

Commit: `feat: conciliacion de ordenes abiertas frente a MT5 y aviso de cierre ausente`.

## Fase 5 — Deslizamiento

- La auditoría de `ai_predict_cycle` guarda también `bid`, `ask` y `mt5_time` de la consulta.
- `registrar_cierre`, con el `cycle_id` de la orden, lee ese precio y guarda `quote_bid`, `quote_ask`, `quote_time`
  (en UTC) y `slippage_pips` = sentido × (`entry_price` − precio de la consulta) / pip. Usa el ask si compra y el bid
  si vende, y se prueba con un par JPY.
- Si falta el dato (orden sin ciclo o sin precio de entrada), se guarda `NULL` explícito, nunca el 0 por defecto.
- Los 17 cierres de V3 con `slippage_pips = 0` se pasan a `NULL`, previa confirmación de Félix.

Commit: `feat: deslizamiento de cada cierre frente al precio de la decision`.

## Fase 6 — Curva de equity

- Tarea periódica cada `EQUITY_FOTO_CADA_MIN`: `foto_equity(equity, balance, equity − balance)`, con fuente `v3`.
- **Condición:** que Félix confirme quién la lee (análisis, panel). Si nadie la lee, `foto_equity` vuelve a la fase 0
  del refactor y se elimina.
- `.env`: `EQUITY_FOTO_CADA_MIN`.

Commit: `feat: foto periodica del equity`.

## Fase 7 — Bloqueo por noticias

Depende del inventario (fase 1). Hay que ver en el código de legacy qué fuente de noticias usaba, cuánto antes y
después bloqueaba, y si dependía del LLM. Si no dependía del LLM, se migra como filtro más (con la composición de la
fase 1 del refactor) y se mide con el probador. Si dependía, queda descartado y anotado.

Commit: `feat: bloqueo de aperturas por noticias` o `docs: bloqueo por noticias descartado`.

## Fase 8 — Cierres manuales

- `PeticionCierre` acepta `magic_match` y `opening_magic`.
- Lo que se haga con un cierre manual lo decide Félix:
  - registrarlo y auditarlo como `cierre_manual`;
  - o no registrarlo en `trade_outcomes`.

Commit: `feat: los cierres manuales se distinguen de los del sistema`.

## Fase 9 — Fiabilidad de la operativa

- **Salud:** ruta `GET /salud` que comprueba la base y MT5 en menos de `SALUD_TIMEOUT_S`. El vigilante de la tarea
  programada la consulta y relanza V3 si no responde. Así se detecta el proceso colgado, no solo el muerto.
- **Log rotado** por tamaño: `LOG_MAX_MB` y `LOG_COPIAS`.
- **Base caída:** test de que `/trade/filled` responde con un error (no 200) para que el EA conserve el cierre en
  su cola.
- **Pasos de Félix en Linux, guiados:** arranque de Docker después de Tailscale y prueba de reinicio del equipo
  Windows.
- `.env`: `SALUD_TIMEOUT_S`, `LOG_MAX_MB` y `LOG_COPIAS`.

Commit: `feat: comprobacion de salud, log rotado y cierres retenidos si cae la base`.

## Decisiones de Félix

1. Acceso de lectura al código de legacy para el inventario (fase 1).
2. Las 93 filas de `trade_outcomes` con la hora desplazada: corregirlas a UTC, o dejarlas y anotar la fecha de corte.
3. Curva de equity: quién la lee (fase 6).
4. Cierres manuales: registrarlos marcados o no registrarlos (fase 8).
5. Los 17 `slippage_pips = 0` de V3: pasarlos a `NULL` (fase 5).

## Orden

Fase 0 y fase 1 del refactor, después este plan entero y después las fases 2 a 6 del refactor. El refactor no cambia
el comportamiento y puede esperar; estas carencias pierden datos cada día que pasan.
