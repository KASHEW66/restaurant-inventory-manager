# restaurant-inventory-manager

A web app for tracking kitchen stock in a small restaurant. Recipes are linked to
ingredients, so recording what was sold automatically deducts the right amounts. The
dashboard shows what's running low, how many portions of each dish can still be made,
and drafts purchase orders to suppliers.

Most small kitchens track stock on paper or in a spreadsheet that's out of date by
lunchtime. This tool answers the questions that come up every day: *what do we need to
order, can we get through tonight's service, and which dishes actually make money?*

![Dashboard](docs/dashboard.png)

## Features

- **Ingredients**: stock in grams, millilitres or pieces, with reorder level, par level,
  cost and supplier
- **Recipes**: per-portion quantities for each dish, with food cost and margin calculated
  from current prices
- **Sales**: enter portions sold (from a POS report or end of service). All ingredients
  are deducted in one transaction, and if any would go negative, nothing is deducted and
  the shortfall is shown.
- **Waste and stock counts**: log spoilage, or enter a physical count. The difference is
  recorded, not silently overwritten.
- **Portions available**: for each dish, how many more can be made and which ingredient
  runs out first
- **Purchase orders**: one click drafts a PO per supplier for everything at or below reorder
  level, topped up to par. Items already on an open order are skipped. Orders move through
  draft → sent → received, and receiving adds the stock and updates unit costs.
- **Audit trail**: every stock change is a movement row (sale, purchase, waste, count) with
  a note
- CSRF protection on every form, server-side validation, and friendly error messages

| Menu costing | Recording sales |
|---|---|
| ![Menu](docs/menu.png) | ![Sales](docs/sales.png) |

## Tech stack

| | |
|---|---|
| Backend | Python 3.11+, Flask 3 |
| Database | SQLite, with foreign keys and CHECK constraints doing part of the validation |
| Frontend | Server-rendered Jinja templates, plain CSS, no JavaScript |
| Testing | pytest |

## Project structure

```
restaurant-inventory-manager/
├── inventory/
│   ├── __init__.py        # app factory, template filters, error pages
│   ├── schema.sql
│   ├── db.py              # connection + `init-db` / `seed-demo` commands
│   ├── services.py        # stock logic: sales, adjustments, POs, costing (no Flask imports)
│   ├── views.py           # routes
│   ├── forms.py           # form parsing, validation, CSRF
│   ├── seed.py            # demo kitchen: 16 ingredients, 6 dishes, 4 suppliers
│   ├── templates/
│   └── static/style.css
├── tests/
├── docs/                  # screenshots
└── requirements.txt
```

The business rules in `services.py` take a database connection and know nothing about HTTP,
which keeps them easy to test and reuse (for a CLI or a POS integration, say).

## Getting started

```bash
git clone https://github.com/KASHEW66/restaurant-inventory-manager.git
cd restaurant-inventory-manager
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # set SECRET_KEY to a long random string

flask --app inventory seed-demo   # or `init-db` for an empty kitchen
flask --app inventory run
```

Open http://localhost:5000.

## Design notes

- **Whole units only.** Stock is stored as integer grams, millilitres or pieces, so repeated
  deductions never drift (no `0.30000000000000004 kg` of butter). The UI shows kg and L for
  large values.
- **All-or-nothing sales.** A sale of several dishes is checked against total ingredient
  demand first. Butter used by both the paneer dish and the roti is summed before checking.
- **Database-level guards.** `CHECK (stock >= 0)` means even a bug in the app can't produce
  negative stock. The service layer catches it and reports it properly.
- **PO state machine.** Only valid transitions are allowed (a received order can't be
  cancelled), and receiving is the only path that adds purchased stock.

## Tests

```bash
pytest
```

23 tests: the service layer (sales arithmetic, shared ingredients, rollback on shortage,
waste sign handling, stock counts, portion limits, food cost, the full PO lifecycle) and
the web layer (every page renders, CSRF rejection, form validation messages, duplicate
names, recipe editing, PO workflow through the UI).

## Possible improvements

- Login with roles (kitchen staff can record sales and waste, the manager approves orders)
- Import sales directly from a POS export (CSV)
- Ingredient batches with expiry dates and FIFO usage
- Usage-based reorder levels, using average daily consumption × supplier lead time
- Email or WhatsApp a PO straight to the supplier

## License

MIT
