import pytest

from conftest import ids, stock
from inventory import services
from inventory.services import InsufficientStock, InventoryError


def test_sale_deducts_every_ingredient(db):
    dish = ids(db, "dishes")["Paneer Butter Masala"]
    before = {n: stock(db, n) for n in ("Paneer", "Butter", "Tomato")}
    services.record_sale(db, {dish: 3})
    assert stock(db, "Paneer") == before["Paneer"] - 450
    assert stock(db, "Butter") == before["Butter"] - 90
    assert stock(db, "Tomato") == before["Tomato"] - 450


def test_shared_ingredients_are_summed_across_dishes(db):
    d = ids(db, "dishes")
    before = stock(db, "Butter")
    services.record_sale(db, {d["Paneer Butter Masala"]: 2, d["Butter Roti"]: 10})
    assert stock(db, "Butter") == before - (2 * 30 + 10 * 5)


def test_sale_is_all_or_nothing(db):
    d = ids(db, "dishes")
    paneer_before = stock(db, "Paneer")
    tomato_before = stock(db, "Tomato")
    with pytest.raises(InsufficientStock) as exc:
        services.record_sale(db, {d["Paneer Butter Masala"]: 100})
    assert "Paneer" in str(exc.value)
    assert stock(db, "Paneer") == paneer_before
    assert stock(db, "Tomato") == tomato_before
    assert db.execute("SELECT COUNT(*) FROM stock_movements WHERE reason = 'sale'").fetchone()[0] == 0


def test_sale_validation(db):
    d = ids(db, "dishes")
    with pytest.raises(InventoryError):
        services.record_sale(db, {})
    with pytest.raises(InventoryError):
        services.record_sale(db, {d["Dal Tadka"]: 0})


def test_waste_is_always_negative_and_bounded(db):
    onion = ids(db, "ingredients")["Onion"]
    before = stock(db, "Onion")
    services.adjust_stock(db, onion, 500, "waste", "spoiled")
    assert stock(db, "Onion") == before - 500
    with pytest.raises(InventoryError):
        services.adjust_stock(db, onion, before * 10, "waste")


def test_physical_count_logs_difference(db):
    rice = ids(db, "ingredients")["Basmati rice"]
    before = stock(db, "Basmati rice")
    diff = services.set_counted_stock(db, rice, before - 1200)
    assert diff == -1200
    last = db.execute("SELECT change, reason FROM stock_movements ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(last) == (-1200, "count")


def test_max_portions_and_limiting_ingredient(db):
    portions = {p["name"]: p for p in services.max_portions(db)}
    # Kasuri methi: 90g in stock, 2g per portion -> 45. Paneer: 2500/150 -> 16
    assert portions["Paneer Butter Masala"]["portions"] == 16
    assert portions["Paneer Butter Masala"]["limited_by"] == "Paneer"
    # Coriander 250g at 5g = 50, Toor dal 6000/90 = 66
    assert portions["Dal Tadka"]["portions"] == 50


def test_low_stock_list(db):
    names = {r["name"] for r in services.low_stock(db)}
    assert names == {"Coriander", "Paneer", "Kasuri methi"}


def test_dish_costs(db):
    costs = {c["name"]: c for c in services.dish_costs(db)}
    roti = costs["Butter Roti"]
    assert roti["food_cost"] == pytest.approx(60 * 0.04 + 5 * 0.52)
    assert roti["food_cost_pct"] == pytest.approx(roti["food_cost"] / 30)


def test_purchase_order_flow(db):
    created, skipped = services.draft_purchase_orders(db)
    assert len(created) == 3  # vegetables, dairy, wholesale
    assert skipped == []

    lines = db.execute(
        "SELECT i.name, l.quantity FROM po_lines l JOIN ingredients i ON i.id = l.ingredient_id"
    ).fetchall()
    qty = {r["name"]: r["quantity"] for r in lines}
    assert qty["Paneer"] == 8000 - 2500  # back up to par

    again, _ = services.draft_purchase_orders(db)
    assert again == []  # already on order

    dairy_po = db.execute(
        "SELECT p.id FROM purchase_orders p JOIN suppliers s ON s.id = p.supplier_id WHERE s.name LIKE 'Fresh Dairy%'"
    ).fetchone()[0]
    with pytest.raises(InventoryError):
        services.set_po_status(db, dairy_po, "received")  # must be sent first
    services.set_po_status(db, dairy_po, "sent")
    services.set_po_status(db, dairy_po, "received")
    assert stock(db, "Paneer") == 8000
    with pytest.raises(InventoryError):
        services.set_po_status(db, dairy_po, "cancelled")


def test_item_without_supplier_is_reported(db):
    db.execute("UPDATE ingredients SET supplier_id = NULL WHERE name = 'Coriander'")
    _, skipped = services.draft_purchase_orders(db)
    assert skipped == ["Coriander"]
