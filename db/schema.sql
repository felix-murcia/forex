-- Subconjunto del esquema de legacy que usa V3. Mismas tablas y columnas: V3 comparte la BBDD con legacy.
-- Fuera: risk_pair_state, model_registry, training_experiments, retrain_state (PPO) y trade_insights (LLM).

-- Órdenes enviadas a MT5
CREATE TABLE IF NOT EXISTS orders (
    id           BIGSERIAL PRIMARY KEY,
    cycle_id     TEXT NOT NULL,
    symbol       TEXT NOT NULL,
    type         TEXT NOT NULL CHECK (type IN ('BUY', 'SELL')),
    entry        NUMERIC(10,5) NOT NULL,
    sl           NUMERIC(10,5) NOT NULL,
    tp           NUMERIC(10,5) NOT NULL,
    volume       NUMERIC(6,3)  NOT NULL,
    mt5_order_id TEXT,
    mt5_position_id BIGINT,
    status       TEXT NOT NULL CHECK (status IN ('pending', 'placed', 'filled', 'rejected', 'unconfirmed', 'cancelled')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_orders_active
    ON orders(symbol, entry)
    WHERE status IN ('pending', 'placed');

-- Auditoría append-only
CREATE TABLE IF NOT EXISTS audit_log (
    id         BIGSERIAL PRIMARY KEY,
    cycle_id   TEXT NOT NULL,
    event      TEXT NOT NULL,
    data       JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_cycle ON audit_log(cycle_id);

-- P2-4: estado de riesgo persistente (la protección sobrevive a reinicios)
-- Cuenta: baseline del día (daily_start) + peak — fila única.
CREATE TABLE IF NOT EXISTS risk_account_state (
    id                 SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    day                DATE NOT NULL,
    daily_start_equity DOUBLE PRECISION NOT NULL,
    peak_equity        DOUBLE PRECISION NOT NULL,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Offset del reloj del bróker: solo se guardan mediciones validadas.
CREATE TABLE IF NOT EXISTS broker_clock_state (
    id           SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    offset_h     SMALLINT NOT NULL CHECK (offset_h BETWEEN -12 AND 12),
    source       TEXT NOT NULL,
    validated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Trade outcomes para auto-retrain y métricas
--
-- DOMINIO DE LAS MARCAS (T-31.9, 2026-10-20): `entry_time` y `exit_time`
-- se guardan en el RELOJ DEL BRÓKER (el EA reporta TimeCurrent / el tiempo
-- del deal; medido +3 h respecto al UTC real, +2 h tras el cambio de
-- horario del 25-10-2026). Se guarda la marca EN BRUTO (sin false
-- convertir) ⇒ quien agrupe por día o las compare con velas debe
-- convertirla antes (services.timebase). `created_at` sí es UTC real
-- (NOW() de Postgres).
CREATE TABLE IF NOT EXISTS trade_outcomes (
    id           BIGSERIAL PRIMARY KEY,
    symbol       TEXT NOT NULL,
    direction    TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT')),
    entry_time   TIMESTAMPTZ NOT NULL,
    exit_time    TIMESTAMPTZ NOT NULL,
    pnl          NUMERIC(12,4) NOT NULL,
    pnl_pct      NUMERIC(8,4) NOT NULL,
    exit_reason  TEXT NOT NULL CHECK (exit_reason IN ('sl', 'tp', 'manual', 'news', 'signal_end', 'ea')),
    sl_hit      BOOLEAN NOT NULL DEFAULT FALSE,
    tp_hit      BOOLEAN NOT NULL DEFAULT FALSE,
    deal_ticket  BIGINT,
    position_id  BIGINT,
    order_db_id  BIGINT CONSTRAINT fk_trade_outcomes_order_db_id REFERENCES orders(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- P1.2b (2026-10-25): costes de ejecución para reconciliar PnL real vs coste
    entry_price  NUMERIC(12,5),          -- precio de fill de apertura (reloj broker)
    commission   NUMERIC(12,4) DEFAULT 0,-- comisión del bróker (moneda de cuenta)
    fee          NUMERIC(12,4) DEFAULT 0,-- fee del bróker (moneda de cuenta)
    slippage_pips NUMERIC(8,4) DEFAULT 0,-- slippage en pips vs quote de decisión
    quote_bid    NUMERIC(12,5),          -- bid en el momento de /predict
    quote_ask    NUMERIC(12,5),          -- ask en el momento de /predict
    quote_time   TIMESTAMPTZ             -- timestamp del quote (reloj broker)
);

-- Dedup: un mismo deal de MT5 solo puede registrarse una vez (webhooks reintentados / backfill EA)
CREATE UNIQUE INDEX IF NOT EXISTS idx_trade_outcomes_deal_ticket
    ON trade_outcomes(deal_ticket)
    WHERE deal_ticket IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trade_outcomes_symbol ON trade_outcomes(symbol);
CREATE INDEX IF NOT EXISTS idx_trade_outcomes_exit_time ON trade_outcomes(exit_time);
CREATE INDEX IF NOT EXISTS idx_trade_outcomes_order_db_id
    ON trade_outcomes(order_db_id);
CREATE INDEX IF NOT EXISTS idx_orders_mt5_position_id
    ON orders(mt5_position_id);


-- Curva de equity mark-to-market (2026-10-21): el DD del 30,2 % del 20-10 era
-- mark-to-market y no tenía serie almacenada; el reconstruido sólo con cierres
-- daba 15,49 %. Una foto por minuto permite recalcular el DD con marcas propias.
CREATE TABLE IF NOT EXISTS equity_snapshots (
    id       BIGSERIAL PRIMARY KEY,
    ts       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    equity   NUMERIC(12,2) NOT NULL,
    balance  NUMERIC(12,2) NOT NULL,
    floating NUMERIC(12,2) NOT NULL,
    source   TEXT NOT NULL DEFAULT 'mt5_account_info'
);

CREATE INDEX IF NOT EXISTS idx_equity_snapshots_ts
    ON equity_snapshots(ts);

