#!/usr/bin/env python3
"""Ticket Management System — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`ticket`, then renders a page or
redirects. All rules (validation, ids, sorting, statuses) live in
``ticket.py``; nothing about the domain is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 ticket.py --help
"""

import os
import sys

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ticket as svc

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Ticket Management System"
APP_TAGLINE = "Manage support tickets, assignments, priorities and resolution workflows"


def _fmt(template: str, result: dict) -> str:
    """Fill ``{key}`` placeholders in ``template`` from ``result``."""
    if not isinstance(result, dict):
        return template
    out = template
    for key, value in result.items():
        out = out.replace("{" + str(key) + "}", str(value))
    return out


def _int_field(value: str | None, label: str) -> int:
    """Parse a required whole-number form field.

    Raises the service error on blank or non-numeric input.
    """
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise svc.TicketError(f"{label} must be a whole number.")


def _int_field_opt(value: str | None, label: str) -> int | None:
    """Parse an optional whole-number form field; ``None`` when blank."""
    value = (value or "").strip()
    if not value:
        return None
    return _int_field(value, label)


def _int_list_field(value: str | None, label: str) -> list[int]:
    """Parse a comma-separated list of whole numbers."""
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    try:
        return [int(p) for p in parts]
    except ValueError:
        raise svc.TicketError(f"{label} must be comma-separated whole "
                          "numbers, e.g. 1,2,3.")


def _str_list_field(value: str | None, label: str) -> list[str]:
    """Parse a ``;``-separated list of strings."""
    parts = [p.strip() for p in (value or "").split(";") if p.strip()]
    if not parts:
        raise svc.TicketError(f"{label} is required.")
    return parts


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}



@app.route("/")
def index() -> str:
    """Dashboard: stat cards, forms and tables."""
    status_filter = request.args.get("status") or None
    try:
        stats = svc.stats()
        tickets = svc.list_tickets(status=status_filter)
    except svc.TicketError as exc:
        flash(str(exc), "error")
        stats = {}
        tickets = []
    return render_template("index.html", stats=stats, tickets=tickets, status=status_filter)



@app.route("/ticket/create", methods=["POST"])
def ticket_create() -> str:
    """Create ticket from the dashboard form, then go back."""
    try:
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        priority = request.form.get("priority", "")
        category = request.form.get("category", "")
        reporter = request.form.get("reporter", "")
        result = svc.create_ticket(title=title, description=description, priority=priority, category=category, reporter=reporter)
    except svc.TicketError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Created ticket [{id}] {title}.", result), "success")
    return redirect(url_for("index"))



@app.route("/ticket/<int:record_id>")
def detail(record_id: int) -> str:
    """Show one ticket with its history and actions."""
    try:
        record = svc.get_ticket(record_id)
    except svc.TicketError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    allowed = svc.ALLOWED_TRANSITIONS.get(record["status"], [])
    return render_template("detail.html", record=record,
                           allowed=allowed)


@app.route("/ticket/<int:record_id>/status", methods=["POST"])
def detail_status(record_id: int) -> str:
    """Change the status of one ticket."""
    try:
        result = svc.set_status(record_id,
                                           request.form.get("status", ""))
    except svc.TicketError as exc:
        flash(str(exc), "error")
        return redirect(url_for("detail", record_id=record_id))
    flash(f"Status is now {result['status']}.", "success")
    return redirect(url_for("detail", record_id=record_id))


@app.route("/ticket/<int:record_id>/assign", methods=["POST"])
def detail_assign(record_id: int) -> str:
    """Assign one ticket to someone."""
    try:
        result = svc.assign_ticket(record_id,
                                           request.form.get("assignee", ""))
    except svc.TicketError as exc:
        flash(str(exc), "error")
        return redirect(url_for("detail", record_id=record_id))
    flash(f"Assigned to {result['assignee']}.", "success")
    return redirect(url_for("detail", record_id=record_id))


@app.route("/ticket/<int:record_id>/comment", methods=["POST"])
def detail_comment(record_id: int) -> str:
    """Add a comment to one ticket."""
    try:
        svc.add_comment(record_id,
                                   request.form.get("author", ""),
                                   request.form.get("text", ""))
    except svc.TicketError as exc:
        flash(str(exc), "error")
        return redirect(url_for("detail", record_id=record_id))
    flash("Comment added.", "success")
    return redirect(url_for("detail", record_id=record_id))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
