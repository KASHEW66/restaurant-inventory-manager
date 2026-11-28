import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from . import forms, services
from .db import get_db
from .services import InventoryError

bp = Blueprint("inv", __name__)


def _get(table, row_id):
    row = get_db().execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def _suppliers():
    return get_db().execute("SELECT id, name FROM suppliers ORDER BY name").fetchall()


@bp.get("/")
def dashboard():
    db = get_db()
    return render_template(
        "dashboard.html",
        low=services.low_stock(db),
        portions=services.max_portions(db),
        open_orders=db.execute(
            "SELECT COUNT(*) FROM purchase_orders WHERE status IN ('draft', 'sent')"
        ).fetchone()[0],
        usage=services.usage_last_days(db, 7)[:8],
    )


# ingredients ---------------------------------------------------------------

@bp.get("/ingredients")
def ingredients():
    rows = get_db().execute(
        """
        SELECT i.*, s.name AS supplier FROM ingredients i
        LEFT JOIN suppliers s ON s.id = i.supplier_id ORDER BY i.name
        """
    ).fetchall()
    return render_template("ingredients.html", ingredients=rows)


def _ingredient_from_form():
    supplier = request.form.get("supplier_id") or None
    values = {
        "name": forms.text("name"),
        "unit": forms.unit(),
        "reorder_level": forms.integer("reorder_level"),
        "par_level": forms.integer("par_level"),
        "unit_cost": forms.money("unit_cost"),
        "supplier_id": int(supplier) if supplier and supplier.isdigit() else None,
    }
    if values["par_level"] and values["par_level"] < values["reorder_level"]:
        raise InventoryError("Par level should be at least the reorder level")
    return values


@bp.route("/ingredients/new", methods=["GET", "POST"])
def new_ingredient():
    if request.method == "POST":
        try:
            v = _ingredient_from_form()
            stock = forms.integer("stock")
            db = get_db()
            new_id = db.execute(
                "INSERT INTO ingredients (name, unit, stock, reorder_level, par_level, unit_cost, supplier_id)"
                " VALUES (:name, :unit, :stock, :reorder_level, :par_level, :unit_cost, :supplier_id)",
                {**v, "stock": stock},
            ).lastrowid
            if stock:
                db.execute("INSERT INTO stock_movements (ingredient_id, change, reason, note)"
                           " VALUES (?, ?, 'count', 'opening stock')", (new_id, stock))
            db.commit()
            flash(f"Added {v['name']}", "ok")
            return redirect(url_for("inv.ingredients"))
        except InventoryError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("An ingredient with that name already exists", "error")
    return render_template("ingredient_form.html", item=request.form, suppliers=_suppliers(), new=True)


@bp.route("/ingredients/<int:item_id>/edit", methods=["GET", "POST"])
def edit_ingredient(item_id):
    item = _get("ingredients", item_id)
    if request.method == "POST":
        try:
            v = _ingredient_from_form()
            db = get_db()
            db.execute(
                "UPDATE ingredients SET name=:name, unit=:unit, reorder_level=:reorder_level,"
                " par_level=:par_level, unit_cost=:unit_cost, supplier_id=:supplier_id WHERE id=:id",
                {**v, "id": item_id},
            )
            db.commit()
            flash("Saved", "ok")
            return redirect(url_for("inv.ingredient", item_id=item_id))
        except InventoryError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("An ingredient with that name already exists", "error")
        item = request.form
    return render_template("ingredient_form.html", item=item, suppliers=_suppliers(), new=False, item_id=item_id)


@bp.get("/ingredients/<int:item_id>")
def ingredient(item_id):
    db = get_db()
    item = db.execute(
        "SELECT i.*, s.name AS supplier FROM ingredients i LEFT JOIN suppliers s ON s.id = i.supplier_id"
        " WHERE i.id = ?", (item_id,)
    ).fetchone()
    if item is None:
        abort(404)
    movements = db.execute(
        "SELECT * FROM stock_movements WHERE ingredient_id = ? ORDER BY id DESC LIMIT 50", (item_id,)
    ).fetchall()
    used_in = db.execute(
        "SELECT d.id, d.name, r.quantity FROM recipe_items r JOIN dishes d ON d.id = r.dish_id"
        " WHERE r.ingredient_id = ? ORDER BY d.name", (item_id,)
    ).fetchall()
    return render_template("ingredient.html", item=item, movements=movements, used_in=used_in)


@bp.post("/ingredients/<int:item_id>/adjust")
def adjust(item_id):
    _get("ingredients", item_id)
    try:
        reason = request.form.get("reason", "")
        note = forms.text("note", required=False, max_len=200)
        if reason == "count":
            diff = services.set_counted_stock(get_db(), item_id, forms.integer("quantity"), note or "stock count")
            flash(f"Stock count saved ({diff:+,} difference)", "ok")
        else:
            qty = forms.integer("quantity", minimum=1)
            services.adjust_stock(get_db(), item_id, qty, reason, note)
            flash("Stock updated", "ok")
    except InventoryError as e:
        flash(str(e), "error")
    return redirect(url_for("inv.ingredient", item_id=item_id))


# suppliers -----------------------------------------------------------------

@bp.route("/suppliers", methods=["GET", "POST"])
def suppliers():
    db = get_db()
    if request.method == "POST":
        try:
            db.execute("INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
                       (forms.text("name"), forms.text("phone", required=False),
                        forms.text("email", required=False)))
            db.commit()
            flash("Supplier added", "ok")
        except InventoryError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("That supplier already exists", "error")
        return redirect(url_for("inv.suppliers"))
    rows = db.execute(
        "SELECT s.*, COUNT(i.id) AS items FROM suppliers s LEFT JOIN ingredients i ON i.supplier_id = s.id"
        " GROUP BY s.id ORDER BY s.name"
    ).fetchall()
    return render_template("suppliers.html", suppliers=rows)


# dishes --------------------------------------------------------------------

@bp.route("/dishes", methods=["GET", "POST"])
def dishes():
    db = get_db()
    if request.method == "POST":
        try:
            new_id = db.execute("INSERT INTO dishes (name, price) VALUES (?, ?)",
                                (forms.text("name"), forms.money("price", allow_zero=False))).lastrowid
            db.commit()
            return redirect(url_for("inv.dish", dish_id=new_id))
        except InventoryError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            flash("A dish with that name already exists", "error")
        return redirect(url_for("inv.dishes"))
    return render_template("dishes.html", dishes=services.dish_costs(db))


@bp.get("/dishes/<int:dish_id>")
def dish(dish_id):
    db = get_db()
    d = _get("dishes", dish_id)
    lines = services.recipe(db, dish_id)
    cost = sum(line["quantity"] * line["unit_cost"] for line in lines)
    used = {line["ingredient_id"] for line in lines}
    options = [i for i in db.execute("SELECT id, name, unit FROM ingredients ORDER BY name") if i["id"] not in used]
    return render_template("dish.html", dish=d, lines=lines, cost=cost, options=options)


@bp.post("/dishes/<int:dish_id>/recipe")
def add_recipe_line(dish_id):
    _get("dishes", dish_id)
    try:
        ingredient_id = forms.integer("ingredient_id", minimum=1)
        qty = forms.integer("quantity", minimum=1)
        _get("ingredients", ingredient_id)
        db = get_db()
        db.execute(
            "INSERT INTO recipe_items (dish_id, ingredient_id, quantity) VALUES (?, ?, ?)"
            " ON CONFLICT (dish_id, ingredient_id) DO UPDATE SET quantity = excluded.quantity",
            (dish_id, ingredient_id, qty),
        )
        db.commit()
    except InventoryError as e:
        flash(str(e), "error")
    return redirect(url_for("inv.dish", dish_id=dish_id))


@bp.post("/dishes/<int:dish_id>/recipe/<int:ingredient_id>/delete")
def remove_recipe_line(dish_id, ingredient_id):
    db = get_db()
    db.execute("DELETE FROM recipe_items WHERE dish_id = ? AND ingredient_id = ?", (dish_id, ingredient_id))
    db.commit()
    return redirect(url_for("inv.dish", dish_id=dish_id))


@bp.post("/dishes/<int:dish_id>/toggle")
def toggle_dish(dish_id):
    _get("dishes", dish_id)
    db = get_db()
    db.execute("UPDATE dishes SET active = 1 - active WHERE id = ?", (dish_id,))
    db.commit()
    return redirect(url_for("inv.dish", dish_id=dish_id))


# sales ---------------------------------------------------------------------

@bp.route("/sales", methods=["GET", "POST"])
def sales():
    db = get_db()
    menu = db.execute(
        "SELECT d.id, d.name, d.price FROM dishes d WHERE d.active = 1"
        " AND EXISTS (SELECT 1 FROM recipe_items r WHERE r.dish_id = d.id) ORDER BY d.name"
    ).fetchall()
    if request.method == "POST":
        items = {}
        try:
            for d in menu:
                qty = forms.integer(f"dish_{d['id']}", required=False)
                if qty:
                    items[d["id"]] = qty
            services.record_sale(db, items)
            flash(f"Recorded {sum(items.values())} portions", "ok")
            return redirect(url_for("inv.sales"))
        except InventoryError as e:
            flash(str(e), "error")
    return render_template("sales.html", menu=menu, portions={p["id"]: p for p in services.max_portions(db)})


# purchase orders -----------------------------------------------------------

@bp.get("/orders")
def orders():
    rows = get_db().execute(
        """
        SELECT p.*, s.name AS supplier, COUNT(l.ingredient_id) AS lines,
               COALESCE(SUM(l.quantity * l.unit_cost), 0) AS total
        FROM purchase_orders p JOIN suppliers s ON s.id = p.supplier_id
        LEFT JOIN po_lines l ON l.po_id = p.id
        GROUP BY p.id ORDER BY p.id DESC
        """
    ).fetchall()
    return render_template("orders.html", orders=rows)


@bp.post("/orders/generate")
def generate_orders():
    created, skipped = services.draft_purchase_orders(get_db())
    if created:
        flash(f"Created {len(created)} draft order(s)", "ok")
    else:
        flash("Nothing to order: every item is above its reorder level or already on order", "ok")
    if skipped:
        flash(f"No supplier set for: {', '.join(skipped)}", "error")
    return redirect(url_for("inv.orders"))


@bp.get("/orders/<int:po_id>")
def order(po_id):
    db = get_db()
    po = db.execute(
        "SELECT p.*, s.name AS supplier, s.phone, s.email FROM purchase_orders p"
        " JOIN suppliers s ON s.id = p.supplier_id WHERE p.id = ?", (po_id,)
    ).fetchone()
    if po is None:
        abort(404)
    lines = db.execute(
        "SELECT l.*, i.name, i.unit, i.stock FROM po_lines l JOIN ingredients i ON i.id = l.ingredient_id"
        " WHERE l.po_id = ? ORDER BY i.name", (po_id,)
    ).fetchall()
    return render_template("order.html", po=po, lines=lines,
                           total=sum(line["quantity"] * line["unit_cost"] for line in lines))


@bp.post("/orders/<int:po_id>/status")
def order_status(po_id):
    try:
        services.set_po_status(get_db(), po_id, request.form.get("status", ""))
        flash("Order updated", "ok")
    except InventoryError as e:
        flash(str(e), "error")
    return redirect(url_for("inv.order", po_id=po_id))


# history -------------------------------------------------------------------

@bp.get("/movements")
def movements():
    reason = request.args.get("reason")
    sql = ("SELECT m.*, i.name, i.unit FROM stock_movements m JOIN ingredients i ON i.id = m.ingredient_id")
    params = []
    if reason in ("sale", "purchase", "waste", "count"):
        sql += " WHERE m.reason = ?"
        params.append(reason)
    rows = get_db().execute(sql + " ORDER BY m.id DESC LIMIT 200", params).fetchall()
    return render_template("movements.html", movements=rows, reason=reason)
