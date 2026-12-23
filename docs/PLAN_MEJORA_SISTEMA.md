# Plan de acción para mejorar el sistema

Rama `plan-mejora-sistema`, un commit (o más) por fase. Fecha: 2026-12-23.

**Estado (2026-12-23):** fase 1 hecha; fase 2 parada por Félix (4 de 12 mediciones); fase 3 hecha con la variante C
sin medir (luego DI dominante > 0,20 en lugar del ADX subiendo); fase 4 omitida; fase 5 sustituida por la regla de
SL/TP en los niveles de Félix, sin medir; fase 6 hecha (desplegado el 2026-12-23). Detalle en `docs/MIGRACION.md`.

## Punto de partida

- Con las reglas anteriores a hoy, el probador (equity 1000 €, consulta cada 5 min) da pérdidas en H1 en los seis
  años-par medidos: EURUSD −53,8 / −302,0 / −221,7 € y USDJPY −181,3 / −227,5 / −178,4 € (2023 / 2024 / 2025).
- Las reglas de hoy (ADX mínimo estricto, lateral 4 de 6 con SMA200, RSI de legacy) están en producción **sin
  medir**: se decidieron con una decena de operaciones reales.
- El gatillo (DI+ frente a DI−) es un estado que se cumple la mitad del tiempo: el momento de entrada lo deciden
  los filtros, no una señal.
- Ganancias y pérdidas reales casi simétricas (±5 €) con 5 €/lote de comisión: hace falta acertar claramente más
  de la mitad de las veces.
- El probador ya no reproduce la operativa (ver fase 1).

## Normas de este plan

- Ninguna regla cambia en producción sin medirla antes con el probador (norma del proyecto).
- Las mediciones corren en segundo plano y no bloquean el trabajo.
- Elegir con 2023–2024 (dentro de muestra) y confirmar con 2025 (fuera de muestra). Ante un parámetro, elegir
  la zona estable, no el mejor valor aislado.
- **Criterio de aceptación** de un cambio: neto positivo dentro y fuera de muestra, en cada tramo, y en al menos
  3 de los 4 pares medibles. Félix puede endurecerlo.
- Pares medibles con los históricos actuales: EURUSD, USDCHF, USDJPY y GBPCAD. AUDNZD no tiene M1 ni H1 (ni
  EURNZD para el tipo EUR): queda fuera hasta que se exporten.

---

## Fase 1 — El probador hace exactamente lo mismo que la operativa

Objetivo: misma decisión, mismas entradas y mismas salidas que la operativa actual, simulando una consulta por
minuto como el EA, y cada ciclo simulado calculado lo más rápido posible.

1. **Una consulta por minuto.** El EA consulta en el primer tick de cada M1 (`PollTimeframe=M1`). El probador
   decide en cada minuto (`--cada-min 1`) con la vela en formación reconstruida con M1 y entra en la apertura de
   ese minuto. Ya está soportado; la fase lo convierte en el modo de medición.
2. **Velocidad del ciclo.** Hoy ~11 ms por decisión (≈ 50 min por año-par a 1 min). Objetivo: ≤ 1 ms por
   decisión (≈ 5 min por año-par). Sin cambiar ni una decisión: la huella de `test_la_decision_no_cambia_con_una_sola_serie`
   y `tests/test_paridad.py` deben seguir pasando. Puntos calientes medidos (perfil de una semana a 1 min):
   - `wilder` (bucle en Python): 12,6 s de 69.
   - `con_vela_en_formacion` (DataFrame y `concat` por punto): 12 s.
   - `es_lateral` (rolling y ewm de pandas): 15 s.
   - `swings`: 9 s.
   Cómo: numpy puro en la ruta caliente de las funciones únicas (las usan probador y operativa) y, en el
   probador, reutilizar entre los minutos de una misma vela lo que solo depende de las velas cerradas, sin
   duplicar ninguna regla. Si numpy no basta, proponer `numba` (dependencia nueva: requiere aprobación).
3. **Trailing como el EA.** El EA usa `iATR(Symbol(), PERIOD_CURRENT, 14)` con gráficos H1: distancia mínima =
   mayor de `TRAIL_MIN_PIPS` y 2 × ATR(14) de H1, no un ATR de M5 como dice `src/domain/salidas.py`. Y solo mueve
   el SL cuando el precio permite colocarlo (si lo asegurado supera 1R, el disparo llega más tarde). Nuevo
   parámetro `TRAIL_ATR_MULT=2` en `.env`; el periodo es `PERIODO_WILDER` (14, igual que `TrailingATRPeriod`).
4. **Tipo EUR de la vela en formación**, como la operativa (hoy el probador usa la última H1 cerrada).
5. **Paridad minuto a minuto.** Ampliar `tests/test_paridad.py` a puntos de cada minuto, en H1 y con USDJPY:
   ciclo de la operativa y probador dan la misma decisión, lote, SL y TP.
6. **Diferencias que quedan, documentadas** en `docs/MIGRACION.md`: spread fijo por par frente a spread real,
   latencia y deslizamiento, swap, y límites de cuenta por par frente a cuenta global (hoy no bloquean: 1 por par
   y 5 en total con 5 pares).

Commit: `feat: probador alineado con la operativa (consulta por minuto, trailing con ATR H1, tipo EUR)`.

## Fase 2 — Línea base: medir las reglas actuales

1. Medir en H1, una consulta por minuto, 2023, 2024 y 2025, los 4 pares medibles, en segundo plano (4 a la vez).
2. Métricas por año y tramo: operaciones, neto €, % de acierto, ganancia media, pérdida media, factor de
   beneficio y peor caída. Añadir al resumen del probador las que falten.
3. Contribución de cada filtro (ablación) cambiando solo valores del `.env` de la medición, sin tocar código:
   - ADX mínimo: `ADX_MIN=0`.
   - Lateral: `LATERAL_SENALES_MIN=7` (nunca lateral).
   - RSI: `RSI_MAX_COMPRA=1`, `RSI_MIN_VENTA=0`.
   - Agotamiento: `AGOTAMIENTO_MAX_ATR=100`.
4. Resultado en `docs/MIGRACION.md`: qué filtros suman, cuáles restan y cuánto pierde o gana el sistema actual.

Commit: `docs: linea base de las reglas actuales con el probador alineado`.

## Fase 3 — Gatillo por evento (si la línea base pierde)

Cambiar el gatillo, no añadir filtros. Variantes, cada una medida con las mismas reglas de filtro:

- A: el actual (DI+ por encima de DI−).
- B: cruce de DI+ y DI− en la vela actual o en las últimas `GATILLO_VENTANA_VELAS` velas.
- C: B y además el ADX subiendo respecto a la vela anterior.

Las variantes viven solo durante la medición; se queda la ganadora y se borran las demás (sin interruptores entre
implementaciones). Se adopta solo si cumple el criterio de aceptación.

Commit: `feat: gatillo por evento` (o `docs: el gatillo por evento no mejora`, si no pasa).

## Fase 4 — Validar los parámetros sin medir

Barrido pequeño, dentro de muestra, con confirmación fuera de muestra:

- `LATERAL_SMA_PENDIENTE_MAX_ATR` (0,5 sin medir): 0,25 / 0,5 / 1,0.
- `LATERAL_SENALES_MIN` (4 elegido para pasar un test): 3 / 4 / 5.
- `LATERAL_MACD_HIST_MAX` (de legacy, sin validar): 0,0001 / 0,0002 / 0,0004.
- `ADX_MIN` (0,20 de legacy): 0,15 / 0,20 / 0,25.

Commit: `feat: parametros del filtro medidos` (solo cambia `.env.example` y la documentación).

## Fase 5 — Relación beneficio/riesgo

1. Con la línea base, medir R medio de ganadoras y perdedoras y la tasa de acierto necesaria para cubrir costes.
2. Probar un objetivo mínimo respecto al stop (TP ≥ k × SL, parámetro nuevo en `.env`), con k = 1,0 / 1,5 / 2,0.
   Se adopta solo si cumple el criterio de aceptación.

Commit: `feat: relacion beneficio/riesgo minima` (o `docs:` si no mejora).

## Fase 6 — Desplegar lo que pase el criterio

1. Actualizar `.env.example` y avisar a Félix de los valores para su `.env`.
2. Reiniciar el servicio y comprobar los motivos en `audit_log`.
3. Anotar en `docs/MIGRACION.md` qué se adoptó, con qué cifras, y qué se descartó.

Commit: `docs: despliegue del plan de mejora`.
