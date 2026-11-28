import re

import pytest

from inventory import create_app
from inventory.db import get_db, init_db
from inventory.seed import seed


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.sqlite"), "SECRET_KEY": "test"})
    with app.app_context():
        init_db()
        seed(get_db())
    return app


@pytest.fixture
def db(app):
    with app.app_context():
        yield get_db()


class FormClient:
    """Test client that picks up the CSRF token like a browser would."""

    def __init__(self, client):
        self.client = client
        self.token = None

    def get(self, url, **kw):
        resp = self.client.get(url, **kw)
        m = re.search(r'name="_csrf" value="([^"]+)"', resp.get_data(as_text=True))
        if m:
            self.token = m.group(1)
        return resp

    def post(self, url, data=None, csrf=True, **kw):
        data = dict(data or {})
        if csrf:
            if self.token is None:
                self.get("/")
            data["_csrf"] = self.token
        return self.client.post(url, data=data, **kw)


@pytest.fixture
def client(app):
    return FormClient(app.test_client())


def ids(db, table):
    return {r["name"]: r["id"] for r in db.execute(f"SELECT id, name FROM {table}")}


def stock(db, name):
    return db.execute("SELECT stock FROM ingredients WHERE name = ?", (name,)).fetchone()[0]
