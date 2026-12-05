#!/usr/bin/env python3
"""Ticket Management System — support tickets, assignments,
priorities and resolution workflows.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_tickets`` / ``save_tickets`` plus
``create_ticket``, ``assign_ticket``, ``set_status``,
``set_priority`` and ``add_comment``). They raise
:class:`TicketError` on bad input or a missing ticket instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print the
results. ``app.py`` does the same for HTTP requests.

Tickets move through ``open`` -> ``in-progress`` -> ``resolved`` ->
``closed`` (a closed ticket can be reopened to ``open``). Comments
keep a running resolution history on each ticket.

Data is stored in ``tickets.json`` next to this file.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "tickets.json")

CATEGORIES = ("bug", "feature", "billing", "account", "other")
PRIORITIES = ("low", "medium", "high", "urgent")
STATUSES = ("open", "in-progress", "resolved", "closed")
# Allowed next statuses for each current status.
ALLOWED_TRANSITIONS = {
    "open": ("in-progress", "resolved", "closed"),
    "in-progress": ("resolved", "closed", "open"),
    "resolved": ("closed", "open"),
    "closed": ("open",),
}


class TicketError(ValueError):
    """Raised when a ticket operation is invalid (bad input, missing ticket)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_tickets() -> list[dict]:
    """Load all tickets from :data:`DATA_FILE`.

    Returns an empty list when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty list.", file=sys.stderr)
            return []
    return data if isinstance(data, list) else []


def save_tickets(tickets: list[dict]) -> None:
    """Persist ``tickets`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(tickets, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O)
# ---------------------------------------------------------------------------

def next_id(tickets: list[dict]) -> int:
    """Return the next free ticket id."""
    return max((t["id"] for t in tickets), default=0) + 1


def find_ticket(tickets: list[dict], ticket_id: int) -> dict | None:
    """Return the ticket with ``ticket_id``, or ``None``."""
    for ticket in tickets:
        if ticket["id"] == ticket_id:
            return ticket
    return None


def status_badge(status: str) -> str:
    """Return the CSS badge class for a ticket ``status``."""
    return {"open": "red", "in-progress": "amber", "resolved": "green",
            "closed": "gray"}.get(status, "gray")


def priority_badge(priority: str) -> str:
    """Return the CSS badge class for a ticket ``priority``."""
    return {"low": "gray", "medium": "indigo", "high": "amber",
            "urgent": "red"}.get(priority, "gray")


# ---------------------------------------------------------------------------
# Service operations
# ---------------------------------------------------------------------------

def create_ticket(title: str, description: str,
                  priority: str = "medium", category: str = "other",
                  reporter: str = "") -> dict:
    """Create a ticket, persist it and return it.

    Raises :class:`TicketError` when the title or description is
    blank, or the priority/category is unknown.
    """
    title, description = title.strip(), description.strip()
    if not title:
        raise TicketError("Ticket title is required.")
    if not description:
        raise TicketError("Description is required.")
    if priority not in PRIORITIES:
        raise TicketError(f"Invalid priority {priority!r}: expected one "
                          f"of {', '.join(PRIORITIES)}.")
    if category not in CATEGORIES:
        raise TicketError(f"Invalid category {category!r}: expected one "
                          f"of {', '.join(CATEGORIES)}.")
    tickets = load_tickets()
    ticket = {
        "id": next_id(tickets),
        "title": title,
        "description": description,
        "priority": priority,
        "category": category,
        "reporter": reporter.strip(),
        "status": "open",
        "assignee": "",
        "created": date.today().isoformat(),
        "resolved_on": None,
        "comments": [],
    }
    tickets.append(ticket)
    save_tickets(tickets)
    return ticket


def _get_ticket(ticket_id: int) -> tuple[list[dict], dict]:
    """Load the store and return ``(tickets, ticket)``.

    Raises :class:`TicketError` when the ticket is missing.
    """
    tickets = load_tickets()
    ticket = find_ticket(tickets, ticket_id)
    if ticket is None:
        raise TicketError(f"No ticket with id {ticket_id}.")
    return tickets, ticket


def assign_ticket(ticket_id: int, assignee: str) -> dict:
    """Assign a ticket to a support agent and return it.

    Raises :class:`TicketError` on a missing ticket or a blank
    assignee name.
    """
    assignee = assignee.strip()
    if not assignee:
        raise TicketError("Assignee name is required.")
    tickets, ticket = _get_ticket(ticket_id)
    ticket["assignee"] = assignee
    save_tickets(tickets)
    return ticket


def set_status(ticket_id: int, new_status: str) -> dict:
    """Move a ticket to ``new_status`` and return it.

    Only the transitions in :data:`ALLOWED_TRANSITIONS` are allowed
    (e.g. a closed ticket can only be reopened). Resolving stamps
    today's date; reopening clears it. Raises :class:`TicketError`
    on a missing ticket, an unknown status, or a disallowed
    transition.
    """
    if new_status not in STATUSES:
        raise TicketError(f"Invalid status {new_status!r}: expected one "
                          f"of {', '.join(STATUSES)}.")
    tickets, ticket = _get_ticket(ticket_id)
    current = ticket["status"]
    if new_status != current and new_status not in ALLOWED_TRANSITIONS[current]:
        raise TicketError(
            f"Cannot move ticket [{ticket_id}] from {current!r} to "
            f"{new_status!r}.")
    ticket["status"] = new_status
    if new_status == "resolved":
        ticket["resolved_on"] = date.today().isoformat()
    elif new_status == "open":
        ticket["resolved_on"] = None
    save_tickets(tickets)
    return ticket


def set_priority(ticket_id: int, priority: str) -> dict:
    """Change a ticket's priority and return it.

    Raises :class:`TicketError` on a missing ticket or an unknown
    priority.
    """
    if priority not in PRIORITIES:
        raise TicketError(f"Invalid priority {priority!r}: expected one "
                          f"of {', '.join(PRIORITIES)}.")
    tickets, ticket = _get_ticket(ticket_id)
    ticket["priority"] = priority
    save_tickets(tickets)
    return ticket


def add_comment(ticket_id: int, author: str, text: str) -> dict:
    """Add a comment to a ticket's resolution history and return it.

    Raises :class:`TicketError` on a missing ticket or blank
    author/text.
    """
    author, text = author.strip(), text.strip()
    if not author:
        raise TicketError("Comment author is required.")
    if not text:
        raise TicketError("Comment text is required.")
    tickets, ticket = _get_ticket(ticket_id)
    comment = {
        "author": author,
        "text": text,
        "date": date.today().isoformat(),
    }
    ticket["comments"].append(comment)
    save_tickets(tickets)
    return comment


def list_tickets(status: str | None = None,
                 priority: str | None = None) -> list[dict]:
    """Return tickets (optionally filtered by status/priority), newest
    first, each decorated with badge classes."""
    if status is not None and status not in STATUSES:
        raise TicketError(f"Invalid status {status!r}: expected one of "
                          f"{', '.join(STATUSES)}.")
    if priority is not None and priority not in PRIORITIES:
        raise TicketError(f"Invalid priority {priority!r}: expected one "
                          f"of {', '.join(PRIORITIES)}.")
    rows = load_tickets()
    if status is not None:
        rows = [t for t in rows if t["status"] == status]
    if priority is not None:
        rows = [t for t in rows if t["priority"] == priority]
    rows.sort(key=lambda t: t["id"], reverse=True)
    return [{**t, "status_badge": status_badge(t["status"]),
             "priority_badge": priority_badge(t["priority"])} for t in rows]


def get_ticket(ticket_id: int) -> dict:
    """Return one ticket, decorated with badge classes.

    Raises :class:`TicketError` when the ticket is missing.
    """
    _tickets, ticket = _get_ticket(ticket_id)
    return {**ticket,
            "status_badge": status_badge(ticket["status"]),
            "priority_badge": priority_badge(ticket["priority"])}


def stats() -> dict:
    """Return dashboard counts per status, plus totals and the number
    of high/urgent tickets still open."""
    tickets = load_tickets()
    counts = {s: sum(1 for t in tickets if t["status"] == s)
              for s in STATUSES}
    counts["total"] = len(tickets)
    counts["unresolved"] = counts["open"] + counts["in-progress"]
    counts["high_priority"] = sum(
        1 for t in tickets
        if t["priority"] in ("high", "urgent")
        and t["status"] in ("open", "in-progress"))
    return counts


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def _err(exc: TicketError) -> int:
    """Print a service error to stderr and return exit code 1."""
    print(f"Error: {exc}", file=sys.stderr)
    return 1


def cmd_create(args: argparse.Namespace) -> int:
    """Create a ticket from parsed CLI arguments."""
    try:
        ticket = create_ticket(args.title, args.description, args.priority,
                               args.category, args.reporter)
    except TicketError as exc:
        return _err(exc)
    print(f"Created ticket [{ticket['id']}] {ticket['title']!r} "
          f"({ticket['category']}, priority {ticket['priority']}).")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List tickets from parsed CLI arguments."""
    try:
        rows = list_tickets(args.status, args.priority)
    except TicketError as exc:
        return _err(exc)
    if not rows:
        print("No tickets found.")
        return 0
    for t in rows:
        print(f"[{t['id']}] {t['title']} — {t['category']}, "
              f"{t['priority']} [{t['status']}]"
              + (f" — assigned to {t['assignee']}" if t["assignee"] else "")
              + (f" — reported by {t['reporter']}" if t["reporter"] else "")
              + f" — created {t['created']}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    """Show one ticket from parsed CLI arguments."""
    try:
        t = get_ticket(args.id)
    except TicketError as exc:
        return _err(exc)
    print(f"[{t['id']}] {t['title']}")
    print(f"    Category: {t['category']} | Priority: {t['priority']} | "
          f"Status: {t['status']}")
    print(f"    Reporter: {t['reporter'] or '-'} | Assignee: "
          f"{t['assignee'] or '-'} | Created: {t['created']}"
          + (f" | Resolved: {t['resolved_on']}" if t["resolved_on"] else ""))
    print(f"    {t['description']}")
    for comment in t["comments"]:
        print(f"    [{comment['date']}] {comment['author']}: "
              f"{comment['text']}")
    return 0


def cmd_assign(args: argparse.Namespace) -> int:
    """Assign a ticket from parsed CLI arguments."""
    try:
        ticket = assign_ticket(args.id, args.assignee)
    except TicketError as exc:
        return _err(exc)
    print(f"Assigned ticket [{ticket['id']}] to {ticket['assignee']}.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Change a ticket's status from parsed CLI arguments."""
    try:
        ticket = set_status(args.id, args.status)
    except TicketError as exc:
        return _err(exc)
    print(f"Ticket [{ticket['id']}] is now {ticket['status']}.")
    return 0


def cmd_priority(args: argparse.Namespace) -> int:
    """Change a ticket's priority from parsed CLI arguments."""
    try:
        ticket = set_priority(args.id, args.priority)
    except TicketError as exc:
        return _err(exc)
    print(f"Ticket [{ticket['id']}] priority is now "
          f"{ticket['priority']}.")
    return 0


def cmd_comment(args: argparse.Namespace) -> int:
    """Add a comment from parsed CLI arguments."""
    try:
        add_comment(args.id, args.author, args.text)
    except TicketError as exc:
        return _err(exc)
    print(f"Added a comment to ticket [{args.id}].")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Show dashboard statistics from parsed CLI arguments."""
    s = stats()
    print(f"Total: {s['total']} | Open: {s['open']} | In progress: "
          f"{s['in-progress']} | Resolved: {s['resolved']} | Closed: "
          f"{s['closed']} | High priority open: {s['high_priority']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="ticket.py",
        description="Ticket Management System — support tickets, "
                    "assignments, priorities and resolution workflows.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="Create a ticket.")
    p.add_argument("title", help="Short title.")
    p.add_argument("description", help="What is wrong, in detail.")
    p.add_argument("--priority", choices=PRIORITIES, default="medium",
                   help="Priority (default: medium).")
    p.add_argument("--category", choices=CATEGORIES, default="other",
                   help="Category (default: other).")
    p.add_argument("--reporter", default="",
                   help="Who reported it (optional).")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("list", help="List tickets.")
    p.add_argument("--status", choices=STATUSES, help="Filter by status.")
    p.add_argument("--priority", choices=PRIORITIES,
                   help="Filter by priority.")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="Show one ticket in detail.")
    p.add_argument("id", type=int, help="Ticket id.")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("assign", help="Assign a ticket to an agent.")
    p.add_argument("id", type=int, help="Ticket id.")
    p.add_argument("assignee", help="Agent's name.")
    p.set_defaults(func=cmd_assign)

    p = sub.add_parser("status", help="Change a ticket's status.")
    p.add_argument("id", type=int, help="Ticket id.")
    p.add_argument("status", choices=STATUSES, help="New status.")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("priority", help="Change a ticket's priority.")
    p.add_argument("id", type=int, help="Ticket id.")
    p.add_argument("priority", choices=PRIORITIES, help="New priority.")
    p.set_defaults(func=cmd_priority)

    p = sub.add_parser("comment", help="Add a comment to a ticket.")
    p.add_argument("id", type=int, help="Ticket id.")
    p.add_argument("author", help="Your name.")
    p.add_argument("text", help="Comment text.")
    p.set_defaults(func=cmd_comment)

    p = sub.add_parser("stats", help="Show dashboard statistics.")
    p.set_defaults(func=cmd_stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
