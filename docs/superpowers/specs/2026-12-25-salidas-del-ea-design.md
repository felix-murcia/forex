# Salidas del EA: aseguramiento y trailing (diseño corto, 2026-12-25)

## Por qué
Félix quiere que el sistema deje de perder. Las entradas «agotadas» (órdenes 107 y 109) no son el patrón: en 6 meses
y 4 pares (432 operaciones, configuración en vivo con ratio 1,0) el cuarto más estirado por distancia a la EMA y por
recorrido en 24 h es el que mejor sale. El dinero se pierde en la asimetría: ganadoras +10,44 € de media, perdedoras
−19,28 €; de 253 ganadoras solo 80 llegan al TP (+21,64 €) y 173 salen por el stop que el EA ya había subido
(unos +5 €). Con eso hace falta acertar el 65 % y se acierta el 59 %.

## Objetivo
Encontrar valores de salida del EA (sus parámetros de entrada en MT5, sin tocar el MQL5) que mejoren el resultado de
forma robusta, y dejar el bloque 8 del `.env` igual que el EA para que el probador siga simulando lo mismo.

## Fuera de alcance
- Filtro de agotamiento: aparcado (los datos no lo respaldan).
- Cambiar el código del EA; afinar por par.

## Anti-objetivo
Un valor que solo gana en un periodo o en un par (sobreajuste).

## Enfoques considerados
1. **Salidas del EA (elegido por Félix).** Es donde está la asimetría y se cambia con parámetros del EA.
2. Filtro de agotamiento: descartado por los datos del cribado.
3. Selección de pares: no se explora ahora.

## Método (decisiones de Claude)
- Probador con la configuración en vivo; `ADX_MIN=0` y `RATIO_TP_SL_MIN=1.0` fijados en memoria. Decisión cada 5 min.
- Pares con datos: EURUSD, GBPCAD, USDJPY, USDCHF (AUDNZD no tiene M1).
- Periodo A (afinar): 6 meses hasta el final de los datos (GBPCAD 16/06–16/12/2026; el resto 23/05–23/11/2026).
  Periodo B (confirmar): los 6 meses anteriores.
- Variantes, cada una frente a la actual, y su parámetro del EA:
  - B1 sin bloqueo: `EnableBreakeven=false`.
  - B2 bloqueo a 1R: `EnableSafeLock=false`.
  - B3 disparo a 16 € sin bloqueo temprano: `SL_LockTriggerEur=16`, `SL_EarlyTriggerRatio=0`.
  - B4 asegurar 8 €: `SL_LockSafetyNetEur=8`.
  - T1 sin trailing: `EnableTrailing=false`.
  - T2 trailing más cerca: `TrailingATRMult=1`.
- Se acepta una variante si mejora el total de los 4 pares en A y en B y, en cada periodo, en al menos 3 de los 4
  pares. Si ganan varias, se prueba su combinación con el mismo criterio.
- Las decisiones de entrada no dependen de las salidas salvo por el bloqueo tras pérdida: se calculan una vez por
  punto y se reutilizan entre variantes (el bloqueo se aplica en cada variante). Cada corrida en menos de 5 minutos.
- Riesgo conocido: si el precio se mueve al azar a estas distancias, las salidas solo redistribuyen el resultado; se
  mide también el coste por operación (spread y comisión).

## Si una variante gana
- Félix cambia el parámetro en el EA (MT5).
- Claude ajusta el bloque 8 del `.env` (solo las líneas afectadas, con copia previa) y lo anota en `docs/MIGRACION.md`.
- Si la variante no se puede expresar con el `.env` actual (B1, T1, o B4 porque `BLOQUEO_MIN_EUR` también limita las
  entradas), se añade a V3 con el test primero.

## Resultado (2026-12-25)
No se cambia ninguna salida. Ninguna variante se distingue del ruido: frente a la actual, por par y mes (51
pares-mes de A y B), t entre −0,65 y +1,04. `TrailingATRMult=1` pasa el criterio (+142 EUR en A, +23 en B, 3 de 4
pares en cada periodo) pero mejora solo en 25 de 51 pares-mes. Se confirma el riesgo conocido: con TP = SL y sin
costes las entradas aciertan el 49,5 % (433 de 875); el bruto de la configuración actual es −27 EUR en A y +98 en B,
y la pérdida neta (−810 y −820) son los costes. Cifras en `docs/MIGRACION.md`.
