# Plan de migración de legacy a V3 (`~/Public/forex`)

Al aprobarlo, el paso 0 crea el proyecto y guarda este documento en `~/Public/forex/docs/PLAN_MIGRACION_V3.md`.

## Objetivo
- Un ciclo simple: `EA → gatillo → filtros → riesgo → orden → base de datos`. Sin PPO, LLM, estrategias ni plugins de indicadores.
- El probador y la operativa ejecutan **la misma función de decisión**.
- V3 simplifica y permite medir; no aporta ventaja por sí mismo. Gatillos parecidos dieron entre −101 € y +24 € en 6000 velas H1.

## Decidido
- **V3 sustituye a legacy de una vez.** No arranca mientras legacy esté en uso y reutiliza sus tokens, IDs, URL, puertos, número mágico y base de datos.
- **MT5 no nota el cambio.** El EA v16.2 sigue igual, así que V3 responde en las mismas rutas y con los mismos campos.
- **Los 36 GB de `resultadosBT` se quedan en legacy** hasta terminar V3. Mientras tanto, V3 los lee desde allí con una ruta del `.env`; al final se mueven.
- **Un solo ATR**, el de Wilder, desde el primer día.
- **Todo parámetro va en `.env`.** Ningún valor a fuego en el código.
- **Optimizar umbrales es la etapa siguiente**, con V3 ya terminado.

## Menos es más
- Cada pieza de legacy debe responder antes de entrar: **¿se puede simplificar sin perder la funcionalidad?** Si la respuesta es sí, entra la versión simple. Si nadie la usa, no entra.
- La respuesta se anota en una línea por pieza en `docs/MIGRACION.md`: qué se trae, qué se quita y por qué.
- Los archivos de legacy son la referencia del comportamiento, no código para copiar. Los tests de igualdad demuestran que simplificar no ha cambiado el resultado.
- Una capa, un puerto o una clase solo existe si hoy tiene uso. Si basta una función, es una función.
- Simplificaciones ya previstas:
  - Un solo cálculo de lote, un solo gestor de riesgo y un solo ATR.
  - Un histórico M1 por par: H1, H4 y D1 se construyen a partir de él, en lugar de guardar un archivo por temporalidad.
  - Cinco grupos de filtros con la misma forma (dato, umbral, motivo) y una lista única de motivos de bloqueo.
  - Mercado lateral: hoy usa seis datos. En la fase 5 se mide cuáles cambian el resultado y se proponen para retirar los que no.
  - Cuatro rutas para el EA y ninguna más.

## Tareas tuyas: históricos de MT5
Con el mismo formato de exportación que los actuales, en `resultadosBT/bars` de legacy:
- [ ] **USDJPY M1**, desde 2011 o lo más antiguo que dé el bróker. Hoy solo hay H1, H4 y D1.
- [ ] **AUDNZD M1**, desde 2011 o lo más antiguo. No hay ningún archivo de este par.
- [ ] **EURCAD H1** y **EURNZD H1**, mismas fechas. Convierten a euros el resultado de GBPCAD y AUDNZD. EURCHF y EURJPY no hacen falta: se calculan con los pares que ya hay.
- Se necesitan para la fase 5. Las fases 0 a 4 avanzan sin ellos.
- EURUSD y USDCHF (M1 hasta el 2 de diciembre) y GBPCAD (M1 hasta el 16) ya sirven.

## Pendiente de ti
1. **Gatillo.** Propongo comprar si DI+ > DI− y vender si DI− > DI+, en cada sondeo sin posición abierta. El filtro de tendencia ya usa ese dato. No está medido solo: lo probado llevaba además MACD.
2. **Panel web.** Propongo dejarlo fuera y, si lo quieres, migrar después «Ahora», «Resultados» y «Decisiones».

## Parámetros en `.env`
- Incluye periodos (ATR, DI, RSI, EMA, SMA, MACD, Bollinger), umbrales de filtros y mercado lateral, horario, geometría del stop, riesgo, comisión, límites de cuenta, número de velas, tiempos de espera y reintentos.
- Lo propio de cada par va en su entrada de `PAIRS`: pip, spread, riesgo, tope de lote, rango de precio y símbolo de conversión a euros.
- Sin valores por defecto en el código: si falta un parámetro o no es válido, V3 no arranca y dice cuál.
- Un único módulo lee el `.env`. El dominio recibe los parámetros como argumentos y no conoce la configuración.
- Quedan en el código solo las constantes de las fórmulas (por ejemplo, el 100 de un porcentaje).
- Dos tests lo vigilan: uno busca números sueltos en el código y otro exige que `.env.example` contenga todos los parámetros, explicados.
- **Excepción:** el EA no puede leer el `.env`. Sus aseguramientos y su trailing siguen en los parámetros de MT5; el `.env` llevará los mismos valores para el probador, y hay que cambiarlos en ambos sitios.

## Lo aprendido en legacy, convertido en reglas
- **Dos cálculos del mismo dato** (dos ATR) → una sola función por indicador, y un test que impide duplicarla.
- **Probador distinto de la operativa** → una sola función de decisión para ambos.
- **Unidades mezcladas** (ATR relativo comparado con precio, pips fijos en JPY) → la unidad va en el nombre (`_pips`, `_precio`, `_eur`, `_atr`) y se prueba siempre con un par JPY.
- **Entrar al cierre de la vela que decide** → el probador entra siempre en la apertura siguiente.
- **Dato vacío que pasa inadvertido** (ADX H4 vacío en 954 de 954 ciclos) → si falta un dato, no se abre y queda registrado el motivo.
- **Código sin consumidor y caminos duplicados** → nada se migra sin alguien que lo use; una sola implementación, sin interruptores entre la vieja y la nueva.
- **Archivos enormes** (`signals.py`, 2873 líneas) → cada caso de uso en su archivo.
- **Cambios activados sin medir** → todo cambio de regla pasa antes por el probador.
- **Hora del bróker y UTC mezcladas** → un único módulo de conversión y desfase detectado, nunca fijo.

## Qué es valioso y se migra
Es la lista de funciones que se conservan; cada una pasa antes por la pregunta de «Menos es más».
- **Banco de pruebas:** `ops/simulador_operaciones.py` y la carga de CSV e informe de `ops/probar_estrategia.py`.
- **Filtros:** `entry_filters.py` (horario, spread, tendencia, agotamiento, RSI), `entry_gate.py` y `detect_lateral`.
- **Matemática de los filtros:** `wilder.py` y lo necesario de `market_features.py`, como funciones internas y no como plugins.
- **Riesgo por operación:** `sl_geometry.py`, `spread_buffer.py`, `expected_close_eur.py`, `pip_size.py`, `trade_setup.py` y `compute_position_size.py`.
- **Riesgo de la cuenta:** `risk_guardian.py` y su estado: pérdida diaria, caída máxima, posiciones totales, misma dirección y riesgo agregado.
- **Órdenes y cierres:** idempotencia, validaciones, firma y registro de `order_manager.py` y `order_validator.py`; cierre con comisión.
- **Infraestructura:** cliente de MT5, reloj del bróker, conexión a Postgres y curva de equity.
- **EA v16.2**, copiado sin cambios.
- **Bloqueo por noticias y por sesión:** también impiden abrir. Los revisaré en la fase 2 y migraré lo que no dependa del LLM.
- **Tests** de cada pieza migrada, como punto de partida del TDD.

## Qué no se migra
- `fastapi/ml`, reentreno, walk-forward, registro, copia y cambio de modelos, y `drift_monitor`.
- LLM: `qwen_*`, adaptadores, prompts, votos, `memory_client`, `llm_replay` y titulares para el prompt.
- Plugins de indicadores y estrategias, `direction_composer`, quórum, `strategist.py` y la entrada con retroceso.
- `signals.py`: se escribe de nuevo.
- Duplicados: `trade_contract.evaluate_trade` y dos de los tres gestores de riesgo.
- Tablas de modelos, reentreno e `trade_insights`: V3 no las usa, pero no se borran.

## Arquitectura
- `src/domain`: gatillo, filtros, geometría del stop, lote y límites de cuenta. Funciones puras.
- `src/application`: `DecidirEntrada`, `AprobarOrden`, `RegistrarCierre` y `ProbarGatillo`. Los puertos son mercado, repositorio y reloj.
- `src/infrastructure`: configuración, MT5 por HTTP, Postgres, CSV y API FastAPI.
- `mql5/`, `ops/`, `tests/` y `docs/` en la raíz. Un test impide que el dominio importe infraestructura.

## Migración escalonada (tests primero, una rama por fase)
0. **Proyecto:** git, estructura, `CLAUDE.md` con tus normas y las reglas aprendidas, y este plan → verificar: tests de arquitectura en verde.
1. **Configuración y datos:** módulo de parámetros, `.env.example` y lector de los CSV en su sitio actual → verificar: si falta un parámetro, no arranca; las velas H1 y H4 construidas desde M1 coinciden con las exportadas de MT5. Si no coinciden, se usan las exportadas.
2. **Filtros:** indicadores únicos, filtros y mercado lateral → verificar: mismos bloqueos que legacy vela a vela; cada diferencia debe venir del ATR único y queda contada.
3. **Riesgo:** stop, objetivo, lote y límites de cuenta → verificar: con el mismo ATR de entrada, mismos SL, TP, lote y rechazo que legacy.
4. **Probador:** simulador y decisión común → verificar: con las mismas órdenes grabadas de legacy da los mismos euros (339 operaciones y +24,3 € en EURUSD; 326 y −100,8 € en USDCHF). Se comprueba también que simula todas las salidas del EA, incluidos trailing y breakeven.
5. **Gatillo:** implementarlo y medirlo con y sin filtros, por par y por mitades → verificar: menos de 5 minutos por prueba. **Aquí paramos y decides si sigue adelante.**
6. **Base de datos:** repositorios sobre las tablas actuales, sin cambiar el esquema → verificar: tests contra una base temporal vacía, nunca contra la real.
7. **API:** las cuatro rutas que llama el EA (decisión, informe de decisión, aprobación y cierre) → verificar: peticiones reales grabadas de legacy reciben respuestas con los mismos campos y tipos.
8. **Ensayo del relevo:** ciclo completo con MT5 simulado y copia de la base → verificar: abrir, aprobar, cerrar y registrar, incluido el cierre de una operación que abrió legacy.
9. **Relevo:** copia de seguridad, parar el FastAPI de legacy y arrancar V3 en su puerto, con el mercado cerrado → verificar: el EA recibe respuesta y el primer cierre llega a `trade_outcomes`. Vuelta atrás: parar V3 y arrancar legacy.
10. **Final:** mover `resultadosBT` a V3 y archivar legacy → verificar: el probador funciona con la ruta nueva.

## Etapa siguiente: optimizar umbrales
- Se cambian solo parámetros del `.env`, medidos con el probador.
- Se eligen con una parte del histórico y se aceptan solo si también mejoran en otra que no se usó para elegir. Así se evita ajustar al pasado.

## Riesgos
- **Sin convivencia no hay ensayo en vivo.** La primera prueba real es el relevo; por eso existen las fases 7 y 8 y la vuelta atrás.
- **El ATR único cambia stops, lotes y bloqueos** respecto a legacy. Los umbrales medidos en ATR se fijaron con los cálculos antiguos y se revisarán al optimizar.
- **Postgres pertenece hoy al Docker de legacy.** V3 usará el mismo volumen de datos; nunca se borra ni se ejecuta `down -v`.
- **Histórico mezclado:** las operaciones de V3 se distinguen por la fecha del relevo, que queda anotada en `docs`.
- **Secretos:** el `.env` de legacy se copia sin leer sus valores y no entra en git.
- **Datos incompletos:** hasta que exportes los históricos de la lista, USDJPY se mide con el peor caso y AUDNZD no se puede medir.

## Fuera de alcance
- Añadir pares, operar en real y cambiar el código de legacy.
