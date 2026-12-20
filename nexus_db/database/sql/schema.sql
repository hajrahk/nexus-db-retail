-- =====================================================================
-- NEXUS DB - Retail inventory & order management schema
-- Idempotent: safe to run multiple times (IF NOT EXISTS everywhere).
--
-- Sharding note: branch_id is the future shard key. Every table that
-- will be sharded (inventory, orders, order_items) carries branch_id
-- and includes it in its primary key, so all rows of one branch can
-- live together on the same shard. products and branches are small
-- "reference" tables that will be replicated to every shard.
-- =====================================================================

-- ---------- Reference table: branches --------------------------------
CREATE TABLE IF NOT EXISTS branches (
    branch_id     INTEGER      PRIMARY KEY,                 -- shard key (assigned explicitly)
    branch_code   VARCHAR(20)  NOT NULL UNIQUE,
    name          VARCHAR(120) NOT NULL,
    city          VARCHAR(80)  NOT NULL,
    region        VARCHAR(40)  NOT NULL,
    opened_on     DATE         NOT NULL DEFAULT CURRENT_DATE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_branches_id_positive CHECK (branch_id > 0)
);

-- ---------- Reference table: products --------------------------------
CREATE TABLE IF NOT EXISTS products (
    product_id    BIGINT        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku           VARCHAR(40)   NOT NULL UNIQUE,
    name          VARCHAR(200)  NOT NULL,
    category      VARCHAR(60)   NOT NULL,
    unit_price    NUMERIC(12,2) NOT NULL,
    is_active     BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_products_price CHECK (unit_price >= 0)
);

-- ---------- Sharded table: inventory ---------------------------------
-- One row per (branch, product): stock level of a product at a branch.
CREATE TABLE IF NOT EXISTS inventory (
    branch_id      INTEGER     NOT NULL REFERENCES branches(branch_id) ON DELETE CASCADE,
    product_id     BIGINT      NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    quantity       INTEGER     NOT NULL DEFAULT 0,
    reorder_level  INTEGER     NOT NULL DEFAULT 10,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, product_id),
    CONSTRAINT chk_inventory_qty     CHECK (quantity >= 0),
    CONSTRAINT chk_inventory_reorder CHECK (reorder_level >= 0)
);

-- ---------- Sharded table: orders ------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    branch_id      INTEGER       NOT NULL REFERENCES branches(branch_id) ON DELETE CASCADE,
    order_id       BIGINT        GENERATED ALWAYS AS IDENTITY,  -- globally unique
    customer_name  VARCHAR(120)  NOT NULL,
    customer_email VARCHAR(160),
    status         VARCHAR(20)   NOT NULL DEFAULT 'pending',
    order_date     TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    total_amount   NUMERIC(14,2) NOT NULL DEFAULT 0,
    PRIMARY KEY (branch_id, order_id),
    CONSTRAINT chk_orders_status CHECK (status IN ('pending','paid','shipped','delivered','cancelled')),
    CONSTRAINT chk_orders_total  CHECK (total_amount >= 0)
);

-- ---------- Sharded table: order_items -------------------------------
CREATE TABLE IF NOT EXISTS order_items (
    branch_id   INTEGER       NOT NULL,
    order_id    BIGINT        NOT NULL,
    line_no     SMALLINT      NOT NULL,
    product_id  BIGINT        NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    quantity    INTEGER       NOT NULL,
    unit_price  NUMERIC(12,2) NOT NULL,                       -- price at time of sale
    PRIMARY KEY (branch_id, order_id, line_no),
    FOREIGN KEY (branch_id, order_id) REFERENCES orders(branch_id, order_id) ON DELETE CASCADE,
    CONSTRAINT chk_items_qty   CHECK (quantity > 0),
    CONSTRAINT chk_items_price CHECK (unit_price >= 0),
    CONSTRAINT chk_items_line  CHECK (line_no > 0)
);

-- ---------- Indexes ---------------------------------------------------
-- (Primary keys and UNIQUE constraints already create their own indexes.)
CREATE INDEX IF NOT EXISTS idx_products_category       ON products (category);
CREATE INDEX IF NOT EXISTS idx_inventory_product       ON inventory (product_id);
CREATE INDEX IF NOT EXISTS idx_inventory_low_stock     ON inventory (branch_id, product_id)
    WHERE quantity <= reorder_level;
CREATE INDEX IF NOT EXISTS idx_orders_branch_date      ON orders (branch_id, order_date DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status_date      ON orders (status, order_date DESC);
CREATE INDEX IF NOT EXISTS idx_order_items_product     ON order_items (product_id);
