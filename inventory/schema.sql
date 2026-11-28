PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS po_lines;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS stock_movements;
DROP TABLE IF EXISTS recipe_items;
DROP TABLE IF EXISTS dishes;
DROP TABLE IF EXISTS ingredients;
DROP TABLE IF EXISTS suppliers;

CREATE TABLE suppliers (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT NOT NULL UNIQUE,
    phone  TEXT NOT NULL DEFAULT '',
    email  TEXT NOT NULL DEFAULT ''
);

-- quantities are whole base units: grams, millilitres or pieces
CREATE TABLE ingredients (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE,
    unit          TEXT    NOT NULL CHECK (unit IN ('g', 'ml', 'pcs')),
    stock         INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
    par_level     INTEGER NOT NULL DEFAULT 0 CHECK (par_level >= 0),
    unit_cost     REAL    NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
    supplier_id   INTEGER REFERENCES suppliers(id) ON DELETE SET NULL
);

CREATE TABLE dishes (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT    NOT NULL UNIQUE,
    price  REAL    NOT NULL CHECK (price > 0),
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE recipe_items (
    dish_id       INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE RESTRICT,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (dish_id, ingredient_id)
);

CREATE TABLE stock_movements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    change        INTEGER NOT NULL,
    reason        TEXT    NOT NULL CHECK (reason IN ('sale', 'purchase', 'waste', 'count')),
    note          TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX idx_movements_ingredient ON stock_movements (ingredient_id, created_at);

CREATE TABLE purchase_orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    status      TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'sent', 'received', 'cancelled')),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    received_at TEXT
);

CREATE TABLE po_lines (
    po_id         INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id),
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost     REAL    NOT NULL,
    PRIMARY KEY (po_id, ingredient_id)
);
