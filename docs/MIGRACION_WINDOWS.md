# Migración de V3 al equipo Windows (donde corre MT5)

Documento de relevo entre sesiones (2026-12-22). Una sesión nueva de Claude en Windows no ve la conversación anterior: todo lo necesario está aquí. Rama de trabajo: `mt5-directo`.

## Objetivo
Ejecutar V3 en el mismo Windows que el terminal MT5, sin el puente HTTP intermediario, y dejar de tener la infraestructura repartida. V3 solo lee de MT5 (velas, cuenta, posiciones); las órdenes las abre el EA.

## Estado de partida (Linux)
- V3 corre como servicio systemd de usuario `forex-v3` (puerto 8090) desde la rama `cambio-rsi-recorrido`; el EA de MT5 le pregunta cada 5 minutos. Legacy (`trading-fastapi`, Docker) está parado y es la vuelta atrás.
- Postgres `trading-postgres` (Docker, Linux) guarda `orders`, `trade_outcomes`, `audit_log`, estado de riesgo. La base pesa unos 73 MB.
- Consumo medido de V3: 106 MB de memoria y 0,6 % de CPU; Postgres 24 MB. No hay modelos ni GPU.
- Filtro de RSI activo: compra con RSI entre 0,40 y 0,55 y subiendo; venta entre 0,45 y 0,60 y bajando (`RSI_MIN_COMPRA`, `RSI_MAX_COMPRA`, `RSI_MIN_VENTA`, `RSI_MAX_VENTA`).

## Lo que ya está hecho (rama `mt5-directo`, probado solo con MT5 simulado)
- `src/infrastructure/mt5_directo.py`: `PuenteMt5Directo(mt5)` con `velas`, `cuenta` y `posiciones`, misma interfaz que `PuenteMt5Http`. Los resultados `None` o vacíos lanzan `RuntimeError` con `last_error()`; sin valores de respaldo.
- `MT5_PUENTE=http|directo` en `.env` (obligatoria) y `crear_puente(cfg)` en `src/infrastructure/api/arranque.py`; con `directo` hace `initialize()` y, si falla, no arranca.
- Suite: 182 pasadas, 12 saltadas (las saltadas necesitan Postgres).

## Comprobado en Windows (2026-12-22)
1. `import MetaTrader5` e `initialize()` funcionan con el terminal abierto y la cuenta conectada.
2. `positions_get()` sin posiciones devuelve una tupla vacía `()` con `last_error()` = `(1, 'Success')` (probado con `symbol='USDCHF'`, no sin filtro). El adaptador no necesita cambios.
3. Las horas de las velas son la hora del bróker en bruto (+2 h respecto a UTC ese día), igual que el puente HTTP.
4. El EA funciona contra V3 en Windows, pero **`localhost` no funciona en MT5: usar `http://127.0.0.1:8090`** y añadir esa misma cadena exacta a Herramientas → Opciones → Asesores Expertos → URL permitidas para WebRequest. Sin ello, el EA registra `HTTP -1`.
5. Ciclo completo desde Windows: `predict`, `orders/prepare` y `ea/decision` con 200, filas nuevas en `audit_log` y un cierre real (USDJPY, fila 82) llegado a `trade_outcomes` desde la cola de reintentos del EA.

## Pasos en Windows
1. Copiar el proyecto sin `.venv`, sin `__pycache__`. El `.env` contiene secretos: copiarlo por un medio controlado y no subirlo a ningún repositorio.
2. `py -3.12 -m venv .venv`, activar, `pip install -r requirements.txt MetaTrader5`. Si `MetaTrader5` no instala, mirar primero la versión de Python.
3. `python -m pytest -q tests` (esperado: 182 pasadas, 12 saltadas).
4. Script de solo lectura contra MT5 real (velas H1 de EURUSD, `cuenta()`, `posiciones()`), sin arrancar el servicio.
5. En `.env`: `MT5_PUENTE=directo`, `DATABASE_URL`, `HISTORICOS_DIR`.
6. Base de datos: apuntar a la de Linux por red, o restaurar el volcado (`pg_restore`) en un Postgres de Windows. No borrar ni recrear el volumen de Linux.
7. Servicio en Windows: tarea programada al iniciar o NSSM, con reinicio automático.
8. Corte: parar `forex-v3` en Linux (`systemctl --user stop forex-v3`), arrancar en Windows y cambiar la URL del EA a `localhost:8090`.

## Estado final
- **Hecho el corte.** V3 corre en Windows con `MT5_PUENTE=directo`; el servicio `forex-v3` de Linux está parado (mantenerlo así: dos instancias duplican órdenes).
- **Base de datos:** se queda en Linux y V3 se conecta por Tailscale (`DATABASE_URL` con la IP de Tailscale del servidor, puerto 5435). Si el servidor Linux se apaga, V3 no puede registrar órdenes. El puerto 5435 estaba abierto a toda la LAN; desde el 2026-12-22 el `docker-compose` de Linux lo publica solo en la IP de Tailscale del servidor (`ports: "<IP de Tailscale del servidor>:5435:5432"`; `ss -ltn` muestra únicamente `<IP de Tailscale del servidor>:5435`). Riesgo que queda: tras reiniciar el servidor, Docker debe arrancar después de Tailscale (si no, el contenedor no puede enlazar esa IP y V3 se queda sin base; se arregla con `After=tailscaled.service` en un drop-in de `docker.service`). No probado con un reinicio del servidor. Los demás servicios del compose usan la red interna `trading-net`, no el puerto publicado.
- **Operativa (desde el 2026-12-23):** decide en cada consulta del EA con la vela en formación, sin ventana de entrada, en `TEMPORALIDAD=H1` (el ADX del lateral sale de H4; con H4 saldría de D1). Requiere `TEMPORALIDAD` y `VELAS_D1` en `.env`; `VENTANA_ENTRADA_MIN` ya no existe.
- **Tarea programada `forex-v3`:** ejecuta `.venv\Scripts\pythonw.exe -c "<redirige stdout/stderr a %LOCALAPPDATA%\forex-v3\v3.log y lanza src.infrastructure.api.arranque>"` desde la carpeta del proyecto. Sin ventana ni `cmd` intermedio. Disparador: una vez, repetido **cada minuto** (vigilante); con `MultipleInstances=IgnoreNew`, si V3 vive se ignora y si cayó se relanza.
- **Tarea `mt5-inicio`:** abre `terminal64.exe` al iniciar sesión. Registrada, **no probada** tras un reinicio. No usar `Stop-ScheduledTask mt5-inicio` con posiciones abiertas: cierra el terminal.
- **Comandos:** arrancar `Start-ScheduledTask -TaskName forex-v3`; parar `Stop-ScheduledTask -TaskName forex-v3`; estado `(Get-ScheduledTask forex-v3).State`; log `Get-Content "$env:LOCALAPPDATA\forex-v3\v3.log" -Wait -Tail 20`. Tarda ~20 s en estar listo (abre 10 conexiones a la base).

### Lo aprendido con las tareas programadas
- «Reiniciar si falla» de Task Scheduler **no relanzó** el proceso al matarlo (probado dos veces). Un disparador de inicio de sesión con repetición tampoco repite hasta que ocurre un evento de logon. Lo que funciona es el disparador temporal repetido cada minuto.
- `cmd.exe` como intermediario abre una ventana visible, y `Stop-ScheduledTask` deja huérfano a Python. Con `pythonw.exe` directo no hay ventana y la parada deja cero procesos (probado).
- Caída simulada matando el proceso servidor: relanzado en ~49 s, sin huérfanos ni duplicados; el EA vuelve a recibir 200.

## Límites que quedan
- **Reinicio completo del equipo: no probado.** Tras reiniciar, nada arranca hasta iniciar sesión (no hay inicio de sesión automático), y V3 necesita el terminal MT5, que a su vez necesita la sesión del usuario. Para recuperarse solo haría falta inicio de sesión automático en Windows (decisión pendiente: implica guardar la contraseña en el equipo).
- Un proceso colgado que no termina no se detecta (no hay comprobación de salud).
- `v3.log` no rota.

## Riesgos
- **Dos instancias a la vez** (Linux y Windows) contra la misma base pueden abrir órdenes duplicadas. La prueba en Windows es de solo lectura hasta el corte; en el corte se para primero una y luego se arranca la otra.
- La librería `MetaTrader5` solo existe en Windows; no se puede probar desde Linux.
- Vuelta atrás: `docker start trading-fastapi` en Linux (legacy) o volver a arrancar `forex-v3` en Linux.

## Reglas del proyecto que siguen vigentes
Todo parámetro en `.env` sin valores por defecto; sin `except Exception` ni respaldos silenciosos; primero las pruebas (rojo) y luego el código; no borrar el volumen de BBDD; no leer `config/ai-keys.env` ni mostrar secretos; arquitectura hexagonal (el dominio no importa infraestructura; `tests/test_arquitectura.py`); «Menos es más».

## Pendientes ajenos a la migración
- ~~Verificar que el primer cierre real de V3 llegue a `trade_outcomes`~~ (hecho el 2026-12-22: USDJPY, fila 82). Comprobado también que las paradas de prueba de las tareas no perdieron cierres: los 35 cierres con `magic=90001` de los últimos 10 días en MT5 están todos en `trade_outcomes` (cruce por `deal_ticket`, 2026-12-22). La base además tiene 2 cierres manuales (`magic=0`: tickets 11758911214 AUDNZD y 11763184091 GBPCAD) que V3 registró igualmente.
- Comprobar en MT5 que el trailing del EA mueve el SL de las posiciones abiertas por V3.
- Exportar CSV M1 de USDJPY y AUDNZD y H1 de EURCAD y EURNZD; retirar dos de los tres CSV M1 de EURUSD (el lector falla con varios).
- Mover los 36 GB de `resultadosBT` (fase 10).
