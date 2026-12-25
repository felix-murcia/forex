# Forex V3

[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![MetaTrader 5](https://img.shields.io/badge/MetaTrader-5-1F5FAD)](https://www.metatrader5.com/)
[![Plataforma: Windows](https://img.shields.io/badge/plataforma-Windows-0078D6?logo=windows&logoColor=white)](#requisitos)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](#tests)
[![Arquitectura hexagonal](https://img.shields.io/badge/arquitectura-hexagonal-6F42C1)](#estructura-del-proyecto)
[![Último commit](https://img.shields.io/github/last-commit/felix-murcia/forex)](https://github.com/felix-murcia/forex/commits/main)

Backend de decisión para un Expert Advisor (EA) de MetaTrader 5. El EA pregunta en cada consulta qué hacer con un par;
V3 lee el mercado y la cuenta, aplica los filtros y el riesgo, y responde **BUY**, **SELL** o **HOLD** con el lote, el
stop y el objetivo. El EA abre la orden, gestiona la salida (SL, TP, aseguramientos y trailing) y avisa del cierre.

Sustituye al proyecto anterior `forex-ppo-llm` (legacy), que queda como referencia de comportamiento: sin modelos PPO,
sin LLM y sin plugins de indicadores. Una sola función de decisión sirve a la operativa y al probador.

## Índice

- [Cómo funciona](#cómo-funciona)
- [La decisión](#la-decisión)
- [API del EA](#api-del-ea)
- [Tareas en segundo plano](#tareas-en-segundo-plano)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Puesta en marcha](#puesta-en-marcha)
- [Configuración](#configuración)
- [Probador](#probador)
- [Tests](#tests)
- [Normas de desarrollo](#normas-de-desarrollo)
- [Documentación](#documentación)

## Cómo funciona

```
 MetaTrader 5 (EA)                         V3 (FastAPI)                         Postgres
 ─────────────────                         ────────────                         ────────
 /api/v1/ai/predict  ───────────────────►  ciclo de decisión  ──── audita ────► audit_log
                     ◄─ BUY/SELL/HOLD ────  (mercado + cuenta de MT5)
 /v1/orders/prepare  ───────────────────►  aprobación de la orden ─ registra ─► orders
                     ◄─ aprobada o no ────
 abre la orden y gestiona SL, TP,
 aseguramientos y trailing
 /api/v1/ai/ea/decision ────────────────►  lo que hizo el EA ──── audita ────► audit_log
 /api/v1/ai/trade/filled ───────────────►  registro del cierre ── guarda ────► trade_outcomes
```

- V3 **nunca cierra** posiciones: solo decide aperturas. Las cierran el SL, el TP o la gestión del EA.
- V3 lee de MT5 velas, cuenta y posiciones, con la librería `MetaTrader5` en el mismo equipo (`MT5_PUENTE=directo`) o
  por HTTP (`MT5_PUENTE=http`).
- Todas las horas de mercado son las del reloj del bróker. El desfase con UTC se detecta en cada consulta; nunca se
  fija a mano.

## La decisión

Cada `/predict` recorre estos pasos (`src/application/ciclo.py`); el primero que bloquea da HOLD y su motivo queda
auditado:

1. **Rechazos previos:** par no configurado, deshabilitado o con una posición abierta.
2. **Noticias:** una noticia cercana de una de las divisas del par es HOLD. Si el calendario no responde, se opera sin
   él y se alerta.
3. **Ruptura H4** (solo en su ventana tras el cierre de ciertas velas H4): entrada en contra de la ruptura, con SL y TP
   fijos en ATR. Si no abre, sigue la entrada de siempre.
4. **Sentido:** el DI dominante, con la vela en formación. Sin dirección, HOLD.
5. **Filtros de entrada**, en este orden: mercado lateral, separación de los DI, caída de esa separación dentro de la
   vela, ADX mínimo, horario del par, agotamiento frente a la EMA, recorrido a favor desde hace 24 h, RSI
   (sobrecompra y sobreventa) y bloqueo tras una pérdida del par.
6. **Límites de la cuenta:** pérdida diaria, caída desde el máximo, cupos de posiciones (por par, total y por
   dirección) y riesgo agregado.
7. **Riesgo de la operación:** SL y TP en los soportes y resistencias más cercanos (nunca inventados), TP de al menos
   `RATIO_TP_SL_MIN` veces el SL, spread frente al SL, lote por riesgo y ganancia mínima que pague la comisión.

El probador usa la misma función (`src/application/decision.py`) con las mismas velas: lo que se mide es lo que opera.

## API del EA

Todas las rutas del EA exigen la cabecera `X-Internal-Token` con el valor de `INTERNAL_TOKEN`.

| Ruta | Método | Qué hace |
|---|---|---|
| `/api/v1/ai/predict` | POST | Decide BUY, SELL o HOLD para un par y responde lote, SL, TP y motivos. |
| `/v1/orders/prepare` | POST | Aprueba o rechaza la orden que va a abrir el EA: forma, precio frente al del ciclo, órdenes duplicadas y límites de la cuenta. |
| `/api/v1/ai/ea/decision` | POST | Audita lo que hizo el EA; si no pudo colocar la orden aprobada, la marca como rechazada. |
| `/api/v1/ai/trade/filled` | POST | Registra el cierre en `trade_outcomes`; un cierre incoherente no se guarda y genera una alerta crítica. |
| `/salud` | GET | Sin token. 200 si la base, MT5, el reloj del bróker y el ciclo responden; 503 y cuál falla si no. |

La documentación interactiva de FastAPI está en `/docs`.

## Tareas en segundo plano

| Tarea | Cada | Qué hace |
|---|---|---|
| Conciliación | `CONCILIACION_CADA_MIN` | Una orden `pending` sin posición en MT5 es un cierre que no ha llegado: se audita y se alerta una sola vez, también tras reiniciar. |
| Silencio del EA | `SILENCIO_CADA_MIN` | Con el mercado abierto, demasiado tiempo sin `/predict` es una alerta. |
| Equity | `EQUITY_FOTO_CADA_MIN` | Foto de la cuenta y, al cambiar el día del bróker, la línea del día anterior en el registro diario (JSONL). |

Las alertas van al log de V3 (logger `alertas`), con límite de repetición.

## Estructura del proyecto

Arquitectura hexagonal: el dominio no importa ni aplicación ni infraestructura (`tests/test_arquitectura.py` lo
comprueba).

```
src/
├── domain/            reglas puras, sin E/S: indicadores, lectura, sentido, filtros, lateral, ruptura,
│                      niveles, riesgo, cuenta, salidas del EA, simulador, bloqueo tras pérdida, reloj
├── application/       casos de uso y puertos: ciclo, decisión, órdenes, probador, conciliación,
│                      noticias, silencio, reloj, registro diario, alertas
└── infrastructure/    adaptadores
    ├── api/           FastAPI: rutas del EA, /salud y arranque (raíz de composición)
    ├── cli/           probador por línea de órdenes
    ├── config/        lectura del .env, validación de cada campo y montaje de la configuración
    ├── mt5_directo.py, mt5_http.py      puentes con MetaTrader 5
    ├── repositorio_postgres.py          persistencia
    └── calendario_ff.py, velas_csv.py, registro*.py, alertas_log.py, tareas.py
tests/                 tests de cada módulo, paridad operativa/probador y reglas de código
db/schema.sql          tablas: orders, audit_log, risk_account_state, broker_clock_state, trade_outcomes,
                       equity_snapshots
mql5/                  el EA (AI_Quant_Terminal.mq5)
docs/                  planes y registro de la migración
```

## Puesta en marcha

### Requisitos

- Python 3.12.
- Windows con el terminal MetaTrader 5 abierto y la cuenta conectada, si se usa `MT5_PUENTE=directo`: la librería
  `MetaTrader5` solo existe en Windows.
- Postgres con el esquema de `db/schema.sql`.

### Instalación

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env      # y rellenar los valores reales
```

El `.env` lleva secretos (`INTERNAL_TOKEN`, `DATABASE_URL`): no se sube al repositorio (está en `.gitignore`).

### Arranque

```powershell
.venv\Scripts\python -m src.infrastructure.api.arranque .env
```

Escucha en `API_HOST:API_PORT` y tarda unos 20 s en estar listo. En el EA, la URL debe ser `http://127.0.0.1:<puerto>`
(MT5 no acepta `localhost`) y debe estar en Herramientas → Opciones → Asesores Expertos → URL permitidas.

En producción corre como la tarea programada `forex-v3`, que lo relanza si cae:

| Qué | Comando |
|---|---|
| Arrancar | `Start-ScheduledTask -TaskName forex-v3` |
| Parar | `Stop-ScheduledTask -TaskName forex-v3` |
| Estado | `(Get-ScheduledTask forex-v3).State` |
| Log en vivo | `Get-Content "$env:LOCALAPPDATA\forex-v3\v3.log" -Wait -Tail 20` |
| Salud | `Invoke-WebRequest http://127.0.0.1:8090/salud` |

No debe haber dos instancias contra la misma base: duplicarían órdenes.

## Configuración

Todo parámetro está en el `.env`, sin valores por defecto en el código: si falta uno o no es válido, V3 no arranca y
dice cuál. `.env.example` documenta cada variable con un comentario y las agrupa en bloques:

1. Conexiones: API del EA, base de datos y MT5
2. Pares y temporalidad de operar (`PAIRS` incluye el horario de cada par)
3. Indicadores
4. Filtros de entrada
5. Entrada en contra de la ruptura H4
6. Riesgo de cada operación: SL, TP, niveles y lote
7. Límites de la cuenta
8. Salidas del EA: aseguramientos y trailing
9. Órdenes, cierres y conciliación
10. Noticias
11. Vigilancia: reloj del bróker, silencio del EA, horario del mercado, salud y alertas
12. Registros: log, fotos de equity y registro diario
13. Probador (la operativa no los usa)

Un cambio en el `.env` se aplica al reiniciar el servicio.

## Probador

Simula la misma decisión sobre velas exportadas de MT5: decide cada `--cada-min` minutos con la vela en formación
hecha con M1, entra al precio de apertura de ese momento (la compra paga el spread) y sale con el SL, el TP y los
aseguramientos del EA:

```powershell
.venv\Scripts\python -m src.infrastructure.cli.probar EURUSD --desde 2025-01-01 --hasta 2025-04-01 --cada-min 5 [.env]
```

- Lee de `HISTORICOS_DIR` un único archivo `{PAR}_{MARCO}_*.csv` por par y temporalidad (separador tabulador, hora del
  bróker): las velas de `TEMPORALIDAD`, las M1 del par y las M1 del cruce que da el cambio a EUR.
- Usa el spread fijo de `PROBADOR_SPREADS_PIPS`, el equity de `PROBADOR_EQUITY_EUR` y parte el periodo en
  `PROBADOR_TRAMOS` tramos.
- Imprime en JSON el resumen (operaciones, ganadoras, total, peor caída, factor de beneficio, por lado), los tramos y
  los datos que faltaron. Un dato que falta nunca se rellena: ese punto no abre y se cuenta.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

- Los tests de Postgres se saltan si no hay `TEST_DATABASE_URL`. **Vacían las tablas** (`TRUNCATE`): esa variable debe
  apuntar siempre a una base desechable, nunca a la real.
- Además de los tests de cada módulo, hay tests de reglas de código: límites de complejidad, líneas y argumentos por
  función (`test_complejidad.py`), sin números sueltos en `src/` (`test_sin_numeros_sueltos.py`) y fronteras de la
  arquitectura (`test_arquitectura.py`).
- Los tests de paridad comprueban que el ciclo en vivo y el probador toman la misma decisión con los mismos datos.

## Normas de desarrollo

Las normas completas están en [`CLAUDE.md`](CLAUDE.md). Las principales:

- TDD: primero el test, verlo fallar y luego el código. Cambios quirúrgicos.
- Hexagonal, SOLID y poca complejidad ciclomática.
- La unidad va en el nombre (`_pips`, `_precio`, `_eur`, `_atr`) y se prueba también con un par JPY.
- Un dato que falta no se rellena: no se abre y se registra el motivo. Sin `except Exception`.
- Todo cambio de una regla se mide antes con el probador.
- Cada cierre debe quedar en `trade_outcomes`.

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/PLAN_MIGRACION_V3.md`](docs/PLAN_MIGRACION_V3.md) | Plan vigente de la migración desde legacy. |
| [`docs/MIGRACION.md`](docs/MIGRACION.md) | Registro de lo migrado, las decisiones, las mediciones y cada despliegue. |
| [`docs/MIGRACION_WINDOWS.md`](docs/MIGRACION_WINDOWS.md) | Paso de V3 al equipo Windows donde corre MT5 y lo aprendido con las tareas programadas. |
| [`docs/PLAN_REFACTOR_CLEAN_CODE.md`](docs/PLAN_REFACTOR_CLEAN_CODE.md) | Refactor por fases (hecho). |
| [`docs/PLAN_FUNCIONALIDADES_PENDIENTES.md`](docs/PLAN_FUNCIONALIDADES_PENDIENTES.md) | Funcionalidades de legacy que faltaban en V3. |
| `docs/PLAN_*.md` (resto) | Planes anteriores de mejoras y estrategias, como historial. |
