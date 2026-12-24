# Plan: refactor a arquitectura hexagonal, SOLID y Clean Code

Rama `refactor-clean-code`, un commit por fase. Fecha: 2026-12-24. Sigue a `docs/PLAN_RUPTURA_H4.md`.

**Estado:** pendiente de revisión por Félix.

## Punto de partida

Medición de `src/` (2026-12-24): no hay dependencias prohibidas entre capas, pero:

| Problema | Dónde |
|---|---|
| Cálculo y decisión mezclados | `lateral.es_lateral` (MACD, SMA y desplazamiento dentro); `decision.decidir` (extensión a la EMA, separación DI) |
| Filtros cerrados a extensión (OCP) | `filtros.motivos_bloqueo`: cadena fija de `if/elif`, 6 argumentos, CC 8 |
| Dominio en aplicación | `decision.sentido`; `ciclo._riesgo_posicion_eur`; ATR repetido en `probador._decidir` y `decidir_ruptura` |
| Demasiados argumentos | `preparar` 10, `preparar_atr` 10, `_con_dinero` 9, `DecisorHistorico.__init__` 10, `probar_puntos` 9, `_mercado` 8, `simular_puntos` 8, `estado_cuenta` 7, `crear_app` 7 |
| Complejidad alta | `simular_puntos` 13, `registrar_cierre` 12, `crear_app` 9, `ciclo` 8, `motivos_cuenta` 8 |
| Puerto demasiado ancho (ISP) | `puertos.Repositorio`: 13 métodos para tres casos de uso distintos |
| Una pieza con cuatro tareas (SRP) | `infrastructure/config.py` (312 líneas): lee, convierte, valida y monta todos los objetos |

## Reglas de todo el plan

- **Sin cambio de comportamiento.** En cada fase: la huella de `tests/test_decision.py::test_la_decision_no_cambia_con_una_sola_serie`
  sigue en `5269828eb0340c4f7748b4b974cda4ccba600513`, los tests de paridad ciclo/probador pasan, y los motivos de
  bloqueo salen con el mismo texto y en el mismo orden (lateral, separación DI, horario, agotamiento).
- **TDD.** Cada pieza nueva tiene su test antes que su código, y se ve fallar. Los tests existentes se adaptan a las
  firmas nuevas sin cambiar lo que comprueban.
- **Límites medidos por un test.** Fase 1 añade `tests/test_complejidad.py`: en `src/`, cada función con
  complejidad ciclomática ≤ 6, ≤ 25 líneas y ≤ 5 argumentos (sin contar `self`). Lo que hoy no cumple va en una lista
  de excepciones del propio test, con la fase que la quita; cada fase vacía su parte y, al final, la lista queda vacía.
- Sin cambios en el `.env`, en el EA ni en el esquema de la base de datos. Sin dependencias nuevas.
- Composición con `Protocol` y `dataclass(frozen=True)`; sin herencia.

## Fase 1 — Filtros y lateral por composición · HECHA

**Indicadores** (`src/domain/indicadores.py`), una función por dato:
- `macd_histograma(cierre, rapida, lenta, senal) -> np.ndarray` (en precio).
- `media_simple(valores, periodo, fin) -> Optional[float]`: la media de los `periodo` valores que acaban antes de
  `fin`. Hecho así y no como serie `sma`: la lectura solo necesita dos valores, y la cuenta es la misma de antes
  (la huella de decisiones no cambia).

**Lectura** (`src/domain/lectura.py`, nuevo): la foto de indicadores, calculada una sola vez por decisión.
- `ParametrosLectura(periodo_wilder, ema_periodo, macd_rapida, macd_lenta, macd_senal, sma_periodo, ventana_horas)`.
- `Lectura`: `cierre`, `atr`, `mas_di`, `menos_di`, `ema`, `macd_hist`, `sma`, `sma_referencia`, `cierre_referencia`
  (los dos últimos, los de hace `ventana_horas`). Cada campo es `float` o `None` si falta el dato.
- `leer(velas, p) -> Lectura`.

**Filtros** (`src/domain/filtros.py`): una pieza por filtro, misma interfaz.
- `Contexto(lectura, direccion, hora_broker, precio)`.
- `Filtro` (Protocol): `motivo(c: Contexto) -> Optional[str]`. Devuelve el texto de hoy o `None` si deja pasar.
- `FiltroLateral(senales, senales_min)`, `FiltroSeparacionDI(minimo)`, `FiltroHorario(desde, hasta)`,
  `FiltroAgotamiento(max_atr)`. La extensión al precio de entrada (`extension_en_precio`) pasa a `FiltroAgotamiento`
  y la separación a `FiltroSeparacionDI`.
- `motivos_bloqueo(filtros, c) -> list[str]`: recorre la lista en orden.

**Señales del lateral** (`src/domain/lateral.py`): `Senal` (Protocol) `cumple(l: Lectura) -> Optional[bool]`.
- `SenalDesplazamiento(max_atr)`, `SenalMacdPlano(max_atr)`, `SenalSmaPlana(max_atr)`.
- `FiltroLateral` da «sin dato: lateral» si alguna señal no tiene dato, y «mercado lateral» si se cumplen
  `senales_min`.

**Montaje:** `Configuracion` cambia `filtros: ParametrosFiltros`, `lateral: ParametrosLateral`, `periodo_wilder` y
`ema_periodo` por `filtros: tuple[Filtro, ...]` y `lectura: ParametrosLectura`. En `Config`, `lectura` y `lateral`
(un `FiltroLateral` ya montado) sustituyen a `periodo_wilder`, `ema_periodo` y `ParametrosLateral`. `Config.pares_ciclo` arma la lista en el orden de hoy.
Se borran `ParametrosFiltros`, `ParametrosLateral` y `es_lateral`.

Tests nuevos: uno por indicador, uno por señal (con dato, sin dato y con un par JPY), uno por filtro, y el orden de
`motivos_bloqueo`. Más `tests/test_complejidad.py` con su lista de excepciones.

Commit: `refactor: filtros y senales del lateral por composicion`.

## Fase 2 — `decidir` solo orquesta · HECHA (desplegada el 2026-12-24)

Hecho como abajo, con estos detalles:
- `Decision` lleva `atr` como cuarto campo, sin valor por defecto; `None` cuando no hay lectura (ruptura sin H4).
- `probador._decidir` se parte en `_velas_en`, `_cambio_en` y `_orden`: sale de la lista de excepciones de
  complejidad y líneas.
- `direccion_di` se queda sin consumidor y se borra con sus dos tests: el sentido sale de los DI de la `Lectura`.
- `decidir_ruptura` toma el ATR de la `Lectura` de las H4 cerradas; un ATR H4 de 0 pasa a «sin dato: ATR H4»
  (antes solo el NaN), como en el resto de la decisión.
- Fuera de alcance: la regla de arriba nombra cuatro filtros en el orden de los motivos; hoy son siete (lateral,
  separación DI, caída de la separación, ADX, horario, agotamiento, RSI).

- `sentido` pasa a `src/domain/sentido.py` como `sentido(l: Lectura) -> int`, con la misma regla: signo de +DI − −DI.
- `Mercado` lleva también la `Lectura`. El ciclo y el probador la calculan una sola vez, porque la necesitan antes
  para el sentido y para elegir ask o bid. Las velas siguen, para los niveles de `preparar`.
- `decidir(m, c)`: `sentido`, `motivos_bloqueo`, `motivos_cuenta` y `preparar`; no calcula nada.
- `Decision` lleva el `atr` de la lectura. `probador._decidir` lo usa en vez de recalcularlo; `decidir_ruptura` lo
  toma de una `Lectura` de las H4 cerradas.
- `ciclo._riesgo_posicion_eur` pasa al dominio como `cuenta.riesgo_posicion_eur(p: Posicion, par, cambio, respaldo_eur)`.
  `Posicion` se mueve de `puertos.py` al dominio (`src/domain/cuenta.py`). El ciclo solo trae el cambio.

Commit: `refactor: decidir solo orquesta; calculos al dominio`.

## Fase 3 — Objetos de parámetros · HECHA (desplegada el 2026-12-24)

Hecho como abajo, con estos cambios para cumplir el límite de 5 argumentos (las firmas de abajo pasan de 5):
- `Distancias(sl_pips, tp_pips)`: `preparar_atr(par, p, e, k, d)` y `_con_dinero(par, p, e, k, d)`.
- `nivel_mas_cercano(n: Niveles, hacia_arriba, precio, b: Busqueda)`, con `Busqueda(banda, lado, ventana)`.
- `probar_puntos(datos: DatosHistoricos, puntos, decidir, costes, *, tramos)`: el mismo `DatosHistoricos` que recibe
  el decisor (sin `m1`, peor caso dentro de cada vela).
- `a_orden(direccion, operacion, k: ContextoOrden)`.
- `cli.probar`: `Prueba(simbolo, desde, hasta, cada_min)`; `_datos` lee y `ejecutar` informa; `_validar` aparte.
- Comprobado: el probador de EURUSD del 2 al 9-11-2026 cada 60 min da un JSON idéntico byte a byte antes y después.

- **Riesgo:** `Entrada(direccion, precio, spread_pips)` y `Cuenta(equity, divisa_por_eur)`.
  - `preparar(par, p, e: Entrada, k: Cuenta, niveles: Niveles)`, con `Niveles(atr, alto, bajo)`.
  - `preparar_atr(par, p, e, k, sl_pips, tp_pips)`: los pips los calcula quien llama, con el ATR y los múltiplos.
  - `niveles.nivel_mas_cercano` recibe `Niveles` en vez de sus piezas.
  - `_con_dinero(par, p, e, k, sl_pips, tp_pips)`.
  - `Operacion` no cambia.
- **Simulador:** `Costes(pip, spread_pips, comision_lote, tolerancia_pips)`.
  - `simular_puntos(puntos, h1, fino, decidir, costes)`.
  - `probar_puntos(h1, m1, puntos, decidir, costes, tramos)`.
- **Probador:** `DecisorHistorico(datos: DatosHistoricos, conf, salida, prueba: ParametrosPrueba)`.
  - `DatosHistoricos(velas, m1, m1_eur)`.
  - `ParametrosPrueba(n_velas, temporalidad, spread_pips, equity_eur)`.
- **Probador:** `a_orden` recibe la `Operacion` y un objeto con `ppl_eur`, `salida`, `bloqueo_eur` y `atr_pips`.
- **CLI:** `cli.probar.ejecutar` recibe un objeto `Prueba` con sus argumentos y separa la lectura de datos del informe.
- **Puerto:** `Repositorio.registrar_orden(o: OrdenNueva)`, con `OrdenNueva(ciclo, simbolo, tipo, entrada, sl, tp,
  volumen)`. El adaptador de Postgres y `RepoFalso` se adaptan.

Commit: `refactor: objetos de parametros en riesgo, simulador, probador y repositorio`.

## Fase 4 — Ciclo dividido y puertos segregados · HECHA (desplegada el 2026-12-24)

Hecho como abajo, con estos detalles:
- `Ciclo(repo, puente, noticias, pares, p)`: las noticias también van al constructor. Una `_Consulta(id_ciclo, s,
  spread, ahora)` viaja entre los pasos (`_rechazo_previo`, `_ruptura`, `_di`, `_mercado`, `_responder`).
- `LectorCuenta(puente, pares)` con `estado(simbolo, direccion, EquityDia(actual, inicio_dia, maxima))` y `cambio`:
  lo comparten el ciclo y `ordenes._rechazo_de_cuenta`.
- `Ordenes` lleva todo lo de órdenes y cierres que ya existía (también confirmar, rechazar, cotizaciones, entradas
  vivas y órdenes abiertas). Cada caso de uso declara su combinación: `RepoCiclo` (auditoría + estado diario),
  `RepoAprobacion` y `RepoCierre`. `Repositorio` queda como la suma, para reloj, silencio, salud, registro diario y
  conciliación.
- `crear_app(casos: CasosEa, token, nuevo_ciclo)`; `CasosEa` también lleva el vigía del reloj y la decisión del EA.

- **`Ciclo`** (`src/application/ciclo.py`): un objeto con `repo`, `puente`, `pares` y `p` en el constructor y
  `async def __call__(id_ciclo, s)`. Métodos de una sola tarea:
  - `_rechazo_previo(s) -> Optional[str]`: par no configurado, deshabilitado o con posición abierta.
  - `_mercado(...)`: construye el mercado.
  - `_ruptura(...)` y `_di(...)`: deciden.
  - `_responder(...)`: audita y responde.
  - Así desaparecen los 6–8 argumentos repetidos.
- **`estado_cuenta`** pasa a método de `Ciclo`. `ordenes._rechazo_de_cuenta` lo usa con el mismo objeto, o con un
  `LectorCuenta(puente, pares)` compartido si así queda más simple.
- **`Repositorio` se parte en tres puertos** (Protocols):
  - `Auditoria`: `auditar`.
  - `EstadoDiario`: `leer_estado_cuenta` y `guardar_estado_cuenta`.
  - `Ordenes`: `registrar_orden`, `existe_orden_ciclo`, `volumen_orden`, `cerrar_orden` y `registrar_cierre`.
  - Cada caso de uso pide solo los que usa. El adaptador de Postgres los implementa todos.
- **`crear_app`** recibe los casos de uso ya montados (`Ciclo`, aprobar orden y registrar cierre) en vez de sus
  ingredientes.

Commit: `refactor: ciclo en pasos de una tarea y puertos segregados`.

## Fase 5 — Bajar la complejidad · HECHA (desplegada el 2026-12-24)

Hecho como abajo, con estos detalles:
- Simulador: `_resolver(barras, k, _Abierta(orden, entrada), costes)` con `_extremos` y `_parada_asegurada`;
  `_resolver_entrada(t_ap, abierta, h1, fino, costes)` (con `_en_fino`) y `_operacion(p, orden, h1, fino, costes)`;
  `_bloque` con `_media`, `_peor_caida` y `_factor_beneficio`.
- `registrar_cierre` no se tocó: ya no supera ningún límite (lo partió la fase 11 de funcionalidades).
- `motivos_cuenta`: una función por límite en `LIMITES_CUENTA`; `_rechazo_de_solicitud` con `_rechazo_de_par` y
  `_rechazo_de_forma`; `_con_dinero` con `_rechazo_de_spread`; `nivel_mas_cercano` con `_mas_cercano`;
  `puntos_intra` con `_m1_completa`.
- Comprobado: el probador de EURUSD y USDJPY (cada 60 min) y GBPCAD (cada 15) del 2 al 16-11-2026 da el mismo JSON
  byte a byte antes y después.

- **`simular_puntos`:** `_resolver_entrada(p, orden, h1, fino, costes) -> Resolucion` (M1 primero, H1 si no) y
  `_operacion(p, orden, resolucion, costes) -> dict`. El bucle solo decide, resuelve y anota.
- **`registrar_cierre`:** `validar_cierre(c) -> None` (lanza `ValueError` con el mismo texto) y `_comision_simulada`.
- **`crear_app`:** una función por grupo de rutas (`_rutas_ciclo` y `_rutas_ordenes`) y `a_cierre(q) -> Cierre`.
- **`motivos_cuenta`:** una pieza por límite, con el mismo patrón que los filtros de la fase 1.
- **También:** `simulador._bloque` y `_resolver`, `ordenes._rechazo_de_solicitud`, `riesgo._con_dinero`,
  `niveles.nivel_mas_cercano` y `vela_parcial.puntos_intra` bajan a complejidad 6 o menos, con funciones de una
  sola condición.

Commit: `refactor: menos complejidad en simulador, cierres, api y cuenta`.

## Fase 6 — Configuración separada y despliegue · HECHA (desplegada el 2026-12-24)

Hecho como abajo, con estos detalles:
- `leer_campos` pasa a pública: la usa `montaje`.
- `cargar` monta `_lectura`, `_lateral`, `_riesgo`, `_cuenta`, `_salida` y `_ruptura`; el resto de valores pasa tal
  cual con la tabla `DIRECTOS` (atributo de `Config` -> nombre en el `.env`).
- `_pares` valida cada fila con `_entrada_par`; `_horas` usa `_hora_valida`.
- Comprobado: la `Config` del `.env` real (y lo que deriva de ella) es idéntica antes y después (hash de su `repr`).
- `test_complejidad.EXCEPCIONES` queda vacía.

- **`src/infrastructure/config.py` pasa a ser el paquete `src/infrastructure/config/`:**
  - `entorno.py`: `leer_env`, `_leer_campos` y `ConfigError`.
  - `campos.py`: `CAMPOS`, `CAMPOS_PROBADOR` y los conversores con su validación (`_pares`, `_horas`, `_spreads`…).
    `_pares` y `_horas` bajan a complejidad 6 o menos.
  - `montaje.py`: `Config`, `cargar` y `cargar_probador`. `cargar` se parte en `_lateral(v)`, `_riesgo(v)`,
    `_cuenta(v)`, `_salida(v)` y `_ruptura(v)`. Es la raíz de composición: el único sitio que crea los filtros.
- Se cambian los imports en `src` y `tests`, sin reexportar lo viejo.
- **Cierre:** la lista de excepciones de `test_complejidad.py` queda vacía.
- **Despliegue:** fusionar en `master`, reiniciar `forex-v3`, comprobar `/docs` y `audit_log` (mismos motivos que
  antes) y anotar en `docs/MIGRACION.md`.

Commit: `refactor: configuracion separada en lectura, campos y montaje`.

## Fase 0 — Quitar lo que no debe usarse

- `simulador.simular` y `simulador.puntos_h1`: deciden solo al cierre de cada H1, el modelo de antes. El probador decide
  en cada minuto con `simular_puntos`. Sus tests pasan a usar `simular_puntos`.

Commit: `refactor: fuera simular y puntos_h1 (sin consumidor)`.

`confirmar_orden`, `ordenes_abiertas`, `leer_offset_reloj`, `guardar_offset_reloj` y `foto_equity` **sí deberían
usarse**: son la conciliación de órdenes, la hora del bróker que exige `CLAUDE.md` y la curva de equity que
`docs/PLAN_MIGRACION_V3.md` declaró que se migraba. Están en `docs/PLAN_FUNCIONALIDADES_PENDIENTES.md`, porque
cambian el comportamiento y este plan no lo cambia.

**Orden:** fases 0 y 1 de este plan, después `docs/PLAN_FUNCIONALIDADES_PENDIENTES.md` y después las fases 2 a 6.

## Fuera de alcance

El EA (`mql5/`), los tests de integración con Postgres (solo se adaptan a las firmas), y cualquier cambio de regla de
trading.
