CREATE TABLE IF NOT EXISTS sales (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice         text      NOT NULL,
    stock_code      text      NOT NULL,
    description     text,
    quantity        integer   NOT NULL CHECK (quantity <> 0),
    invoice_ts      timestamp NOT NULL,
    sale_date       date      NOT NULL,
    price           numeric(12, 3) NOT NULL CHECK (price > 0),
    customer_id     integer,
    country         text      NOT NULL,
    is_cancellation boolean   NOT NULL
);
CREATE INDEX IF NOT EXISTS sales_date_idx ON sales (sale_date);

CREATE TABLE IF NOT EXISTS rejected_rows (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice     text,
    stock_code  text,
    description text,
    quantity    integer,
    invoice_ts  timestamp,
    sale_date   date NOT NULL,
    price       numeric(12, 3),
    country     text,
    reason      text NOT NULL
);
CREATE INDEX IF NOT EXISTS rejected_date_idx ON rejected_rows (sale_date);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    data_date     date        NOT NULL,
    status        text        NOT NULL CHECK (status IN ('success', 'failed')),
    rows_loaded   integer     NOT NULL DEFAULT 0,
    rows_rejected integer     NOT NULL DEFAULT 0,
    error         text,
    finished_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS anomalies (
    day        date PRIMARY KEY,
    revenue    numeric(14, 2) NOT NULL,
    expected   numeric(14, 2) NOT NULL,
    score      double precision NOT NULL,
    is_anomaly boolean NOT NULL,
    direction  text CHECK (direction IN ('spike', 'drop'))
);

CREATE TABLE IF NOT EXISTS forecasts (
    made_on     date NOT NULL,
    target_date date NOT NULL,
    model       text NOT NULL,
    revenue     numeric(14, 2) NOT NULL,
    PRIMARY KEY (made_on, target_date, model)
);
