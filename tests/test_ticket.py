"""Unit tests for the Ticket Management System service layer
(ticket.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``ticket.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``tickets.json``.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

import ticket


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(ticket, "DATA_FILE", str(tmp_path / "tickets.json"))


def _create(title="Login page crashes", priority="high"):
    """Create a standard bug ticket and return it."""
    return ticket.create_ticket(
        title, "The login page shows a blank screen after submitting.",
        priority=priority, category="bug", reporter="Ayesha Khan")


def test_create_ticket_defaults():
    """A new ticket is open, unassigned and dated today."""
    t = _create()
    assert t["id"] == 1
    assert t["status"] == "open"
    assert t["assignee"] == ""
    assert t["comments"] == []
    assert t["created"] == date.today().isoformat()


def test_create_ticket_rejects_bad_input():
    """Blank titles/descriptions and unknown priority/category fail."""
    with pytest.raises(ticket.TicketError, match="title is required"):
        ticket.create_ticket("  ", "Something broke.")
    with pytest.raises(ticket.TicketError, match="Description"):
        ticket.create_ticket("Title", "   ")
    with pytest.raises(ticket.TicketError, match="Invalid priority"):
        ticket.create_ticket("Title", "Desc", priority="critical")
    with pytest.raises(ticket.TicketError, match="Invalid category"):
        ticket.create_ticket("Title", "Desc", category="aliens")


def test_status_workflow_and_allowed_transitions():
    """Tickets move open -> in-progress -> resolved -> closed, and a
    closed ticket can only be reopened."""
    _create()
    assert ticket.set_status(1, "in-progress")["status"] == "in-progress"
    resolved = ticket.set_status(1, "resolved")
    assert resolved["status"] == "resolved"
    assert resolved["resolved_on"] == date.today().isoformat()
    assert ticket.set_status(1, "closed")["status"] == "closed"
    with pytest.raises(ticket.TicketError, match="Cannot move"):
        ticket.set_status(1, "resolved")
    reopened = ticket.set_status(1, "open")
    assert reopened["status"] == "open"
    assert reopened["resolved_on"] is None


def test_status_rejects_unknown_status_and_missing_ticket():
    """Unknown statuses and missing tickets are refused."""
    with pytest.raises(ticket.TicketError, match="Invalid status"):
        ticket.set_status(1, "waiting")
    _create()
    with pytest.raises(ticket.TicketError, match="No ticket"):
        ticket.set_status(9, "resolved")


def test_set_priority():
    """Priority changes work and validate the new value."""
    _create()
    assert ticket.set_priority(1, "urgent")["priority"] == "urgent"
    with pytest.raises(ticket.TicketError, match="Invalid priority"):
        ticket.set_priority(1, "critical")
    with pytest.raises(ticket.TicketError, match="No ticket"):
        ticket.set_priority(9, "low")


def test_assign_ticket():
    """Assigning stores the agent's name."""
    _create()
    assert ticket.assign_ticket(1, "Sara Support")["assignee"] \
        == "Sara Support"
    with pytest.raises(ticket.TicketError, match="Assignee"):
        ticket.assign_ticket(1, "   ")
    with pytest.raises(ticket.TicketError, match="No ticket"):
        ticket.assign_ticket(9, "Sara Support")


def test_add_comment_keeps_history():
    """Comments append to the ticket's history in order."""
    _create()
    ticket.add_comment(1, "Sara Support", "Reproduced on Chrome.")
    ticket.add_comment(1, "Ayesha Khan", "Thanks for the update.")
    t = ticket.get_ticket(1)
    assert [c["text"] for c in t["comments"]] == ["Reproduced on Chrome.",
                                                  "Thanks for the update."]
    with pytest.raises(ticket.TicketError, match="Comment text"):
        ticket.add_comment(1, "Sara", "   ")
    with pytest.raises(ticket.TicketError, match="No ticket"):
        ticket.add_comment(9, "Sara", "Hello")


def test_list_filters_and_badges():
    """Status/priority filters work, and rows carry badge classes."""
    _create(priority="high")
    ticket.create_ticket("Add dark mode", "Please add dark mode.",
                         priority="low", category="feature")
    assert len(ticket.list_tickets(status="open")) == 2
    assert len(ticket.list_tickets(priority="low")) == 1
    assert ticket.list_tickets(status="resolved") == []
    row = ticket.list_tickets()[0]
    assert row["status_badge"] == "red"
    assert row["priority_badge"] == "gray"  # the low-priority one is first
    with pytest.raises(ticket.TicketError, match="Invalid status"):
        ticket.list_tickets(status="weird")
    with pytest.raises(ticket.TicketError, match="Invalid priority"):
        ticket.list_tickets(priority="weird")


def test_stats_counts():
    """Stats count tickets per status plus high-priority open ones."""
    _create(priority="high")
    ticket.create_ticket("Add dark mode", "Please add dark mode.",
                         priority="low", category="feature")
    ticket.set_status(2, "resolved")
    stats = ticket.stats()
    assert stats["total"] == 2
    assert stats["open"] == 1
    assert stats["resolved"] == 1
    assert stats["unresolved"] == 1
    assert stats["high_priority"] == 1


def test_load_tickets_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted tickets.json starts empty instead of crashing."""
    bad_file = tmp_path / "tickets.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(ticket, "DATA_FILE", str(bad_file))
    assert ticket.load_tickets() == []
    assert ticket.list_tickets() == []


def test_save_and_load_round_trip():
    """Saved tickets load back exactly."""
    _create()
    stored = json.loads(open(ticket.DATA_FILE, encoding="utf-8").read())
    assert stored[0]["title"] == "Login page crashes"
    assert ticket.list_tickets()[0]["title"] == "Login page crashes"
