from collections import defaultdict
from pathlib import Path
from typing import Any

from .categorizer import normalize_task
from .date_utils import parse_date
from .models import ClientTicket, ReviewItem
from .readers import iter_records
from .ticket_matcher import extract_one_ticket


def _task_identity(value: str, settings: dict) -> str:
    """Return the configured task or a stable raw value for comparison."""
    normalized = normalize_task(value, settings)
    return normalized.casefold() if normalized else " ".join(value.split()).casefold()


def read_clients(path: Path, settings: dict) -> tuple[dict[str, ClientTicket], list[ReviewItem]]:
    """Read Client tickets, allowing repeated tickets when their Task agrees.

    Client exports can contain the same Jira ticket on several historical rows. If
    every occurrence has the same normalized Task, the last source row is treated
    as the current reference. Different Tasks remain unsafe and are sent to review.
    """
    grouped: dict[str, list[tuple[ClientTicket, dict[str, Any]]]] = defaultdict(list)
    reviews: list[ReviewItem] = []
    for row_number, row, links in iter_records(path):
        ticket, error = extract_one_ticket([row.get("Ticket"), links.get("Ticket")])
        if error:
            reviews.append(ReviewItem(error, "Client", row_number, details="Ticket column is missing or invalid",
                                      original_data=str(row)))
            continue
        item = ClientTicket(ticket, str(row.get("Task") or "").strip(), str(row.get("Task Title") or "").strip(),
                            parse_date(row.get("Ticket Logged Date")), parse_date(row.get("Start Date")),
                            parse_date(row.get("End Date")), row_number)
        grouped[ticket].append((item, row))

    clients: dict[str, ClientTicket] = {}
    for ticket, records in grouped.items():
        identities = {_task_identity(item.task, settings) for item, _row in records}
        if len(identities) == 1:
            # The final row is the most recent reference in the Client sheet. Task
            # agreement makes it safe even when title or lifecycle dates changed.
            clients[ticket] = records[-1][0]
            continue
        rows = ", ".join(str(item.source_row) for item, _row in records)
        tasks = ", ".join(sorted({item.task or "(blank)" for item, _row in records}))
        for item, row in records[1:]:
            reviews.append(ReviewItem("Duplicate/Conflicting Client Ticket", "Client", item.source_row,
                                      ticket=ticket, details=f"Different Tasks on Client rows {rows}: {tasks}",
                                      original_data=str(row)))
    return clients, reviews
