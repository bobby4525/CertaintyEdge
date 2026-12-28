-- A new schema only, transactionally populated by retailiq.postgres.
-- Existing schemas cause migration to fail rather than destroy data.
CREATE SCHEMA retailiq;
SET LOCAL search_path TO retailiq, public;
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE products(code TEXT PRIMARY KEY, class TEXT NOT NULL, description TEXT NOT NULL);
CREATE TABLE raw_events(
 id BIGINT PRIMARY KEY, source_sheet TEXT NOT NULL, source_row BIGINT NOT NULL,
 invoice_id TEXT NOT NULL, product_code TEXT NOT NULL REFERENCES products(code),
 description TEXT NOT NULL, quantity BIGINT NOT NULL CHECK(quantity<>0),
 occurred TIMESTAMP NOT NULL, price_units BIGINT NOT NULL, customer_id TEXT,
 country TEXT NOT NULL, event_type TEXT NOT NULL CHECK(event_type IN ('sale','return_or_cancellation','adjustment')),
 amount_units BIGINT NOT NULL, copy_of BIGINT REFERENCES raw_events(id),
 UNIQUE(source_sheet,source_row), CHECK(amount_units=price_units*quantity),
 CHECK(copy_of IS NULL OR copy_of<id)
);
CREATE VIEW canonical_events AS SELECT * FROM raw_events WHERE copy_of IS NULL;
CREATE VIEW paid_merchandise_sales AS
 SELECT e.* FROM canonical_events e JOIN products p ON p.code=e.product_code
 WHERE p.class='merchandise_candidate' AND e.event_type='sale' AND e.quantity>0 AND e.price_units>0;
CREATE TABLE daily_demand(product_code TEXT NOT NULL REFERENCES products(code), day DATE NOT NULL,
 units BIGINT NOT NULL CHECK(units>=0), revenue_units BIGINT NOT NULL, PRIMARY KEY(product_code,day));
