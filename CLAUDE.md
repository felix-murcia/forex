# Normas de trabajo (obligatorias)

Proyecto V3. El proyecto anterior, `~/Public/forex-ppo-llm`, es «legacy»: referencia de comportamiento, no código para copiar.
Plan vigente: `docs/PLAN_MIGRACION_V3.md`.

## Normas de Félix
- Respuestas en español, concretas y sin relleno. Si hay duda, preguntar antes de avanzar.
- No inventar código, dependencias, endpoints, estructuras ni archivos que no existan o no estén en el plan.
- Cambios quirúrgicos: solo lo pedido. Señalar problemas fuera de alcance sin tocarlos.
- Menos es más: antes de traer algo de legacy, ¿se puede simplificar sin perder la funcionalidad? Anotarlo en `docs/MIGRACION.md`.
- Arquitectura hexagonal, SOLID, menor complejidad ciclomática. TDD: primero el test, verlo fallar, luego el código.
- Sin lanzar agentes sin permiso. Pruebas de como máximo 5 minutos.
- No leer `.env` ni borrar el volumen de la base de datos (nunca `down -v` ni `volume prune`).

## Reglas aprendidas de legacy
- Todo parámetro, por pequeño que sea, va en `.env`; sin valores por defecto en el código. Falta uno: no arranca y dice cuál.
- Una sola función por dato (un solo ATR) y una sola función de decisión para operativa y probador.
- La unidad va en el nombre: `_pips`, `_precio`, `_eur`, `_atr`. Probar siempre también con un par JPY.
- El probador entra en la apertura de la vela siguiente.
- Un dato que falta no se rellena: no se abre y se registra el motivo. Sin `except Exception` ni valores heurísticos.
- Nada se migra sin consumidor. Sin interruptores entre implementación vieja y nueva.
- Todo cambio de regla se mide antes con el probador.
- Hora del bróker y UTC: un único módulo de conversión; el desfase se detecta, nunca se fija.
- Cada cierre debe quedar en `trade_outcomes`; si no, es un error crítico.

## Comandos
`PYTHONPATH=. ~/Public/forex-ppo-llm/.venv/bin/python -m pytest -q` (hasta que V3 tenga su propio entorno).
