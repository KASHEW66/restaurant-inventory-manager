import os

from flask import Flask, render_template

from . import db, forms
from .views import bp


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or "dev-only-change-me",
        DATABASE=os.environ.get("INVENTORY_DB_PATH") or os.path.join(app.instance_path, "inventory.sqlite"),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    app.before_request(forms.check_csrf)
    app.jinja_env.globals["csrf_token"] = forms.csrf_token
    app.register_blueprint(bp)

    @app.template_filter("qty")
    def fmt_qty(value, unit):
        if unit in ("g", "ml") and abs(value) >= 1000:
            big = {"g": "kg", "ml": "L"}[unit]
            return f"{value / 1000:,.2f} {big}".replace(".00 ", " ")
        return f"{value:,} {unit}"

    @app.template_filter("inr")
    def fmt_inr(value):
        return f"₹{value:,.2f}"

    @app.errorhandler(404)
    def not_found(err):
        return render_template("error.html", message="Page not found"), 404

    @app.errorhandler(400)
    def bad_request(err):
        return render_template("error.html", message=err.description), 400

    return app
