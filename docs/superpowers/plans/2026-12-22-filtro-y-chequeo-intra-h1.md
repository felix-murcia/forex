# Filtro de apertura y chequeo dentro de la vela H1 — plan de implementación

> **Para agentes:** sub-skill obligatoria: superpowers:executing-plans (decidido: ejecución en la propia sesión, sin agentes). Los pasos usan casillas (`- [ ]`).

**Objetivo:** cerrar los puntos de la revisión del filtro y llevar el sistema a «operar en H1 comprobando dentro de la vela», con operativa y probador haciendo exactamente lo mismo.

**Arquitectura:** primero se limpia el filtro sin cambiar su comportamiento (fase 1). Después la operativa se iguala con el probador: una señal H1 solo se puede abrir justo tras el cierre de su vela (fase 2). Luego V3 recibe su propio script del probador, el simulador aprende a decidir cada X minutos con la vela H1 en formación (reconstruida desde M1) y se miden tres variantes (fase 3). La ganadora sustituye a la actual en la operativa, sin interruptor (fase 4).

**Tecnologías:** Python 3.12, pandas/numpy, pytest. Tests: `$env:PYTHONPATH="."; .venv\Scripts\python.exe -m pytest -q tests`.

**Origen:** revisión del filtro y conversación del 2026-12-22 (puntos 1–4 y opciones A/B/C, decisiones validadas por Félix). Reglas en `CLAUDE.md`.

## Restricciones globales
- Todo parámetro nuevo va en `.env` y `.env.example`, sin valor por defecto en el código; si falta, no arranca y dice cuál (`src/infrastructure/config.py`, diccionario `CAMPOS`). El `.env` no se lee ni se edita: Félix añade los valores.
- Una sola función de decisión para operativa y probador (`src/application/decision.py::decidir`).
- Unidad en el nombre: `_min`, `_pips`, `_atr`, `_precio`, `_eur`.
- Un dato que falta bloquea y se nombra; sin `except Exception` ni valores heurísticos.
- Sin interruptores entre implementación vieja y nueva: la variante elegida en la fase 3 sustituye a la anterior.
- Todo cambio de regla se mide antes con el probador. Probar también con un par JPY.
- TDD: test en rojo, código, test en verde. Pruebas de 5 minutos como máximo.
- **Git:** cada fase en su propia rama salida de `master`: `fase-0-comprobaciones`, `fase-1-limpieza-filtro`, `fase-2-ventana-entrada`, `fase-3-medicion-intra-h1`, `fase-4-variante-elegida`. Un commit por tarea con la suite completa en verde (hoy: 182 pasadas, 12 saltadas). Al acabar la fase, Félix la revisa y decide la fusión en `master`; la siguiente rama sale del `master` ya fusionado. Mensajes de commit terminados en `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Fuera de git: `.env`, `.venv/`, `resultadosBT/` (35,8 GB de CSV) y `ops/` (scripts de legacy, solo referencia local; no funcionan con V3).

## Datos (estado el 2026-12-22)
- `resultadosBT/bars/`: un único CSV M1 por par para EURUSD (2011–2026), GBPCAD y USDCHF, y H1 de EURUSD, GBPCAD, USDCHF, USDJPY y XAUUSD. Los otros dos M1 de EURUSD están en `resultadosBT/apartados/`.
- **USDJPY M1: lo exporta Félix** antes de la tarea 9. Sin él, la tarea 9 no se ejecuta.
- `HISTORICOS_DIR` del `.env` debe apuntar a `resultadosBT/bars` (lo comprueba la tarea 0).

## Foco de revisión
1. **Vela en formación sin M1 suficientes** (hueco de datos, fin de semana): la vela parcial no se inventa; ese punto se salta y se cuenta. Test en la tarea 7.
2. **Reloj del bróker en el minuto exacto del cierre**: la ventana de entrada incluye el instante del cierre y excluye su final. Test en la tarea 4.
3. **Par JPY** (pip 0,01) en la vela parcial y en el simulador por puntos: mismos resultados en pips. Test en la tarea 6.
4. **Varias decisiones dentro de la misma hora** en el simulador: una sola posición a la vez; tras un cierre se puede volver a entrar en un punto posterior, nunca en el mismo. Test en la tarea 6.
5. **El EA consulta cada par aproximadamente cada 5 minutos** (rotación observada en `audit_log`). Con `VENTANA_ENTRADA_MIN` menor que ese intervalo, un par podría no tener ninguna consulta dentro de la ventana. Lo cubre el paso 5 de la tarea 4.

---

## Fase 0 — Comprobaciones (rama `fase-0-comprobaciones`)

### Tarea 0: confirmar los valores reales
- [ ] **Paso 1:** cargar la config con el código del proyecto e imprimir solo `periodo_wilder`, `ema_periodo`, `velas_h1`, `velas_h4` y `historicos_dir`, sin secretos (mismo patrón que las sondas del 2026-12-22). Esperado: 14, 20, 500, 200 y una ruta que termina en `resultadosBT\bars`.
- [ ] **Paso 2:** si coinciden, el **punto 3 de la revisión queda cerrado sin cambios** (con 500 velas H1 y 200 H4, la semilla de EMA y Wilder pesa menos de 1e-5; además, la tarea 5 da al probador la misma ventana de `VELAS_H1` que a la operativa). Anotarlo en `docs/MIGRACION.md`. Si no coinciden, parar y avisar a Félix.
- [ ] **Paso 3:** commit `docs: cierra la revisión del calentamiento de indicadores`.

---

## Fase 1 — Limpieza del filtro (rama `fase-1-limpieza-filtro`)

### Tarea 1: quitar la comprobación «contra tendencia», que nunca salta
`decision.py:56` pasa `direccion` dos veces, así que `tendencia == direccion` siempre y `filtros.py:46-47` es código muerto. El gatillo ya es DI+/DI-.

**Archivos:** `src/domain/filtros.py`, `src/application/decision.py:56` y `tests/test_filtros.py`.

**Interfaces:**
- Produce: `motivos_bloqueo(direccion: int, hora_broker: int, spread_pips: Optional[float], extension_atr: Optional[float], rsi: Optional[float], rsi_previo: Optional[float], lateral: Optional[bool], p: ParametrosFiltros) -> list[str]`.

- [ ] **Paso 1:** en `tests/test_filtros.py`, quitar `tendencia` del ayudante `motivos()` y de todas sus llamadas, borrar `test_contra_la_tendencia_en_compra_y_en_venta` y añadir:
```python
def test_motivos_bloqueo_no_acepta_tendencia():
    import inspect
    assert "tendencia" not in inspect.signature(motivos_bloqueo).parameters
```
- [ ] **Paso 2:** ejecutar `tests/test_filtros.py`. Esperado: falla.
- [ ] **Paso 3:** quitar el parámetro y la rama de `filtros.py`, y el segundo `direccion` de la llamada en `decision.py`.
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde, con `test_decision.py` y `test_ciclo.py` sin cambios de resultado.
- [ ] **Paso 5:** commit `refactor: quita la comprobación de tendencia que nunca bloqueaba`.

### Tarea 2: textos de motivo del RSI que no confundan
**Archivos:** `src/domain/filtros.py:57-61` y `tests/test_filtros.py`.

- [ ] **Paso 1:** cambiar los tests de rango para exigir el texto exacto:
```python
def test_rsi_compra_solo_entre_40_y_50_incluidos():
    assert motivos(direccion=1, rsi=0.50) == [] and motivos(direccion=1, rsi=0.40) == []
    assert motivos(direccion=1, rsi=0.51)[0] == "RSI 0.51 por encima del rango 0.4–0.5 para compra"
    assert motivos(direccion=1, rsi=0.39)[0] == "RSI 0.39 por debajo del rango 0.4–0.5 para compra"
```
Lo mismo para venta, con «para venta» y el rango 0.5–0.6.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** formato `f"RSI {rsi:.2f} por encima del rango {minimo}–{maximo} para {'compra' if direccion == 1 else 'venta'}"`, y su equivalente «por debajo».
- [ ] **Paso 4:** buscar con Grep «sobrecompra» y «sobreventa» en `src/` y `tests/`; ejecutar la suite completa. Esperado: sin apariciones y verde.
- [ ] **Paso 5:** commit `fix: motivos de RSI fuera de rango sin términos engañosos`.

### Tarea 3: RSI sin movimiento → dato que falta, no 0,5
**Archivos:** `src/domain/indicadores.py:50-58` y `tests/test_indicadores.py`.

- [ ] **Paso 1:** test (sustituye a cualquiera que exija 0,5):
```python
def test_rsi_sin_movimiento_es_nan():
    assert np.isnan(rsi(pd.Series([1.1] * 30), 14)[-1])
```
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** `out=np.full(len(total), np.nan)` y borrar `sin_movimiento`.
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde. Anotar en `docs/MIGRACION.md` que es un cambio de regla sin efecto medible (14 velas H1 idénticas no se dan con datos reales).
- [ ] **Paso 5:** commit `fix: el RSI sin movimiento es un dato que falta`.

---

## Fase 2 — Opción A: la operativa hace lo que mide el probador (rama `fase-2-ventana-entrada`)

### Tarea 4: una señal H1 solo se abre dentro de una ventana tras el cierre de su vela
Hoy la misma señal de la vela cerrada puede abrir en cualquier minuto (el USDJPY del 2026-12-22 abrió a las :22) o volver a abrir tras un TP dentro de la misma hora. El probador entra en la apertura de la vela siguiente. No hace falta medirlo antes: iguala la operativa con lo que el probador ya mide.

**Archivos:** `src/application/ciclo.py` (`ParametrosCiclo`, `ciclo`), `src/infrastructure/config.py` (`CAMPOS`, `Config`, `parametros_ciclo`), `.env.example`, `tests/test_ciclo.py`, `tests/test_config.py` y `tests/falsos.py` (`VELAS`).

**Interfaces:**
- Produce: `ParametrosCiclo(velas_h1: int, velas_h4: int, ventana_entrada_min: int)`; variable `.env` `VENTANA_ENTRADA_MIN` (int, obligatoria).
- Produce: `dentro_de_ventana(ultima_cerrada: pd.Timestamp, ahora: pd.Timestamp, ventana_min: int) -> bool` en `ciclo.py`: cierto si `ultima_cerrada + 1 h <= ahora < ultima_cerrada + 1 h + ventana_min`.

- [ ] **Paso 1:** tests en `tests/test_ciclo.py`:
```python
def test_ventana_incluye_el_cierre_y_excluye_su_final():
    t = pd.Timestamp("2026-12-22 15:00")
    assert dentro_de_ventana(t, t + pd.Timedelta("60min"), 5)
    assert dentro_de_ventana(t, t + pd.Timedelta("64min59s"), 5)
    assert not dentro_de_ventana(t, t + pd.Timedelta("65min"), 5)

def test_fuera_de_ventana_no_abre_y_lo_dice():
    n, _ = primera_compra()
    tarde = pedir(n, hora_ts=ahora_tras(n) + 30 * 60)
    r = correr(RepoFalso(), PuenteFalso(ONDAS[:n]), tarde)
    assert r.decision == "HOLD" and r.motivos == ["fuera de ventana de entrada: 30 min tras el cierre (máx. 5)"]
```
(Comprobar en `falsos.py` que `ahora_tras(n)` cae justo en el cierre de la vela `n`; `VELAS` pasa a llevar `ventana_entrada_min=5`.) En `tests/test_config.py`: sin `VENTANA_ENTRADA_MIN`, `cargar` falla nombrándola.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** implementar. En `ciclo`, justo después de `_cerradas` para H1 y antes del gatillo: si está fuera de la ventana, `hold(f"fuera de ventana de entrada: {minutos} min tras el cierre (máx. {ventana})")`, con `minutos` entero por truncado. En `.env.example`: `VENTANA_ENTRADA_MIN=` con el comentario «minutos tras el cierre H1 en que se puede abrir; ≥ intervalo real del EA por par».
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde.
- [ ] **Paso 5:** consultar en `audit_log` (solo lectura) el intervalo real entre ciclos `ai_predict_cycle` de un mismo par en las últimas 24 h y proponer a Félix el valor de `VENTANA_ENTRADA_MIN`.
- [ ] **Paso 6:** commit `feat: una señal H1 solo se abre en la ventana tras su cierre`.
- [ ] **Paso 7 (tras fusionar en `master` y con Félix habiendo añadido la variable a su `.env`):** reiniciar la tarea `forex-v3` y verificar en el log que aparecen motivos «fuera de ventana» en los ciclos tardíos y que los ciclos dentro de la ventana siguen decidiendo.

---

## Fase 3 — Medir B y C frente a A (rama `fase-3-medicion-intra-h1`)

### Tarea 5: script del probador de V3
Los scripts de `ops/` son de legacy (importan módulos que V3 no tiene). V3 necesita su adaptador que lea CSV, construya `Mercado` con la misma ventana que la operativa y llame a `probar`.

**Archivos:** crear `src/infrastructure/cli/__init__.py`, `src/infrastructure/cli/probar.py` y `tests/test_cli_probar.py`. Modificar `src/infrastructure/config.py` (`_pares`, `EntradaPar`, `CAMPOS`), `.env.example` y `tests/test_config.py`.

**Interfaces:**
- Produce: campo `spread_prueba_pips: float` (obligatorio, positivo) en cada entrada de `PAIRS` y en `EntradaPar`; el probador usa el spread de su par. `PROBADOR_EQUITY_EUR` (float) en `CAMPOS`.
- Produce: `decidir_en_historico(h1: pd.DataFrame, adx_h4: pd.Series, cambio_eur: pd.Series, cfg: Config, simbolo: str) -> Callable[[int, float], Optional[Orden]]`. Para la vela `i` usa `h1.iloc[i - velas_h1 + 1 : i + 1]` (la misma ventana que la operativa), `hora_broker` = hora de la vela `i + 1`, el spread de prueba, `precio` = apertura recibida (más el spread si compra), `divisa_por_eur` = `cambio_eur` en la vela `i`, y `EstadoCuenta(equity, equity, equity, 0, 0, 0, 0.0)`. Si `decidir` devuelve operación, pasa por `a_orden` con `cfg.salida`.
- Produce: `main(argv: list[str]) -> int` con los argumentos `simbolo`, `--desde AAAA-MM-DD` y `--hasta AAAA-MM-DD`, todos obligatorios (son la pregunta que se hace, no parámetros del sistema). Imprime `resumen` y `tramos` en JSON. Se ejecuta con `python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01`.

- [ ] **Paso 1:** tests:
  - `test_spread_prueba_obligatorio_en_pairs`: una entrada de `PAIRS` sin `spread_prueba_pips` hace que `cargar` falle nombrando el campo.
  - `test_decidir_en_historico_usa_la_ventana_de_la_operativa`: con H1 sintéticas (`falsos.ONDAS`), la decisión para la vela `i` es igual a la de `decidir` construida a mano con las últimas `velas_h1` velas.
  - `test_sin_tipo_eur_en_la_vela_no_abre_y_se_cuenta`: si falta `cambio_eur` en la vela `i`, la función devuelve `None` y suma 1 al contador `sin_dato["tipo_eur"]` del cierre (atributo `sin_dato: Counter` de la función devuelta), que `main` imprime con el resumen. El dato nunca se rellena.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** implementar. `calentamiento` = `velas_h1`. `adx_h4` con `adx_h4_por_barra`; `cambio_eur` = cierre H1 de `simbolo_eur` alineado al índice. Si el par cotiza en EUR, no se busca ningún tipo: comprobar cómo lo resuelve hoy `valor_pip_eur`.
- [ ] **Paso 4:** ejecutar la suite completa, incluido `test_arquitectura.py`. Esperado: verde.
- [ ] **Paso 5:** Félix añade a su `.env` `spread_prueba_pips` en cada par y `PROBADOR_EQUITY_EUR`. Ejecutar EURUSD de 2025-01-01 a 2025-04-01 y anotar en `docs/MIGRACION.md` la cifra base de la variante A. Esperado: termina en menos de 5 minutos; si no, acortar el rango y anotarlo.
- [ ] **Paso 6:** commit `feat: script del probador de V3 con la misma ventana que la operativa`.

### Tarea 6: el simulador decide en «puntos de decisión»
**Archivos:** `src/domain/simulador.py`, `src/application/probador.py` y `tests/test_simulador.py`.

**Interfaces:**
- Produce: `Punto(t_decision: float, t_entrada: float, precio_apertura: float, i_h1: int)` (dataclass congelada); `precio_apertura` es el bid en `t_entrada`.
- Produce: `puntos_h1(h1: dict, calentamiento: int) -> list[Punto]`: un punto por vela cerrada `i`, con entrada en la apertura de `i + 1`.
- Produce: `simular_puntos(puntos: list[Punto], h1: dict, fino: Optional[dict], decidir: Callable[[Punto], Optional[Orden]], *, pip, spread_pips, comision_lote, tolerancia_pips) -> list[dict]`. Las operaciones llevan además `"t_decision"`.
- `simular(...)` mantiene su firma y pasa a ser `simular_puntos(puntos_h1(h1, calentamiento), h1, fino, lambda p: decidir(p.i_h1, p.precio_apertura), ...)`.

- [ ] **Paso 1:** tests:
  - `test_simular_y_simular_puntos_h1_dan_lo_mismo`: con los datos de los tests actuales, mismas operaciones campo a campo (salvo `t_decision`).
  - `test_puntos_dentro_de_la_hora_entran_en_su_minuto`: puntos a :00, :15 y :30 de la vela 1 con M1, y orden solo en el de :15. La operación abre en ese `t_entrada`, con entrada = `precio_apertura` + spread (compra).
  - `test_una_sola_posicion_y_sin_reentrar_en_el_mismo_punto`.
  - `test_par_jpy_en_pips`: el caso anterior con `pip=0.01` y precios en torno a 160; los pips coinciden con el caso EURUSD escalado.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** mover el bucle de `simular` a `simular_puntos`. La resolución con `fino` arranca en `t_entrada`; `libre_desde` impide decidir en puntos con `t_decision < t_cierre`.
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde; `test_probador.py` y la cifra base de la tarea 5 sin cambios (repetir la ejecución).
- [ ] **Paso 5:** commit `refactor: el simulador decide en puntos de decisión`.

### Tarea 7: vela H1 en formación a partir de M1
**Archivos:** crear `src/domain/vela_parcial.py` y `tests/test_vela_parcial.py`.

**Interfaces:**
- Produce: `con_vela_en_formacion(h1: pd.DataFrame, m1: pd.DataFrame, t: pd.Timestamp) -> Optional[pd.DataFrame]`: las H1 cerradas antes de `t` más una vela con índice en el inicio de la hora de `t`, con `high` y `low` = máximo y mínimo de las M1 de esa hora con índice `< t`, y `close` = cierre de la última. Devuelve `None` si no hay M1 en `[inicio_hora, t)`; con `t` en el minuto :00 devuelve solo las cerradas.
- Produce: `puntos_intra(h1: dict, m1: dict, cada_min: int, calentamiento: int) -> tuple[list[Punto], int]`: un punto en cada múltiplo de `cada_min` dentro de cada hora (incluido :00), con entrada en la apertura de la M1 de ese minuto, más el número de puntos saltados por falta de M1.

- [ ] **Paso 1:** tests:
  - `test_vela_parcial_toma_max_min_y_ultimo_cierre`: M1 de 15:00 a 15:19 y `t=15:20`.
  - `test_en_el_minuto_cero_no_hay_vela_parcial`: A queda como caso particular de B.
  - `test_sin_m1_en_la_hora_devuelve_none`.
  - `test_puntos_intra_cuenta_los_saltados`: un hueco de 30 min sin M1.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** implementar con pandas, sin bucles por minuto en `con_vela_en_formacion`.
- [ ] **Paso 4:** ejecutar la suite completa, incluido `test_arquitectura.py` (módulo de dominio). Esperado: verde.
- [ ] **Paso 5:** commit `feat: vela H1 en formación a partir de M1`.

### Tarea 8: la variante C separa velas estables y precio actual en la decisión
B no requiere cambiar `decidir`: basta con pasarle como `h1` la salida de `con_vela_en_formacion`. C usa velas cerradas para el gatillo y el lateral, y la vela en formación para RSI, ATR y extensión.

**Archivos:** `src/application/decision.py`, `src/application/ciclo.py:126`, `src/infrastructure/cli/probar.py`, `tests/test_decision.py` y `tests/test_cli_probar.py`.

**Interfaces:**
- Produce: `Mercado` con un campo nuevo, obligatorio, `h1_actual: pd.DataFrame`. `decidir` usa `m.h1` para el gatillo y `es_lateral`, y `m.h1_actual` para `atr`, `ema`, `rsi` y el último cierre. En A y B se pasa el mismo DataFrame en los dos campos: no hay interruptor, la variante la decide qué datos se entregan.

- [ ] **Paso 1:** tests:
  - `test_con_h1_actual_igual_a_h1_la_decision_no_cambia`: para las `n` de `test_decision.py:57`, misma decisión que antes del cambio (fijar el resultado antes de tocar el código).
  - `test_rsi_y_extension_salen_de_h1_actual`: una `h1_actual` cuya última vela saca el RSI del rango produce ese motivo, y el gatillo da la misma dirección.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** implementar; en `ciclo.py` y en `decidir_en_historico`, `h1_actual=h1`.
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde, con la cifra base de la tarea 5 sin cambios.
- [ ] **Paso 5:** commit `feat: la decisión distingue velas cerradas y vela actual`.

### Tarea 9: medición A vs B vs C
Requiere el CSV M1 de USDJPY en `resultadosBT/bars/`.

**Archivos:** `src/infrastructure/cli/probar.py`, `tests/test_cli_probar.py` y `docs/MIGRACION.md`.

- [ ] **Paso 1:** test `test_variante_a_por_puntos_igual_que_probador_h1`: el script con `--variante A` da el mismo `resumen` que la cifra base. Añadir los argumentos obligatorios `--variante {A,B,C}` y `--cada-min` (obligatorio en B y C). Son argumentos del experimento, no parámetros de la operativa. Construcción del `Mercado` por punto: en A, `h1` y `h1_actual` cerradas; en B, las dos con `con_vela_en_formacion`; en C, `h1` cerrada y `h1_actual` en formación. `hora_broker` = hora de `t_decision`.
- [ ] **Paso 2:** ejecutar el test (falla), implementar y repetir (verde). Ejecutar la suite completa.
- [ ] **Paso 3:** medir EURUSD, GBPCAD y USDJPY con `cada_min` = 5 y 15, en el mismo rango de fechas y con el mismo spread por variante. Cada ejecución debe durar menos de 5 minutos: acortar el rango si hace falta (B y C hacen 12 veces más decisiones que A con 5 min).
- [ ] **Paso 4:** anotar en `docs/MIGRACION.md` una tabla por par: variante, `cada_min`, número de operaciones, ganadoras, total en €, media en €, peor caída, puntos saltados y resultado por tramos. Comparar también la estabilidad entre tramos, no solo el total.
- [ ] **Paso 5:** commit `feat: medición de variantes de chequeo dentro de la vela H1`. Presentar los resultados a Félix y **esperar su decisión**.

---

## Fase 4 — La variante elegida en la operativa (rama `fase-4-variante-elegida`, solo tras la tarea 9)

### Tarea 10: operativa con la variante ganadora, sustituyendo a A
- **Si gana A:** no hay cambios de código; se anota en `docs/MIGRACION.md` y se cierra el plan.
- **Si gana B o C:** en `ciclo.py` se deja de recortar la vela en formación para `h1_actual` (C) o para ambos campos (B); MT5 ya la entrega con su high, low y close actuales. Se quita la ventana de la tarea 4 y `VENTANA_ENTRADA_MIN`, y se añade `CHEQUEO_MIN` (el `cada_min` medido). El EA tiene que consultar cada par con ese intervalo; su código no está en `mql5/` (vacío), así que hay que coordinarlo con Félix.

**Archivos:** `src/application/ciclo.py`, `src/infrastructure/config.py`, `.env.example`, `tests/test_ciclo.py` y `tests/test_config.py`.

- [ ] **Paso 1:** sustituir `test_la_vela_en_curso_no_cuenta` (`test_ciclo.py:47`) por `test_la_vela_en_curso_cuenta_en_h1_actual`, sustituir los tests de ventana por `CHEQUEO_MIN` obligatorio en `cargar`, y ajustar el script del probador para que su `cada_min` salga de `CHEQUEO_MIN`.
- [ ] **Paso 2:** ejecutar. Esperado: falla.
- [ ] **Paso 3:** implementar sin dejar el camino antiguo.
- [ ] **Paso 4:** ejecutar la suite completa. Esperado: verde.
- [ ] **Paso 5:** commit `feat: la operativa decide con la vela H1 en formación`. Tras la fusión, Félix actualiza su `.env` y el EA, se reinicia `forex-v3` y se verifica un ciclo en el log y en `audit_log`.
