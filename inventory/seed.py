"""Demo data: a small North Indian restaurant kitchen."""

SUPPLIERS = [
    ("Sharma Vegetables", "98100 11223", "orders@sharmaveg.example"),
    ("Fresh Dairy Co.", "98100 44556", "sales@freshdairy.example"),
    ("City Meats", "98100 77889", "city.meats@example.com"),
    ("Metro Wholesale", "98100 99001", "metro.orders@example.com"),
]

# name, unit, stock, reorder, par, cost per unit (₹), supplier index
INGREDIENTS = [
    ("Onion", "g", 18000, 5000, 20000, 0.035, 0),
    ("Tomato", "g", 6000, 5000, 15000, 0.04, 0),
    ("Ginger-garlic paste", "g", 1500, 1000, 3000, 0.18, 0),
    ("Green chilli", "g", 700, 300, 1000, 0.08, 0),
    ("Coriander", "g", 250, 300, 1000, 0.1, 0),
    ("Paneer", "g", 2500, 3000, 8000, 0.38, 1),
    ("Butter", "g", 3000, 1500, 5000, 0.52, 1),
    ("Fresh cream", "ml", 1200, 1000, 4000, 0.22, 1),
    ("Curd", "g", 4000, 2000, 6000, 0.07, 1),
    ("Chicken (boneless)", "g", 9000, 4000, 12000, 0.32, 2),
    ("Basmati rice", "g", 22000, 10000, 30000, 0.11, 3),
    ("Toor dal", "g", 6000, 3000, 10000, 0.14, 3),
    ("Wheat flour", "g", 15000, 8000, 25000, 0.04, 3),
    ("Garam masala", "g", 600, 200, 1000, 0.9, 3),
    ("Cooking oil", "ml", 7000, 4000, 15000, 0.15, 3),
    ("Kasuri methi", "g", 90, 100, 300, 1.2, 3),
]

# dish, price, [(ingredient, qty)]
DISHES = [
    ("Paneer Butter Masala", 280, [("Paneer", 150), ("Butter", 30), ("Fresh cream", 40), ("Tomato", 150),
                                   ("Onion", 60), ("Ginger-garlic paste", 15), ("Garam masala", 4),
                                   ("Kasuri methi", 2)]),
    ("Butter Chicken", 340, [("Chicken (boneless)", 200), ("Butter", 35), ("Fresh cream", 50), ("Tomato", 160),
                             ("Ginger-garlic paste", 20), ("Curd", 50), ("Garam masala", 5), ("Kasuri methi", 2)]),
    ("Dal Tadka", 180, [("Toor dal", 90), ("Onion", 50), ("Tomato", 60), ("Ginger-garlic paste", 10),
                        ("Green chilli", 5), ("Cooking oil", 20), ("Coriander", 5)]),
    ("Chicken Biryani", 320, [("Basmati rice", 180), ("Chicken (boneless)", 180), ("Onion", 120), ("Curd", 60),
                              ("Ginger-garlic paste", 15), ("Garam masala", 6), ("Cooking oil", 30),
                              ("Coriander", 8)]),
    ("Jeera Rice", 140, [("Basmati rice", 160), ("Cooking oil", 10), ("Coriander", 3)]),
    ("Butter Roti", 30, [("Wheat flour", 60), ("Butter", 5)]),
]


def seed(db):
    for s in SUPPLIERS:
        db.execute("INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)", s)
    supplier_ids = [r[0] for r in db.execute("SELECT id FROM suppliers ORDER BY id")]

    ids = {}
    for name, unit, stock, reorder, par, cost, sup in INGREDIENTS:
        ids[name] = db.execute(
            "INSERT INTO ingredients (name, unit, stock, reorder_level, par_level, unit_cost, supplier_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, unit, stock, reorder, par, cost, supplier_ids[sup]),
        ).lastrowid
        db.execute(
            "INSERT INTO stock_movements (ingredient_id, change, reason, note) VALUES (?, ?, 'count', 'opening stock')",
            (ids[name], stock),
        )

    for name, price, items in DISHES:
        dish_id = db.execute("INSERT INTO dishes (name, price) VALUES (?, ?)", (name, price)).lastrowid
        db.executemany(
            "INSERT INTO recipe_items (dish_id, ingredient_id, quantity) VALUES (?, ?, ?)",
            [(dish_id, ids[i], q) for i, q in items],
        )
    db.commit()
