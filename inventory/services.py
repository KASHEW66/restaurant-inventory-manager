"""Inventory rules, kept separate from Flask so they can be tested directly."""
import sqlite3


class InventoryError(Exception):
    pass


class InsufficientStock(InventoryError):
    def __init__(self, shortages):
        self.shortages = shortages
        names = ", ".join(f"{s['name']} (need {s['needed']}{s['unit']}, have {s['stock']}{s['unit']})"
                          for s in shortages)
        super().__init__(f"Not enough stock: {names}")


def _move(db, ingredient_id, change, reason, note=""):
    try:
        db.execute("UPDATE ingredients SET stock = stock + ? WHERE id = ?", (change, ingredient_id))
    except sqlite3.IntegrityError:
        raise InventoryError("Stock can't go below zero")
    db.execute(
        "INSERT INTO stock_movements (ingredient_id, change, reason, note) VALUES (?, ?, ?, ?)",
        (ingredient_id, change, reason, note),
    )


def recipe(db, dish_id):
    return db.execute(
        """
        SELECT r.ingredient_id, r.quantity, i.name, i.unit, i.stock, i.unit_cost
        FROM recipe_items r JOIN ingredients i ON i.id = r.ingredient_id
        WHERE r.dish_id = ? ORDER BY i.name
        """,
        (dish_id,),
    ).fetchall()


def record_sale(db, items):
    """items: {dish_id: portions}. Deducts all ingredients in one transaction, or nothing."""
    if not items:
        raise InventoryError("No dishes in this sale")

    needed = {}
    for dish_id, portions in items.items():
        if portions <= 0:
            raise InventoryError("Portions must be positive")
        lines = recipe(db, dish_id)
        if not lines:
            raise InventoryError(f"Dish {dish_id} has no recipe")
        for line in lines:
            entry = needed.setdefault(line["ingredient_id"], dict(line, needed=0))
            entry["needed"] += line["quantity"] * portions

    shortages = [e for e in needed.values() if e["needed"] > e["stock"]]
    if shortages:
        raise InsufficientStock(shortages)

    names = dict(db.execute("SELECT id, name FROM dishes").fetchall())
    note = ", ".join(f"{q}x {names.get(d, d)}" for d, q in items.items())
    try:
        for ingredient_id, e in needed.items():
            _move(db, ingredient_id, -e["needed"], "sale", note)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return needed


def adjust_stock(db, ingredient_id, change, reason, note=""):
    if reason not in ("purchase", "waste", "count"):
        raise InventoryError("Unknown reason")
    if change == 0:
        raise InventoryError("Change can't be zero")
    if reason == "waste" and change > 0:
        change = -change
    row = db.execute("SELECT stock FROM ingredients WHERE id = ?", (ingredient_id,)).fetchone()
    if row is None:
        raise InventoryError("Ingredient not found")
    if row["stock"] + change < 0:
        raise InventoryError(f"Only {row['stock']} in stock")
    _move(db, ingredient_id, change, reason, note)
    db.commit()


def set_counted_stock(db, ingredient_id, counted, note="stock count"):
    """Record a physical count. The difference is logged as a 'count' movement."""
    if counted < 0:
        raise InventoryError("Counted stock can't be negative")
    row = db.execute("SELECT stock FROM ingredients WHERE id = ?", (ingredient_id,)).fetchone()
    if row is None:
        raise InventoryError("Ingredient not found")
    diff = counted - row["stock"]
    if diff:
        _move(db, ingredient_id, diff, "count", note)
        db.commit()
    return diff


def max_portions(db):
    """How many of each active dish can be made from current stock."""
    rows = db.execute(
        """
        SELECT d.id, d.name, MIN(i.stock / r.quantity) AS portions,
               (SELECT i2.name FROM recipe_items r2 JOIN ingredients i2 ON i2.id = r2.ingredient_id
                WHERE r2.dish_id = d.id ORDER BY i2.stock / r2.quantity, i2.name LIMIT 1) AS limited_by
        FROM dishes d
        JOIN recipe_items r ON r.dish_id = d.id
        JOIN ingredients i ON i.id = r.ingredient_id
        WHERE d.active = 1
        GROUP BY d.id ORDER BY portions, d.name
        """
    ).fetchall()
    return [dict(r) for r in rows]


def low_stock(db):
    return db.execute(
        """
        SELECT i.*, s.name AS supplier
        FROM ingredients i LEFT JOIN suppliers s ON s.id = i.supplier_id
        WHERE i.stock <= i.reorder_level
        ORDER BY CAST(i.stock AS REAL) / MAX(i.reorder_level, 1), i.name
        """
    ).fetchall()


def dish_costs(db):
    rows = db.execute(
        """
        SELECT d.id, d.name, d.price, d.active,
               COALESCE(SUM(r.quantity * i.unit_cost), 0) AS food_cost,
               COUNT(r.ingredient_id) AS ingredients
        FROM dishes d
        LEFT JOIN recipe_items r ON r.dish_id = d.id
        LEFT JOIN ingredients i ON i.id = r.ingredient_id
        GROUP BY d.id ORDER BY d.name
        """
    ).fetchall()
    out = []
    for r in rows:
        r = dict(r)
        r["food_cost_pct"] = r["food_cost"] / r["price"] if r["price"] else 0
        r["margin"] = r["price"] - r["food_cost"]
        out.append(r)
    return out


def draft_purchase_orders(db):
    """One draft PO per supplier for every item at or below its reorder level.

    Orders enough to get back to par level. Items already on an open (draft/sent) PO
    are skipped so pressing the button twice doesn't double-order.
    """
    pending = {
        r[0] for r in db.execute(
            """
            SELECT l.ingredient_id FROM po_lines l JOIN purchase_orders p ON p.id = l.po_id
            WHERE p.status IN ('draft', 'sent')
            """
        )
    }
    by_supplier = {}
    skipped_no_supplier = []
    for item in low_stock(db):
        if item["id"] in pending:
            continue
        if item["supplier_id"] is None:
            skipped_no_supplier.append(item["name"])
            continue
        target = max(item["par_level"], item["reorder_level"] * 2)
        qty = target - item["stock"]
        if qty > 0:
            by_supplier.setdefault(item["supplier_id"], []).append((item["id"], qty, item["unit_cost"]))

    created = []
    for supplier_id, lines in by_supplier.items():
        po_id = db.execute("INSERT INTO purchase_orders (supplier_id) VALUES (?)", (supplier_id,)).lastrowid
        db.executemany(
            "INSERT INTO po_lines (po_id, ingredient_id, quantity, unit_cost) VALUES (?, ?, ?, ?)",
            [(po_id, *line) for line in lines],
        )
        created.append(po_id)
    db.commit()
    return created, skipped_no_supplier


def set_po_status(db, po_id, status):
    po = db.execute("SELECT status FROM purchase_orders WHERE id = ?", (po_id,)).fetchone()
    if po is None:
        raise InventoryError("Purchase order not found")
    allowed = {"draft": {"sent", "cancelled"}, "sent": {"received", "cancelled"}}
    if status not in allowed.get(po["status"], set()):
        raise InventoryError(f"Can't change a {po['status']} order to {status}")

    if status == "received":
        lines = db.execute("SELECT ingredient_id, quantity, unit_cost FROM po_lines WHERE po_id = ?",
                           (po_id,)).fetchall()
        for line in lines:
            _move(db, line["ingredient_id"], line["quantity"], "purchase", f"PO #{po_id}")
            db.execute("UPDATE ingredients SET unit_cost = ? WHERE id = ?",
                       (line["unit_cost"], line["ingredient_id"]))
        db.execute("UPDATE purchase_orders SET status = 'received', received_at = datetime('now', 'localtime') "
                   "WHERE id = ?", (po_id,))
    else:
        db.execute("UPDATE purchase_orders SET status = ? WHERE id = ?", (status, po_id))
    db.commit()


def usage_last_days(db, days=7):
    return db.execute(
        """
        SELECT i.id, i.name, i.unit, -SUM(m.change) AS used
        FROM stock_movements m JOIN ingredients i ON i.id = m.ingredient_id
        WHERE m.reason IN ('sale', 'waste') AND m.created_at >= datetime('now', 'localtime', ?)
        GROUP BY i.id ORDER BY used DESC
        """,
        (f"-{int(days)} days",),
    ).fetchall()
