# Plan: funcionalidades de legacy que faltan en V3

Rama `refactor-clean-code`, un commit por fase. Fecha: 2026-12-24. Va junto a `docs/PLAN_REFACTOR_CLEAN_CODE.md`.

**Estado:** fase 1 (inventario) hecha; decisiones de Félix tomadas el 2026-12-24; el resto pendiente.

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

## Fase 2 — Alertas · HECHA (desplegada el 2026-12-24)

Las fases siguientes avisan a través de esta.
- Puerto `Alertas` con `avisar(nivel, componente, mensaje)` y niveles `AVISO`, `ERROR` y `CRITICO`.
- Un solo adaptador: el log (decisión 2).
- La misma alerta (nivel, componente y huella del mensaje) no se repite antes de `ALERTA_VENTANA_S`; las repeticiones
  se cuentan y se anexan a la siguiente. `CRITICO` nunca se limita.
- `.env`: `ALERTA_VENTANA_S`.
- Primer consumidor: un cierre que no llega a `trade_outcomes` (422) es alerta `CRITICO` del componente
  `cierres`. Las alertas salen por el logger `alertas`, en UTC, a `v3.log`.

Commit: `feat: alertas con nivel y limite de repeticion`.

## Fase 3 — Reloj del bróker · HECHA (desplegada el 2026-12-24)

- **Convenio (decisión 1):** `trade_outcomes` sigue guardando la hora del bróker, como legacy. Se declara en
  `puertos.py`, en la columna de `docs/MIGRACION.md` y en un test que fija el convenio.
- `src/domain/reloj.py` es el único módulo de conversión:
  - `desfase_horas(hora_broker_s, ahora_utc_s, tolerancia_min) -> Optional[int]`: horas enteras, o `None` si la
    diferencia no cae cerca de una hora entera.
  - `hora_broker(ahora_utc_s, desfase_h)`: se escribe con su primer consumidor (fases 8 y 9), no antes.
- `application/reloj.py`, `VigiaReloj`: en cada `/predict`, antes del ciclo, detecta el desfase con `mt5_time`
  (`TimeCurrent` del EA) y el reloj UTC del equipo, y lo guarda en `broker_clock_state` (fuente `v3:predict`) cuando
  cambia. Si no es válido, alerta `ERROR` con texto fijo, para que el limitador las agrupe.
- Consumidores: el día del bróker del registro diario (fase 9) y `/salud` (fase 8), que corren sin una consulta del EA.
- `.env`: `RELOJ_TOLERANCIA_MIN`.

Commit: `feat: desfase del reloj del broker detectado y guardado`.

## Fase 4 — Cierre enlazado y cierres sospechosos · HECHA (desplegada el 2026-12-24)

- `PeticionCierre` y `Cierre` aceptan `opening_order_ticket`.
- `registrar_cierre` llama a `confirmar_orden(order_db_id, opening_order_ticket, position_id)` y cierra la orden. Un
  ticket o una posición que faltan (0) se guardan como `NULL`, sin pisar lo que hubiera.
- **Corregido al leer legacy:** si no llega `order_db_id` no se toca ninguna orden y se alerta `ERROR`. Legacy no casaba
  por par y sentido a propósito («podría asociar el fill a una orden distinta»). Casar por el ticket tampoco sirve: el EA
  solo informa de los cierres, así que el ticket no se conoce antes. Esa orden la encuentra la conciliación (fase 5).
- **Cuarentena:** un cierre con `|pnl|` mayor que `CIERRE_PNL_MAX_FRAC_EQUITY` del equity no entra en
  `trade_outcomes`. Se guarda como `trade_quarantined` y alerta `CRITICO`. Si esa escritura falla, la petición falla y
  el EA reintenta.
- `.env`: `CIERRE_PNL_MAX_FRAC_EQUITY` (legacy: 0,2). El equity sale de MT5 en cada cierre; si no se puede leer,
  la petición falla y el EA reintenta (legacy guardaba el cierre sin validar).

Commit: `feat: cierre enlazado con MT5 y cuarentena de cierres inverosimiles`.

## Fase 5 — Conciliación · HECHA (desplegada el 2026-12-24)

- `application/conciliacion.py`, `Conciliador`: por par y sentido, si hay más órdenes `pending` que posiciones abiertas
  en MT5, sobran las más antiguas; las de más de `CONCILIACION_GRACIA_MIN` minutos son **cierres ausentes**. Se audita
  `cierre_ausente` y alerta `CRITICO`, una vez por orden y arranque. No se marca como cerrada.
  - Corregido: no se casa por ticket (las órdenes pendientes aún no lo tienen) y no basta con «hay una posición del
    par»: la 18 y la 19 (EURUSD compra) quedaban tapadas por la 103.
- `infrastructure/tareas.py`: tarea periódica cada `CONCILIACION_CADA_MIN`. Un fallo pasajero de MT5 o de la base se
  alerta `ERROR` y sigue; cualquier otro error la para con alerta `CRITICO`.
- Prueba en seco (2026-12-24) con la base y MT5 reales: salen justo las 10 huérfanas (18–27); 100, 102 y 103 no.
- Las 10 huérfanas del 1 de diciembre, resueltas con Félix (2026-12-24) con `ops/resolver_huerfanas_2026-12-24.py` (local; `ops/` no se versiona):
  - 18 a 26: el EA informó `error_buy` y MT5 no tiene ninguna operación `AIQ:18`…`AIQ:26` → `cancelled`, con evento
    `orden_cancelada`.
  - 27: se ejecutó y se cerró a mano un minuto después (+0,07 €, operación 11445305272) sin llegar a `trade_outcomes` →
    guardado con `registrar_cierre` (motivo `manual`, sin comisión simulada, como legacy entonces) y evento
    `cierre_manual`.
- **Nueva (Félix, 2026-12-24):** si el EA informa `error_buy` o `error_sell` en `/ea/decision`, la orden del ciclo pasa a
  `rejected` y se alerta `ERROR`. Así nacieron las nueve huérfanas; ni legacy ni V3 lo hacían.
- `.env`: `CONCILIACION_CADA_MIN` y `CONCILIACION_GRACIA_MIN`.

Commit: `feat: conciliacion de ordenes frente a MT5`.

## Fase 6 — Deslizamiento · HECHA (desplegada el 2026-12-24)

- `ai_predict_cycle` audita también `bid`, `ask` y `mt5_time`.
- Al cerrar, con el `cycle_id` de la orden se guardan `quote_bid`, `quote_ask`, `quote_time` y `slippage_pips`
  = |`entry_price` − ask (compra) o bid (venta)| / pip, como legacy. Se prueba con un par JPY.
- Sin dato, `NULL` explícito, nunca el 0 por defecto.
- Los 17 ceros de V3 pasan a `NULL` en la base real (decisión 4), con la consulta anotada en `docs/MIGRACION.md`.
- Hecho: la cotización se lee de la auditoría del ciclo de la orden (`cotizacion_orden`), no de una caché en memoria
  como legacy: sobrevive a un reinicio. El pip de cada par llega en `ParametrosCierre.pip_precio`.
  - En la base: 18 filas a `NULL` (ids 77–94): los 17 ceros de V3 y el cierre manual de la orden 27 guardado hoy.
    Los 5 ceros de legacy con cotización (ids 23, 32, 49, 61, 74) son deslizamientos medidos y se quedan.

Commit: `feat: deslizamiento de cada cierre frente al precio de la decision`.

## Fase 7 — Bloqueo por noticias · HECHA (pendiente de desplegar)

Decisiones de Félix (2026-12-24), que corrigen lo de abajo:
- Solo impacto High (`NOTICIAS_IMPACTOS=["High"]`); legacy bloqueaba también Medium.
- Puerta en el ciclo, no filtro de la composición: `ciclo` pregunta a `VigiaNoticias` tras «posición abierta» y antes
  de la ruptura H4 y de la DI. Los filtros puros y el probador no cambian (no hay histórico del calendario: sin medir).
- Si la descarga falla, vale el último calendario bueno mientras le queden eventos por llegar (`cubre`); si no, se
  opera sin calendario. Cada fallo, alerta `ERROR`. **Félix (2026-12-24): «el calendario no debe bloquear la
  aplicación. No podemos depender de una api externa»**: sustituye a «sin dato: noticias» de abajo y es una excepción
  explícita a la regla «un dato que falta no se rellena: no se abre».
- Añadido: `NOTICIAS_REINTENTO_MIN` = 10. El espejo responde 429 si se le pide a menudo; tras un fallo no se esperan
  las 4 h de la caché para volver a tener calendario.
- Un calendario con un evento ilegible (sin zona horaria, sin campo) no se usa a medias: `CalendarioNoDisponible`.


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

## Fase 8 — Vigilancia · HECHA (desplegada el 2026-12-24)

Decisiones de Félix (2026-12-24), que corrigen lo de abajo:
- Vigilante del proceso colgado: «de momento pasamos de esto». Queda `GET /salud`, sin vigilante que la consulte.
- `GET /salud` sin token y con respuesta mínima: `{"ok", "base", "mt5", "reloj", "ciclo"}` con `ok`/`fallo`; 200 o 503.
- V3 escribe y rota su propio log (`registro.configurar_log`, todo al registro raíz, uvicorn con `log_config=None`);
  la tarea `forex-v3` lleva la salida suelta (tracebacks de arranque) a `v3.salida.log`.

Hecho:
- `domain/reloj.py`: `hora_broker` (el consumidor que faltaba) y `mercado_cerrado`. En hora del bróker el mercado
  cierra el sábado 00:00 y abre el lunes 00:00 (medido en las M1 del 18 al 21 de diciembre): `MERCADO_CIERRE=[5, 0]`,
  `MERCADO_APERTURA=[0, 0]`.
- `application/silencio.py`, `VigiaSilencio`: cada `SILENCIO_CADA_MIN`, alerta `ERROR` si el último `ai_predict_cycle`
  tiene más de `SILENCIO_MAX_MIN`, salvo con el mercado cerrado ahora o hace `SILENCIO_MAX_MIN` (margen tras la
  apertura). Sin desfase conocido se avisa igual. Los festivos (25 de diciembre, 1 de enero) no se conocen: avisará.
- `LOG_MAX_MB` pasa a `LOG_MAX_BYTES` (la regla de números sueltos no deja escribir 1024).
- Test de base caída: `/trade/filled` responde 500 y el EA conserva el cierre.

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

## Fase 9 — Curva de equity y registro diario · HECHA (desplegada el 2026-12-24)

Decisiones de Félix (2026-12-24), que corrigen lo de abajo:
- El registro va fuera del repositorio, sin versionar: `REGISTRO_DIARIO_RUTA` =
  `%LOCALAPPDATA%orex-v3
egistro_diario.jsonl` (`ops/` está en `.gitignore` y V3 corre desde el checkout).
- Una foto por minuto, como legacy: `EQUITY_FOTO_CADA_MIN=1`.

Hecho:
- Una tarea `equity` cada `EQUITY_FOTO_CADA_MIN`: `foto_equity` (fuente `v3`) y `RegistroDiario`. Al cambiar el día del
  bróker escribe la línea de ayer si no está; los días de mercado cerrado no tienen línea; sin desfase del reloj,
  alerta y nada. Solo ayer: un día perdido con V3 parado no se rellena.
- Estrategia de cada cierre: `estrategia` de la auditoría del ciclo de su orden; legacy y ciclos antiguos, «sin dato».
- Caída: (máximo de `equity_snapshots` hasta el final del día − peor foto del día) / máximo, en %.
- Importes en céntimos y caída en centésimas.

- **Curva:** tarea cada `EQUITY_FOTO_CADA_MIN` → `foto_equity(equity, balance, flotante)`, con fuente `v3`. Su
  consumidor es la caída a precio de mercado del registro diario.
- **Registro diario:** al cerrar el día del bróker se añade una línea a `ops/registro_diario.jsonl`, sin reescribir
  nunca las anteriores y versionada en git: equity, operaciones y PnL del día por par y estrategia, ganadoras y
  perdedoras, y caída desde el máximo (de `equity_snapshots`). Sin las partes del PPO y el LLM.
- `.env`: `EQUITY_FOTO_CADA_MIN` y `REGISTRO_DIARIO_RUTA`.

Commit: `feat: curva de equity y registro diario inmutable`.

## Fase 10 — Validaciones al aprobar la orden · HECHA (desplegada el 2026-12-24)

Hecho, con dos cambios sobre lo de abajo:
- El precio de referencia es el ask (compra) o el bid (venta) que el EA mandó a `/predict` en el mismo ciclo
  (`cotizacion_ciclo`, auditado desde la fase 6), no un tick nuevo: el puente HTTP no tiene ruta de ticks y no se
  inventa. Sin esa cotización: «sin dato: cotización del ciclo» y no se aprueba (dato propio).
- El pip del duplicado va en `.env` (`ORDEN_DUPLICADA_MAX_PIPS=1`, como legacy), por la regla de que todo parámetro va
  en `.env`. `ORDEN_DESVIO_MAX_PIPS=10`, `ORDEN_EDAD_MAX_H=48` (legacy: 48).
- Orden de los rechazos: solicitud, mercado (desvío y duplicado), cuenta. `deslizamiento_pips` pasa a
  `distancia_pips`: una sola función para la distancia en pips.
- Las órdenes 100 y 103, pendientes sin resolver, cuentan como vivas para el duplicado hasta el 26-12.

- **Precio coherente con el mercado:** la entrada no se aleja más de `ORDEN_DESVIO_MAX_PIPS` del bid o el ask
  actuales de MT5. Sustituye a los rangos fijos por símbolo de legacy.
- **Orden duplicada:** se rechaza si hay otra orden viva del mismo par con la entrada a menos de 1 pip, creada en las
  últimas `ORDEN_EDAD_MAX_H` horas. Cubre el hueco entre aprobar y ver la posición en MT5.
- **SL en pips:** no se valida al aprobar (decisión 7).
- `.env`: `ORDEN_DESVIO_MAX_PIPS` y `ORDEN_EDAD_MAX_H`.

Commit: `feat: validaciones de precio y duplicado al aprobar la orden`.

## Fase 11 — Cierres manuales · HECHA (desplegada el 2026-12-24)

Hecho, con un cambio sobre lo de abajo:
- Se usa el `magic_match` que ya calcula el EA contra su `MagicNumber`, no el magic copiado al `.env`: el número
  vive en un solo sitio. `opening_magic` se guarda tal cual en el evento.
- Dos motivos, que pueden ir juntos: «apertura ajena» (`magic_match` false) y «cerrada a mano» (`exit_reason`
  `manual`: posición del EA cerrada desde el terminal). Sin `magic_match` informado no se presupone nada.
- El evento se escribe solo si el cierre se guarda de verdad; el reintento del EA (duplicado) no lo repite.
- Fuera de alcance: `exit_reason` `manual` es lo que pone el EA para todo lo que no es SL, TP ni experto (también
  un stop-out); y `Posicion` no trae el magic, así que una posición ajena abierta cuenta en la conciliación.

- `PeticionCierre` acepta `magic_match` y `opening_magic`.
- Un cierre manual (`opening_magic` distinto del magic del EA) se registra en `trade_outcomes` como cualquier otro
  (decisión 3).
- Queda marcado con el evento `cierre_manual` en `audit_log`, enlazado por `deal_ticket`, sin cambiar el esquema. La
  consulta para separarlos se anota en `docs/MIGRACION.md`.
- No cuenta como cierre ausente ni para la conciliación.

Commit: `feat: los cierres manuales quedan marcados`.

## Decisiones de Félix (2026-12-24)

1. Acceso al código de legacy: `U:\forex-ppo-llm`.
2. Hora de los cierres: la del bróker, como legacy.
3. Alertas: solo en el log.
4. Cierres manuales: se registran marcados.
5. Los 17 deslizamientos a 0 de V3 pasan a `NULL`.
6. «Misma dirección»: por compra y venta, como ahora. Queda declarado en `docs/MIGRACION.md`.
7. Panel web: de momento no se usa. Descartado y anotado.
8. SL en pips al aprobar: no se valida.

## Orden

1. Fases 0 y 1 del refactor.
2. Este plan, de la fase 2 a la 11.
3. Fases 2 a 6 del refactor.

El refactor no cambia el comportamiento y puede esperar; estas carencias pierden datos o protecciones cada día.
