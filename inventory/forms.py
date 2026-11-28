"""Small helpers for reading and validating HTML form input."""
import re
import secrets

from flask import abort, request, session

from .services import InventoryError

UNITS = ("g", "ml", "pcs")


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(24)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("_csrf", "")
        if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Form expired, reload the page and try again")


def text(name, required=True, max_len=80):
    value = request.form.get(name, "").strip()
    if required and not value:
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} is required")
    if len(value) > max_len:
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} is too long")
    return value


def integer(name, minimum=0, required=True):
    raw = request.form.get(name, "").strip()
    if not raw and not required:
        return None
    if not re.fullmatch(r"-?\d+", raw):
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} must be a whole number")
    value = int(raw)
    if minimum is not None and value < minimum:
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} must be at least {minimum}")
    return value


def money(name, allow_zero=True):
    raw = request.form.get(name, "").strip()
    try:
        value = round(float(raw), 4)
    except ValueError:
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} must be a number")
    if value != value or value < 0 or (value == 0 and not allow_zero) or value > 1_000_000:
        raise InventoryError(f"{name.replace('_', ' ').capitalize()} is out of range")
    return value


def unit(name="unit"):
    value = request.form.get(name, "")
    if value not in UNITS:
        raise InventoryError("Unit must be g, ml or pcs")
    return value
