# Decisión con la vela en formación (variante B), H1 o H4 — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que la operativa trabaje en una temporalidad amplia (H1 o H4, elegible en `.env`) y decida en cada consulta del EA (~cada 5 min por par) con la vela en formación, sin ventana de entrada; y que el probador simule exactamente eso.

**Architecture:** la vela en formación se usa para todo (gatillo DI+/DI−, lateral, niveles, ATR, EMA, RSI): es la variante B. La operativa la recibe de MT5 (`copy_rates_from_pos` incluye la vela actual); el probador la reconstruye con M1. El ADX del filtro lateral sale de la temporalidad superior, siempre de velas cerradas: H1→H4, H4→D1. Se quitan la ventana de 10 min, `Mercado.h1_actual` y las variantes A y C del probador.

**Tech Stack:** Python 3.12, pandas, numpy, pytest, FastAPI (sin cambios), MetaTrader5.

**Spec:** petición de Félix del 2026-12-23: «la gráfica en una temporalidad amplia como H1 (o H4) y que dentro de esa temporalidad se vaya chequeando la evolución de la vela por si hubiera alguna opción de entrada […] es el probador el que se tiene que adaptar al enfoque propuesto, no al revés». Decisiones: variante B; alternar H1/H4; en H4 el ADX del lateral sale de D1; quitar A y C del probador.

## Global Constraints

- Rama propia para este plan: `fase-5-vela-en-formacion` desde `master`. No se fusiona sin el visto bueno de Félix tras la medición (tarea 5).
- Todo parámetro en `.env`, sin valores por defecto; si falta uno, `ConfigError` que diga cuál.
- En `src/` solo se permiten los números {0, 1, 2, 100} (`tests/test_sin_numeros_sueltos.py`): las duraciones se escriben como `pd.Timedelta("1h")`, `pd.Timedelta("4h")`, `pd.Timedelta("1D")`.
- El dominio no importa infraestructura (`tests/test_arquitectura.py`).
- TDD: test rojo, verlo fallar, código, verde. Probar también con un par JPY donde el test toque precios.
- Un dato que falta no se rellena: no se abre y se registra/cuenta el motivo. Sin `except Exception`.
- No leer `.env`. Los cambios de `.env` los hace Félix.
- Pruebas de como máximo 5 minutos cada una.
- Tests: `$env:PYTHONPATH="."; .venv\Scripts\python.exe -m pytest -q tests`. Commits con `git commit -q -F <fichero>`, terminando en `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Hora del bróker en el probador: en un punto dentro de la vela debe ser la hora del punto (como `ahora.hour` en la operativa), no la de inicio de la vela; en H4 la diferencia es de hasta 3 h. Test en la tarea 4.
2. La última vela que entrega MT5 ya está cerrada (fin de semana, mercado parado): la operativa decide con las cerradas, sin error. Test en la tarea 3.
3. `cada_min` que no divide la duración de la vela (7 en H1, 7 en H4) → `ValueError`; 5 divide ambas. Test en la tarea 1.
4. En H4 con pocas velas D1, el ADX superior sale NaN → motivo «sin dato: lateral», sin excepción. Test en la tarea 3.
5. `TEMPORALIDAD` ausente o con un valor no admitido (p. ej. `M15`) → `ConfigError` que lo nombra. Test en la tarea 3.

---

### Task 1: Temporalidad y vela en formación de cualquier duración

**Files:**
- Create: `src/domain/temporalidad.py`
- Modify: `src/domain/vela_parcial.py`
- Test: `tests/test_temporalidad.py`, `tests/test_vela_parcial.py`

**Interfaces:**
- Produces:
  - `Temporalidad(nombre: str, duracion: pd.Timedelta, superior: str, duracion_superior: pd.Timedelta)` (dataclass congelada).
  - `TEMPORALIDADES: dict[str, Temporalidad]` = `{"H1": Temporalidad("H1", 1h, "H4", 4h), "H4": Temporalidad("H4", 4h, "D1", 1D)}`.
  - `con_vela_en_formacion(cerradas, m1, t, duracion: pd.Timedelta) -> Optional[pd.DataFrame]` (la vela en curso empieza en `t.floor(duracion)`).
  - `puntos_intra(velas: dict, m1: dict, cada_min: int, calentamiento: int) -> tuple[list[Punto], int]` (sin cambio de firma; el mensaje de error pasa a `"cada_min=7 no divide la vela"`).

- [ ] **Paso 1: tests rojos**
  - `test_temporalidades`: `TEMPORALIDADES["H1"].superior == "H4"`, `TEMPORALIDADES["H4"].superior == "D1"`, `TEMPORALIDADES["H4"].duracion == pd.Timedelta("4h")`, `TEMPORALIDADES["H4"].duracion_superior == pd.Timedelta("1D")`.
  - En `test_vela_parcial.py`, añadir `duracion=pd.Timedelta("1h")` a las llamadas existentes y crear:
    - `test_vela_h4_en_formacion_empieza_en_el_bloque_de_cuatro_horas`: cerradas H4 de 04:00 y 08:00; M1 desde 12:00; `t = 14:30` → última fila con índice `12:00`, `high` = máximo de las M1 de 12:00 a 14:29 y `close` = cierre de la M1 de 14:29.
    - `test_vela_h4_en_formacion_en_un_par_jpy`: lo mismo con precios 160.xx.
    - `test_puntos_intra_en_h4_cada_5_min`: H4 de 4 velas hechas con M1 completas, `cada_min=5`, `calentamiento=0` → `saltados == 0` y `len(puntos) == 3 * 48`.
    - `test_x_debe_dividir_la_vela` parametrizado con H1 y H4 y `cada_min=7` → `ValueError` con `"no divide la vela"`.
- [ ] **Paso 2:** ejecutar `tests\test_temporalidad.py tests\test_vela_parcial.py`; esperado: fallan por import y por el parámetro `duracion`.
- [ ] **Paso 3:** crear `temporalidad.py`; en `vela_parcial.py` sustituir `DURACION_H1` y `t.floor("h")` por el parámetro `duracion`; cambiar el texto del error.
- [ ] **Paso 4:** los mismos tests en verde y la suite completa sin nuevos fallos salvo los de `probador.py` que llaman a `con_vela_en_formacion` (se arreglan en la tarea 4; anotarlos).
- [ ] **Paso 5:** commit `feat: temporalidad H1/H4 y vela en formación de cualquier duración`.

### Task 2: Una sola serie de velas en la decisión

**Files:**
- Modify: `src/application/decision.py`
- Test: `tests/test_decision.py`

**Interfaces:**
- Produces: `Mercado(velas: pd.DataFrame, adx_superior: Optional[float], hora_broker: int, spread_pips: Optional[float], precio: float, divisa_por_eur: float, estado: EstadoCuenta)`. `velas` incluye la vela en formación si la hay y da gatillo, lateral, niveles, ATR, EMA y RSI. Desaparecen `h1`, `h1_actual` y `adx_h4`.

- [ ] **Paso 1:** en `test_decision.py`: el ayudante `mercado` construye `Mercado(velas=…, adx_superior=0.5, …)`; `test_con_h1_actual_igual_a_h1_la_decision_no_cambia` se renombra `test_la_decision_no_cambia_con_una_sola_serie` y conserva la huella `a48e30970f9848d882d865368438a70900ee3827`; se borra `test_rsi_y_extension_salen_de_la_vela_actual_y_el_gatillo_de_las_cerradas` (era la variante C) y se añade `test_la_vela_en_formacion_tambien_da_el_gatillo`: con la serie sin gatillo `[1.1, 1.1001]`… alargada a 60 velas planas más una última vela que sube 0,01, `decidir(...).direccion == 1`.
- [ ] **Paso 2:** ejecutar `tests\test_decision.py`; esperado: falla por los nombres de campo.
- [ ] **Paso 3:** cambiar `Mercado` y `decidir` (todo sale de `m.velas`; `es_lateral(m.velas, m.adx_superior, c.lateral)`).
- [ ] **Paso 4:** `tests\test_decision.py` en verde (huella intacta).
- [ ] **Paso 5:** commit `refactor: la decisión usa una sola serie de velas`.

### Task 3: Operativa sin ventana, con la vela en formación y temporalidad de `.env`

**Files:**
- Modify: `src/application/ciclo.py`, `src/infrastructure/config.py`, `.env.example`, `tests/falsos.py`
- Test: `tests/test_ciclo.py`, `tests/test_config.py`

**Interfaces:**
- Consumes: `Temporalidad`, `TEMPORALIDADES` (tarea 1); `Mercado` (tarea 2).
- Produces:
  - `ParametrosCiclo(temporalidad: Temporalidad, velas: int, velas_superior: int)`.
  - `.env`: `TEMPORALIDAD` (`H1` o `H4`, obligatoria), `VELAS_D1` (int, obligatoria); se quita `VENTANA_ENTRADA_MIN`. `VELAS_H1`, `VELAS_H4` se mantienen.
  - `Config.temporalidad: str`, `Config.velas_d1: int`; `Config.parametros_ciclo()` elige `velas` y `velas_superior` según la temporalidad: H1 → (`VELAS_H1`, `VELAS_H4`); H4 → (`VELAS_H4`, `VELAS_D1`).
  - `ciclo(...)`: pide `p.velas` velas de `temporalidad.nombre` y las usa tal cual (la última puede estar en formación); pide `p.velas_superior` de `temporalidad.superior` y se queda con las cerradas (`_cerradas` con `duracion_superior`). Se borran `dentro_de_ventana`, `DURACION_H1`, `DURACION_H4` y el motivo «fuera de ventana».
- `falsos.py`: `VELAS = ParametrosCiclo(TEMPORALIDADES["H1"], 500, 200)`; `PuenteFalso.velas` sirve `H1`, `H4` (resample `4h`) y `D1` (resample `1D`).

- [ ] **Paso 1: tests rojos en `test_ciclo.py`**
  - Borrar `test_ventana_incluye_el_cierre_y_excluye_su_final`, `test_fuera_de_ventana_no_abre_y_lo_dice`, `test_fuera_de_ventana_no_consulta_cuenta_ni_posiciones`.
  - `test_la_vela_en_curso_no_cuenta` pasa a `test_la_vela_en_formacion_cuenta`: con `n` de `primera_compra()`, el puente entrega `ONDAS[:n]` más una vela `n` en formación con cierre `ONDAS[n-1] + 0.5` → `r.decision == "HOLD"` y algún motivo empieza por `"agotamiento"`.
  - `test_decide_a_cualquier_minuto_de_la_vela`: la misma solicitud que da `BUY` en `primera_compra`, pero con `hora_ts` 40 min más tarde (con el puente sin cambios), sigue dando `BUY`.
  - `test_si_la_ultima_vela_ya_esta_cerrada_decide_con_las_cerradas` (Review Focus 2): `hora_ts` 3 h después de la última vela → misma decisión que en `primera_compra`, sin excepción.
  - `test_en_h4_decide_con_h4_y_el_adx_sale_de_d1`: `ParametrosCiclo(TEMPORALIDADES["H4"], 500, 200)`, puente con `np.repeat(ONDAS, 4)`; recorrer `n` hasta una respuesta distinta de «sin señal» → `("velas", "EURUSD", "H4")` y `("velas", "EURUSD", "D1")` en `puente.llamadas`.
  - `test_en_h4_sin_d1_suficientes_el_lateral_queda_sin_dato` (Review Focus 4): mismo escenario con `velas_superior=5` → `"sin dato: lateral"` en los motivos.
- [ ] **Paso 2: tests rojos en `test_config.py`**
  - Sustituir `test_la_ventana_de_entrada_es_obligatoria_y_llega_al_ciclo` por `test_la_temporalidad_es_obligatoria_y_llega_al_ciclo`: con `TEMPORALIDAD=H4`, `parametros_ciclo().temporalidad.nombre == "H4"` y `(velas, velas_superior) == (VELAS_H4, VELAS_D1)`; con `H1`, `(VELAS_H1, VELAS_H4)`.
  - `test_temporalidad_ausente_o_desconocida` (Review Focus 5), parametrizado con ausente y `M15` → `ConfigError` con `"TEMPORALIDAD"`.
  - `test_velas_d1_es_obligatoria` → sin `VELAS_D1`, `ConfigError` con `"VELAS_D1"`.
  - Quitar `VENTANA_ENTRADA_MIN` del entorno de prueba y comprobar que su presencia ya no es necesaria.
- [ ] **Paso 3:** ejecutar `tests\test_ciclo.py tests\test_config.py`; esperado: fallan.
- [ ] **Paso 4:** implementar en `ciclo.py` y `config.py` (el convertidor de `TEMPORALIDAD` rechaza lo que no esté en `TEMPORALIDADES` con un `ValueError` que liste `H1, H4`); `.env.example`: quitar `VENTANA_ENTRADA_MIN` (`TEMPORALIDAD=H1` y `VELAS_D1=200` ya se añadieron al crear la rama; hasta esta tarea `test_env_example_no_tiene_parametros_que_nadie_lee` falla por ellas). Actualizar el docstring del módulo `ciclo.py` («se decide con la vela en formación»).
- [ ] **Paso 5:** `tests\test_ciclo.py tests\test_config.py tests\test_decision.py` en verde.
- [ ] **Paso 6:** commit `feat: la operativa decide con la vela en formación en H1 o H4, sin ventana`.

### Task 4: El probador simula solo la variante B, en H1 o H4

**Files:**
- Modify: `src/application/probador.py`
- Test: `tests/test_probador.py`

**Interfaces:**
- Consumes: `Temporalidad` y `con_vela_en_formacion(..., duracion)` (tarea 1); `Mercado` (tarea 2).
- Produces:
  - `DecisorHistorico(velas, adx_superior: pd.Series, cambio_eur: pd.Series, conf, salida, *, n_velas: int, temporalidad: Temporalidad, spread_pips: float, equity_eur: float, m1: pd.DataFrame)` con `__call__(punto: Punto)` y `sin_dato` (`tipo_eur`, `vela_parcial`). Sin `variante`, sin `en_punto`.
  - Ventana de cada punto: cerradas hasta `punto.i_h1` más la vela en formación, recortado a las últimas `n_velas` filas (lo mismo que pide la operativa a MT5).
  - `hora_broker` = hora de `punto.t_decision`.
  - `adx_superior_por_barra(velas: pd.DataFrame, periodo_wilder: int, temporalidad: Temporalidad) -> pd.Series`: generaliza `adx_h4_por_barra` (resample a `duracion_superior`; una vela superior cuenta desde su cierre). Se borra `adx_h4_por_barra`.
  - `probar` (la envoltura de A) se borra; queda `probar_puntos`.

- [ ] **Paso 1: tests rojos**
  - Adaptar los tests de A y C: los que comparaban A con la operativa pasan a comparar `DecisorHistorico(...)(punto)` con `decidir` construido a mano con las últimas `n_velas` filas (cerradas + parcial) para un punto intra; borrar los de variante desconocida y los de C.
  - `test_la_hora_del_broker_es_la_del_punto` (Review Focus 1): en H4, un punto a las 14:30 de la vela de 12:00 decide con `hora_broker == 14` (filtro horario `hora_desde=14, hora_hasta=15` abre; con `13–14` el motivo es «fuera de horario: 14h…»).
  - `test_adx_superior_h1_es_el_de_h4_cerrada` y `test_adx_superior_h4_es_el_de_d1_cerrado`: reescribir `test_adx_h4_no_usa_la_h4_en_formacion` y `test_adx_h4_cuenta_la_h4_que_cierra_justo_con_la_vela` sobre la función nueva, y añadir el caso H4→D1 (la D1 cuenta desde las 00:00 del día siguiente).
  - `test_decisor_en_par_jpy`: un punto intra en USDJPY con precios 150.xx produce una orden con `sl_pips` entre 5 y 500.
- [ ] **Paso 2:** ejecutar `tests\test_probador.py`; esperado: fallan.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** `tests\test_probador.py tests\test_simulador.py tests\test_vela_parcial.py` en verde.
- [ ] **Paso 5:** commit `feat: el probador simula la decisión con la vela en formación en H1 o H4`.

### Task 5: CLI del probador sin variantes, y medición

**Files:**
- Modify: `src/infrastructure/cli/probar.py`, `docs/MIGRACION.md`
- Test: `tests/test_cli_probar.py`

**Interfaces:**
- Consumes: tareas 1, 3 y 4.
- Produces: `ejecutar(cfg, params, simbolo, desde, hasta, *, cada_min: int) -> dict` con claves `{"simbolo", "temporalidad", "cada_min", "puntos", "puntos_saltados", "resumen", "tramos", "sin_dato"}`. Uso: `python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2026-01-01 --cada-min 5 [ruta .env]`; la temporalidad sale de `TEMPORALIDAD` en el `.env` (la misma que la operativa). Lee `{par}_{temporalidad}` y `{par}_M1`; el tipo EUR sale de `{simbolo_eur}_H1` con `resample(duracion).last()` reindexado a las velas.

- [ ] **Paso 1: tests rojos**
  - Quitar `--variante` y los tests de variantes. `test_ejecuta_el_probador_con_la_ventana_de_la_operativa_y_devuelve_json` comprueba las claves nuevas y `r["temporalidad"] == "H1"`.
  - `test_en_h4_lee_las_velas_h4`: escenario con `TEMPORALIDAD=H4` y un CSV `EURUSD_H4` → corre y `r["temporalidad"] == "H4"`; sin ese CSV → `FileNotFoundError` que nombra `EURUSD_H4`.
  - `test_cada_min_es_obligatorio` → sin `--cada-min`, `main` sale con error de argparse.
- [ ] **Paso 2:** ejecutar `tests\test_cli_probar.py`; esperado: fallan.
- [ ] **Paso 3:** implementar; actualizar el docstring del módulo.
- [ ] **Paso 4:** suite completa en verde (esperado: 12 saltadas, las de Postgres).
- [ ] **Paso 5:** commit `feat: el probador sigue la temporalidad del .env y no tiene variantes`.
- [ ] **Paso 6: medir** (Félix pone antes `TEMPORALIDAD`, `VELAS_D1` en el `.env`; cada ejecución ≤ 5 min, en segundo plano si hace falta). Con `--cada-min 5`, EURUSD y USDJPY, años 2023, 2024 y 2025 por separado, primero con `TEMPORALIDAD=H1` y luego con `H4` (Félix cambia el valor entre tandas). Anotar en `docs/MIGRACION.md` una tabla por temporalidad: operaciones, € netos, peor caída, ganadoras, por año y par, y los `sin_dato`. Sin conclusiones de despliegue: las decide Félix.
- [ ] **Paso 7:** commit `docs: medición de la decisión con la vela en formación (H1 y H4)`.

### Task 6: Despliegue (solo con el visto bueno de Félix)

- [ ] **Paso 1:** Félix deja en el `.env` de producción `TEMPORALIDAD` (H1 o H4) y `VELAS_D1`, y quita `VENTANA_ENTRADA_MIN`. Sin las dos primeras el servicio no arranca.
- [ ] **Paso 2:** fusionar la rama en `master`, `Stop-ScheduledTask -TaskName forex-v3`, `Start-ScheduledTask -TaskName forex-v3`; `GET http://127.0.0.1:8090/docs` → 200 en ≤ 30 s.
- [ ] **Paso 3:** en `audit_log`, durante 15 min: ningún motivo «fuera de ventana» y ciclos con decisiones a minutos distintos de :00–:09.
- [ ] **Paso 4:** actualizar `docs/MIGRACION_WINDOWS.md` (temporalidad activa) y commit `docs: despliegue de la decisión con la vela en formación`.

## Tareas finales (tras la tarea 6)

Principio: la operativa nueva manda; el probador se alinea a ella. Ninguna de estas tareas cambia la operativa salvo la 9, y la 9 solo si la medición lo justifica y Félix lo aprueba.

### Task 7: Alinear la vela en formación del probador con la de MT5

Hoy la vela de MT5 incluye los ticks del minuto en curso y en el minuto :00 ya existe (recién abierta); la del probador solo lleva M1 completas y en :00 no existe.

**Files:** Modify `src/domain/vela_parcial.py`, `src/application/probador.py`. Test: `tests/test_vela_parcial.py`, `tests/test_probador.py`.

**Interfaces:** `con_vela_en_formacion(cerradas, m1, t, duracion, precio_t: float)`: añade a la vela en formación el precio conocido en `t` (la apertura de la M1 de `t`, que es el precio de entrada del punto): `high = max(high, precio_t)`, `low = min(low, precio_t)`, `close = precio_t`. En `t` igual al inicio de la vela devuelve una vela con `open = high = low = close = precio_t`, como la que entrega MT5. No usa nada posterior a `t`.

- [ ] **Paso 1:** tests rojos: `test_la_vela_en_formacion_incluye_el_precio_del_instante` (close = `precio_t`, high sube si `precio_t` supera el máximo de las M1); `test_en_el_inicio_de_la_vela_hay_una_vela_recien_abierta` (H1 y H4); `test_no_mira_el_futuro` (cambiar la M1 de `t` en `high/low/close` no altera el resultado; solo cuenta su `open`); variante JPY.
- [ ] **Paso 2:** verlos fallar; implementar; el decisor pasa `punto.precio_apertura`.
- [ ] **Paso 3:** suite en verde; repetir la medición de la tarea 5 para EURUSD 2025 en H1 y anotar la diferencia en `docs/MIGRACION.md`.
- [ ] **Paso 4:** commit `feat: la vela en formación del probador incluye el precio del instante, como MT5`.

### Task 8: Parámetros en horas o en velas cuando se opera en H4

`LATERAL_VENTANA_HORAS` (24 h = 6 velas H4), `EMA_PERIODO` (20), `PERIODO_WILDER` (14), los de Bollinger/MACD del lateral y `VENTANA_NIVELES` se aplican igual en H4, donde abarcan otro tiempo.

- [ ] **Paso 1:** con `TEMPORALIDAD=H4`, medir EURUSD y USDJPY 2023–2025 con los valores actuales (ya hecho en la tarea 5) y con una alternativa por parámetro que Félix elija (p. ej. `LATERAL_VENTANA_HORAS=96`), cambiando un parámetro cada vez en un `.env` de prueba (`ruta .env` del CLI).
- [ ] **Paso 2:** tabla en `docs/MIGRACION.md`. Si Félix decide valores distintos por temporalidad, se planifica aparte (implica parámetros por temporalidad en `.env`); si no, se cierra sin cambios.
- [ ] **Paso 3:** commit `docs: parámetros en H4 medidos`.

### Task 9: Reentrada dentro de la misma vela

Tras un cierre por TP o SL dentro de la vela, la misma señal puede reabrir en la consulta siguiente; operativa y probador hacen hoy lo mismo.

- [ ] **Paso 1:** contar en la medición de la tarea 5 (salida del probador, sin cambiar código de producción: script en el scratchpad) cuántas operaciones abren en la misma vela y par que otra ya cerrada, y su resultado en €.
- [ ] **Paso 2:** anotarlo en `docs/MIGRACION.md`. Si Félix decide limitarla a una operación por vela y par, se planifica como cambio de regla para operativa **y** probador a la vez, con test de cada lado; si no, se cierra sin cambios.
- [ ] **Paso 3:** commit `docs: reentrada en la misma vela medida`.

### Task 10: Comprobación de paridad probador–operativa

Cierre del plan: demostrar que, con las mismas velas, el probador decide lo mismo que la operativa.

**Files:** Test: `tests/test_paridad.py`.

- [ ] **Paso 1:** `test_misma_decision_que_el_ciclo`: con `PuenteFalso` (velas H1 en formación hechas a partir de M1 sintéticas) y el mismo instante, `ciclo(...)` y `DecisorHistorico(...)(punto)` dan la misma dirección, el mismo lote y los mismos `sl_pips`/`tp_pips`, en H1 y en H4, y con un par JPY.
- [ ] **Paso 2:** con MT5 real (solo lectura, script en el scratchpad): para 3 consultas recientes del EA registradas en `audit_log`, reconstruir la decisión con el probador sobre los CSV exportados y comparar con la decisión registrada. Anotar coincidencias y diferencias en `docs/MIGRACION.md`.
- [ ] **Paso 3:** commit `test: paridad entre probador y operativa`.
