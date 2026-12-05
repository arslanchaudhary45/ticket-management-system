# Ticket Management System

Manage support tickets, assignments, priorities and resolution workflows. Support tickets with priorities, assignment to agents, a status workflow and a running comment history until the ticket is resolved and closed.

## Web app

```bash
cd ticket-management-system
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers everything the CLI does: create tickets, filter by status or priority, open a ticket to assign it, change its status or priority, or add a comment. Set the `PORT` environment variable to run on a different port.

## Setup

```bash
cd ticket-management-system
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Requirements

- Python 3.12+
- Flask (for the web app only; see `requirements.txt`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `ticket.py`: ticket creation, status transitions (including disallowed ones), priority changes, assignment, comments, filters and validation errors.

## Architecture

- `ticket.py` — the service layer: rules, validation and storage (typed functions, `TicketError` on bad input). The `cmd_*` functions at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input and call the service. No domain rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design system (same layout, colors and components as the other projects).
- `tickets.json` — the data file (created on first use; shipped with a small amount of clearly-marked demo data).

## Command line

```bash
cd ticket-management-system
python3 ticket.py --help
```

## Commands

```bash
python3 ticket.py create "Login page crashes" "The login page shows a blank screen after submitting." --priority high --category bug --reporter "Ayesha Khan"
```

```bash
python3 ticket.py list --status open
```

```bash
python3 ticket.py show 1
```

```bash
python3 ticket.py assign 1 "Sara Support"
```

```bash
python3 ticket.py status 1 in-progress
```

```bash
python3 ticket.py comment 1 "Sara Support" "Reproduced on Chrome; fix in progress."
```

```bash
python3 ticket.py priority 1 urgent
```

```bash
python3 ticket.py status 1 resolved
```

```bash
python3 ticket.py stats
```

## Data

Tickets are saved in `tickets.json` in this folder. Each ticket has an id, title, description, priority, category, reporter, status (`open`, `in-progress`, `resolved` or `closed`), assignee, creation date and a list of comments.
