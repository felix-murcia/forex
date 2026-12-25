# Ventaja de las entradas (diseño corto, 2026-12-25)

## Por qué
La medición de las salidas dejó claro que las entradas aciertan como al azar: con TP = SL, el 49,5 % (433 de 875).
La pérdida neta son los costes, unos 1,7 EUR por operación (~0,09 R). Ni las salidas ni otro filtro pueden arreglar
eso. Félix eligió buscar si alguna pieza de la decisión tiene ventaja antes de seguir afinando.

## Objetivo
Saber si alguna pieza de la decisión actual cubre los costes de forma estable en dos periodos.
Las piezas son: la dirección por el DI dominante, cada filtro, los niveles del SL/TP, la hora, el lado y el par.
Si nada los cubre, hay que cambiar de enfoque, no de parámetros.

## Fuera de alcance
- Señales nuevas.
- Cambiar el código del producto.

## Anti-objetivo
Dar por buena una pieza que solo sale bien en un periodo o con pocas operaciones. Con decenas de subconjuntos,
alguno sale bien por azar.

## Enfoques considerados
1. **Prueba con TP y SL fijos en ATR, al cierre de cada vela H1, 2015–2026 (elegido).** Tarda minutos y da miles
   de operaciones por subconjunto.
2. **El probador real cada 5 min en 2015–2026.** Descartado: son horas de cálculo.
3. **Solo los 12 meses ya guardados.** Descartado: hay pocas operaciones por subconjunto para separar ventaja de azar.

## Método (decisiones de Claude)
- **Pares:** EURUSD, GBPCAD, USDJPY y USDCHF, que tienen M1 desde 2011.
- **Periodos:** el 1 va del 01/03/2015 al 31/12/2020; el 2, del 01/01/2021 al 23/11/2026.
- **Decisión:** al cierre de cada vela H1, con las velas cerradas y la configuración en vivo; `ADX_MIN=0` y
  `RATIO_TP_SL_MIN=1.0` se fijan en memoria.
  - Se usan las funciones del dominio: `sentido`, cada filtro de `Configuracion.filtros` por separado y `preparar`.
  - Los indicadores de `leer` se calculan una vez sobre toda la serie. Con 500 velas de ventana, el arranque de las
    medias no cuenta; se comprueba contra `leer` en una muestra.
  - El tipo EUR es el cierre H1 del cruce.
  - Se entra en la apertura de la vela siguiente.
- **Resultado de cada punto, con M1:** si el precio toca antes +k ATR o −1 ATR en el sentido de la decisión.
  - k = 1 es la principal (TP y SL iguales).
  - k = 2 y 3 miden tendencia; k = 0,5, reversión.
  - Además se mide el TP y el SL de `preparar` cuando abre.
  - Si no se resuelve en 5 días de mercado, cuenta lo que va ganando o perdiendo entonces. Si en la misma vela M1 se
    tocan los dos, cuenta como pérdida.
- **Costes por operación,** en R: spread del probador más comisión por lote en pips, divididos por la distancia del
  SL.
- **Una posición a la vez por par, como el sistema:** el siguiente punto del subconjunto solo cuenta cuando se ha
  resuelto el anterior.
- **Subconjuntos:**
  - todos los puntos con dirección;
  - cada filtro, cuando pasa y cuando bloquea;
  - todos los filtros;
  - los niveles de `preparar`;
  - todos los filtros más `preparar` (lo que abriría el sistema);
  - por hora del bróker, por lado y por par.
- **Criterio:** un subconjunto tiene ventaja si su esperanza neta, en R tras costes, es positiva en los dos periodos.
  Además necesita al menos 300 operaciones por periodo y z ≥ 2 en el total. Con k = 1, eso equivale a acertar por
  encima de ~54,5 %.
- **Tiempo:** cada corrida dura menos de 5 minutos, con un proceso por par.

## Si algo pasa
Se confirma con el probador real (cada 5 min, SL/TP de niveles y salidas del EA) en un periodo reciente, antes de
proponer ningún cambio.

## Resultado (2026-12-25)
Ningún subconjunto pasa, con ningún objetivo. La lectura calculada sobre toda la serie es igual a la de `leer`: la
diferencia máxima es 7e-15.
- **Dirección:** acierta el 50,0 % y el 48,7 % con TP = SL = 1 ATR; hace falta el 54,7 %.
- **Sistema (filtros + niveles):** el 50,0 % y el 50,3 % (4.680 operaciones), −0,08 R netos por operación.
- **Filtros, horas, lados y pares:** el mejor no pasa del 52,4 % en ningún periodo.
- **Objetivos de 0,5, 2 y 3 ATR y TP/SL de `preparar`:** ninguno es positivo en los dos periodos.

Fuera del método, se midió también la otra entrada del sistema, la ruptura H4. Se usó el simulador del probador con
solo sus entradas. Da +0,049 y +0,035 R netos sin las salidas del EA, con z = 0,98 y 538 operaciones. Con las salidas
del EA da +0,052 y −0,007. Es positiva, pero no se distingue del azar. Cifras en `docs/MIGRACION.md`.

## Resultado en D1 (2026-12-25)
Félix pidió repetir la prueba en D1. Es el mismo método, con estas adaptaciones (decisiones de Claude):
- Velas diarias del CSV diario desde 2011, iguales al H1 agrupado por día del bróker.
- Ventana de 500 velas; la referencia del lateral, a 24 velas.
- Sin filtro de horario, porque se decide una vez al día.
- Sin el tope de pips del SL.
- Resultados con velas H1, sin swap.

Ningún subconjunto pasa.
- **Coste:** baja a ~0,017 R por operación.
- **Dirección:** acierta el 48,5 % y el 50,3 %; hace falta el 50,8 %.
- **Sistema con su TP/SL de niveles:** −0,008 y −0,014 R.
- **Lo mejor:** cuando el lateral bloquea, con el TP/SL de niveles, +0,072 y +0,051 R (z = 1,55). Es lo esperable por
  azar en un centenar de pruebas.
