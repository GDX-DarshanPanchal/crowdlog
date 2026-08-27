import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from main import run

openpyxl = pytest.importorskip("openpyxl")
load_workbook = openpyxl.load_workbook


def settings_file(path: Path) -> Path:
    settings = {
        "resource_group": "GDX",
        "resource_aliases": {},
        "task_type_aliases": {
            "EC Operation Support": "Operations",
            "Maintenance and monitoring of ADC application": "Maintenance",
        },
        "billable_rules": {
            "Operations": "Billable",
            "Maintenance": "Billable as Revenue Share",
            "Additional Development": "Billable as Revenue Share",
        },
        "allowed_statuses": ["In Progress", "UAT", "Live"],
        "default_status": "In Progress",
    }
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


def arguments(tmp_path: Path, crowdlog: Path, client: Path) -> SimpleNamespace:
    return SimpleNamespace(crowdlog=crowdlog, client=client, month=None, input_dir=tmp_path,
                           output_dir=tmp_path / "output", config=settings_file(tmp_path / "settings.json"))


def test_same_task_duplicate_is_reported_and_missing_ticket_is_preserved(tmp_path: Path):
    crowdlog = tmp_path / "crowdlog.csv"
    crowdlog.write_text(
        "timesheet_date,member_name,minutes,memo,Ticket number:name,Billable status:name\n"
        "04-08-2026,Darshan,60,OEB-1212 completed,EC Operation support,Billable\n"
        "04-08-2026,Darshan,30,OEB Monthly Closing file,EC Operation support,Billable\n",
        encoding="utf-8",
    )
    client = tmp_path / "client.csv"
    client.write_text(
        "No_,Task,Ticket,Task Title,Ticket Logged Date,Start Date,End Date\n"
        "1,EC Operation Support,OEB-1212,Old issue,09-Mar-26,09-Mar-26,10-Mar-26\n"
        "2,EC Operation support,OEB-1212,Current issue,13-Apr-26,13-Apr-26,14-Apr-26\n"
        "3,Additional Development,OEB-1246,Unused development,13-Apr-26,13-Apr-26,14-Apr-26\n"
        "4,Maintenance and monitoring of ADC application,OEB-1246,Unused maintenance,14-Apr-26,14-Apr-26,15-Apr-26\n",
        encoding="utf-8",
    )

    output = run(arguments(tmp_path, crowdlog, client))[0]
    workbook = load_workbook(output, data_only=True)
    report = workbook["Monthly Report"]
    assert report.max_row == 2
    assert report.cell(2, 5).value == "OEB-1212"
    assert report.cell(2, 6).value == "Current issue"
    assert report.cell(2, 15).value == "Operations"
    reviews = list(workbook["Review Needed"].iter_rows(min_row=2, values_only=True))
    assert len(reviews) == 1
    assert reviews[0][0] == "Missing Jira Ticket"
    assert reviews[0][2] == 3
    assert reviews[0][4].strftime("%Y-%m-%d") == "2026-08-04"
    assert reviews[0][6] == "OEB Monthly Closing file"


def test_month_with_only_missing_tickets_still_gets_review_workbook(tmp_path: Path):
    crowdlog = tmp_path / "crowdlog.csv"
    crowdlog.write_text(
        "timesheet_date,member_name,minutes,memo,Ticket number:name,Billable status:name\n"
        "03-09-2026,Darshan,45,OEB Tracker Update Weekly,EC Operation support,Billable\n",
        encoding="utf-8",
    )
    client = tmp_path / "client.csv"
    client.write_text("No_,Task,Ticket,Task Title,Ticket Logged Date,Start Date,End Date\n",
                      encoding="utf-8")

    output = run(arguments(tmp_path, crowdlog, client))[0]
    assert output.name == "2026-09_monthly_report.xlsx"
    workbook = load_workbook(output, data_only=True)
    assert workbook["Monthly Report"].max_row == 1
    reviews = list(workbook["Review Needed"].iter_rows(min_row=2, values_only=True))
    assert len(reviews) == 1
    assert reviews[0][0] == "Missing Jira Ticket"
