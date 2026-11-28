from conftest import ids, stock


def test_pages_render(client, db):
    pages = ["/", "/ingredients", "/ingredients/new", "/dishes", "/sales", "/orders", "/suppliers", "/movements",
             "/movements?reason=sale", f"/ingredients/{ids(db, 'ingredients')['Paneer']}",
             f"/dishes/{ids(db, 'dishes')['Dal Tadka']}"]
    for url in pages:
        assert client.get(url).status_code == 200, url


def test_dashboard_shows_low_stock(client):
    html = client.get("/").get_data(as_text=True)
    assert "Kasuri methi" in html and "Running low" in html


def test_missing_pages_404(client):
    assert client.get("/ingredients/9999").status_code == 404
    assert client.get("/orders/9999").status_code == 404


def test_post_without_csrf_rejected(client):
    resp = client.post("/suppliers", {"name": "Sneaky"}, csrf=False)
    assert resp.status_code == 400


def test_record_sale_form(client, db):
    dal = ids(db, "dishes")["Dal Tadka"]
    before = stock(db, "Toor dal")
    resp = client.post("/sales", {f"dish_{dal}": "4"}, follow_redirects=True)
    assert "Recorded 4 portions" in resp.get_data(as_text=True)
    assert stock(db, "Toor dal") == before - 360


def test_record_sale_shows_shortage(client, db):
    dal = ids(db, "dishes")["Dal Tadka"]
    resp = client.post("/sales", {f"dish_{dal}": "500"})
    html = resp.get_data(as_text=True)
    assert "Not enough stock" in html and "Coriander" in html


def test_bad_number_in_form(client, db):
    dal = ids(db, "dishes")["Dal Tadka"]
    html = client.post("/sales", {f"dish_{dal}": "2.5"}).get_data(as_text=True)
    assert "whole number" in html


def test_add_ingredient_and_duplicate(client, db):
    form = {"name": "Saffron", "unit": "g", "stock": "20", "reorder_level": "5", "par_level": "30",
            "unit_cost": "250", "supplier_id": ""}
    resp = client.post("/ingredients/new", form, follow_redirects=True)
    assert "Added Saffron" in resp.get_data(as_text=True)
    assert stock(db, "Saffron") == 20
    dup = client.post("/ingredients/new", form).get_data(as_text=True)
    assert "already exists" in dup


def test_par_below_reorder_rejected(client):
    form = {"name": "Salt", "unit": "g", "stock": "0", "reorder_level": "500", "par_level": "100", "unit_cost": "0.02"}
    assert "Par level" in client.post("/ingredients/new", form).get_data(as_text=True)


def test_adjust_stock_form(client, db):
    item = ids(db, "ingredients")["Onion"]
    before = stock(db, "Onion")
    client.post(f"/ingredients/{item}/adjust", {"reason": "waste", "quantity": "300", "note": "rotten"})
    assert stock(db, "Onion") == before - 300
    client.post(f"/ingredients/{item}/adjust", {"reason": "count", "quantity": "1000"})
    assert stock(db, "Onion") == 1000


def test_recipe_editing(client, db):
    dish = ids(db, "dishes")["Jeera Rice"]
    ghee = client.post("/ingredients/new", {"name": "Ghee", "unit": "g", "stock": "1000", "reorder_level": "0",
                                            "par_level": "0", "unit_cost": "0.6"})
    assert ghee.status_code == 302
    ghee_id = ids(db, "ingredients")["Ghee"]
    client.post(f"/dishes/{dish}/recipe", {"ingredient_id": str(ghee_id), "quantity": "10"})
    assert db.execute("SELECT quantity FROM recipe_items WHERE dish_id=? AND ingredient_id=?",
                      (dish, ghee_id)).fetchone()[0] == 10
    client.post(f"/dishes/{dish}/recipe/{ghee_id}/delete")
    assert db.execute("SELECT COUNT(*) FROM recipe_items WHERE dish_id=? AND ingredient_id=?",
                      (dish, ghee_id)).fetchone()[0] == 0


def test_order_workflow_through_ui(client, db):
    client.post("/orders/generate", follow_redirects=True)
    po = db.execute("SELECT id FROM purchase_orders ORDER BY id LIMIT 1").fetchone()[0]
    assert client.get(f"/orders/{po}").status_code == 200
    client.post(f"/orders/{po}/status", {"status": "sent"})
    client.post(f"/orders/{po}/status", {"status": "received"})
    assert db.execute("SELECT status FROM purchase_orders WHERE id = ?", (po,)).fetchone()[0] == "received"
    html = client.post(f"/orders/{po}/status", {"status": "sent"}, follow_redirects=True).get_data(as_text=True)
    assert "Can&#39;t change a received order" in html
