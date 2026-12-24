# Plan: operar sin gatillo

Rama `plan-sin-gatillo`, un commit por fase. Fecha: 2026-12-24. Sigue a `docs/PLAN_MEJORA_SISTEMA_V3.md`.

**Estado:** fases 1 a 7 hechas; desplegado el 2026-12-24.

## Punto de partida

- Análisis de 2015–2026 (EURUSD, USDCHF, USDJPY, GBPCAD): el gatillo (cruce de DI en las últimas 3 velas cerradas y
  separación > 0,10) acierta un 49,6 % (+1 ATR antes que −1 ATR), frente a un 49,3 % de la dirección al azar.
  Ningún otro gatillo probado (rupturas, retrocesos, Bollinger, RSI(2), cruces de EMA, impulso; H1, H4, M15, M5)
  cubre los costes con varias operaciones al día.
- Decisión de Félix: la cuenta es demo. Se quita el gatillo; la consulta de cada minuto del EA lanza la decisión y
  solo los filtros deciden si se opera.

## Decisiones

- **Sentido:** el DI dominante. Compra si +DI > −DI y venta si −DI > +DI; sin sentido (empate o sin calentamiento) no
  se abre: motivo `sin dirección`.
- **Velas:** los DI se calculan con la vela en formación, como el resto de filtros. El sentido puede cambiar dentro de
  la misma vela.
- **Separación de los DI:** pasa a ser un filtro (`DI_SEPARACION_MIN=0.10`, sustituye a `GATILLO_DI_SEPARACION_MIN`).
- Se quita el requisito de cruce en las últimas velas (`GATILLO_VENTANA_VELAS`) y todo lo que solo lo servía: el
  gatillo, las velas cerradas de `Mercado` y `velas_cerradas`.
- Sin espera tras un cierre: si los filtros pasan, el minuto siguiente puede volver a abrir (siguen los cupos de
  `MAX_POSICIONES_PAR` y compañía).
- Sin medir con el probador (decisión de Félix: cuenta demo).

## Fase 1 — Separación de los DI como filtro

`motivos_bloqueo` recibe la separación de los DI en el sentido de la operación (+DI − −DI en compra, −DI − +DI en
venta), calculada en `decidir` con la vela en formación, y bloquea si no supera `DI_SEPARACION_MIN`
(`ParametrosFiltros.di_separacion_min`). Si falta el dato, bloquea y lo nombra. El gatillo deja de mirar la
separación.

`.env`: renombrar `GATILLO_DI_SEPARACION_MIN` a `DI_SEPARACION_MIN` (mismo valor, 0.10).

Commit: `feat: separacion de los DI como filtro`.

## Fase 2 — Sin gatillo: el sentido lo da el DI dominante

- `decision.sentido(velas, c)` sustituye a `senal`: signo de +DI − −DI en la última vela (la de formación). La usan
  `decidir`, el ciclo (para elegir ask o bid) y el probador.
- Se quitan `src/domain/gatillo.py`, `Mercado.cerradas`, `temporalidad.velas_cerradas`,
  `Configuracion.gatillo_ventana_velas` y `GATILLO_VENTANA_VELAS`, con sus tests.

`.env`: borrar `GATILLO_VENTANA_VELAS`.

Commit: `feat: sin gatillo; el sentido lo da el DI dominante`.

## Fase 3 — Lateral sin Bollinger

Con la vela en formación, «posición dentro del 80 % central de Bollinger» se cumple en el 76–77 % de las velas (H1
2025–2026, EURUSD, USDCHF, USDJPY, GBPCAD): distingue poco. Se quita; quedan desplazamiento, MACD y SMA plana, y el
lateral pasa a «2 de 3» (`LATERAL_SENALES_MIN=2`).

`.env`: borrar `BOLLINGER_PERIODO`, `BOLLINGER_DESVIACIONES` y `LATERAL_BB_POS_MAX`; `LATERAL_SENALES_MIN=2`.

Commit: `feat: lateral sin la senal de Bollinger, 2 de 3`.

## Fase 4 — MACD del lateral en ATR

El histograma del MACD se divide por el ATR en vez de por el precio: con el mismo umbral sobre el precio (0,0002) la
señal se cumple del 52 % al 68 % según el par; `|hist| / ATR < 0,15` se cumple en el 51–57 % en todos.

`.env`: `LATERAL_MACD_HIST_MAX` pasa a `LATERAL_MACD_HIST_MAX_ATR=0.15`.

Commit: `feat: histograma del MACD del lateral en ATR`.

## Fase 5 — Separación de los DI a 0,05

Es el filtro que más bloquea (53–57 % de las velas). `DI_SEPARACION_MIN=0.05`.

`.env`: `DI_SEPARACION_MIN=0.05`.

Commit: `feat: separacion minima de los DI a 0,05`.

## Fase 6 — Spread como fracción del SL

2 pips no pesan igual con un SL corto que con uno largo. El spread se compara con el SL de la operación: no se abre si
supera `SPREAD_MAX_FRAC_SL=0.10` del SL (sustituye a `SPREAD_MAX_PIPS`). Como necesita el SL, la comprobación pasa de
los filtros al riesgo (`preparar`), justo después de calcular el SL: motivo `spread_caro`; sin spread, `sin dato:
spread`.

`.env`: `SPREAD_MAX_PIPS` pasa a `SPREAD_MAX_FRAC_SL=0.10`.

Commit: `feat: spread maximo como fraccion del SL`.

## Fase 7 — Desplegar

1. Félix actualiza el `.env` (fases 1 a 6).
2. Fusionar en `master`, reiniciar `forex-v3`, comprobar `/docs` y los motivos en `audit_log`.
3. Anotar en `docs/MIGRACION.md`.

Commit: `docs: despliegue del plan sin gatillo`.
