from pathlib import Path

from src.client_reader import read_clients


SETTINGS = {
    "task_type_aliases": {
        "EC Operation Support": "Operations",
        "Maintenance and monitoring of ADC application": "Maintenance",
    },
    "billable_rules": {
        "Operations": "Billable",
        "Maintenance": "Billable as Revenue Share",
        "Additional Development": "Billable as Revenue Share",
    },
}


def write_client(path: Path, rows: list[str]) -> None:
    path.write_text("No_,Task,Ticket,Task Title,Ticket Logged Date,Start Date,End Date\n" + "\n".join(rows),
                    encoding="utf-8")


def test_duplicate_ticket_with_same_normalized_task_uses_latest_row(tmp_path: Path):
    path = tmp_path / "client.csv"
    write_client(path, [
        "1,EC Operation Support,OEB-1212,Old title,09-Mar-26,09-Mar-26,10-Mar-26",
        "2,EC Operation support,OEB-1212,Current title,13-Apr-26,13-Apr-26,14-Apr-26",
    ])
    clients, reviews = read_clients(path, SETTINGS)
    assert not reviews
    assert clients["OEB-1212"].title == "Current title"
    assert clients["OEB-1212"].source_row == 3


def test_duplicate_ticket_with_different_tasks_still_needs_review(tmp_path: Path):
    path = tmp_path / "client.csv"
    write_client(path, [
        "1,EC Operation Support,OEB-1212,Title,09-Mar-26,09-Mar-26,10-Mar-26",
        "2,Additional Development,OEB-1212,Title,13-Apr-26,13-Apr-26,14-Apr-26",
    ])
    clients, reviews = read_clients(path, SETTINGS)
    assert "OEB-1212" not in clients
    assert [item.reason for item in reviews] == ["Duplicate/Conflicting Client Ticket"]
    assert "Different Tasks" in reviews[0].details


def test_maintenance_client_alias_is_accepted(tmp_path: Path):
    path = tmp_path / "client.csv"
    write_client(path, [
        "1,Maintenance and monitoring of ADC application,OEB-1332,Title,14-Jul-26,14-Jul-26,17-Jul-26",
    ])
    clients, reviews = read_clients(path, SETTINGS)
    assert not reviews
    assert clients["OEB-1332"].task == "Maintenance and monitoring of ADC application"
