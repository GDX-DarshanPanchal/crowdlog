import importlib

from pathlib import Path

import pytest

from web_app import HOST, PORT, page, parse_uploads, process_uploads


def multipart_body() -> tuple[str, bytes]:
    body = (
        b"--test-boundary\r\nContent-Disposition: form-data; name=\"crowdlog\"; "
        b"filename=\"crowdlog.csv\"\r\nContent-Type: text/csv\r\n\r\n"
        b"timesheet_date,member_name,minutes,memo\n\r\n"
        b"--test-boundary\r\nContent-Disposition: form-data; name=\"client\"; "
        b"filename=\"client.xlsx\"\r\nContent-Type: application/octet-stream\r\n\r\n"
        b"not-empty\r\n--test-boundary--\r\n"
    )
    return "multipart/form-data; boundary=test-boundary", body


def test_modern_page_has_two_files_and_process_button():
    content = page().decode()
    assert 'name="crowdlog"' in content
    assert 'name="client"' in content
    assert 'id="process-button" type="submit">Create monthly report</button>' in content
    assert '<button class="secondary" type="submit">Stop application</button>' in content
    assert "<style>" in content
    assert 'name="viewport"' in content
    assert "Files are processed for this run only" in content
    assert "Creating report…" in content


def test_parse_browser_uploads():
    content_type, body = multipart_body()
    uploads = parse_uploads(content_type, body)
    assert uploads["crowdlog"][0] == "crowdlog.csv"
    assert uploads["client"] == ("client.xlsx", b"not-empty")


def test_processing_requires_both_uploads():
    with pytest.raises(ValueError, match="select both"):
        process_uploads({})


def test_processing_returns_in_memory_download_and_removes_temporary_files(monkeypatch):
    temporary_roots: list[Path] = []

    def fake_run(arguments):
        temporary_roots.append(arguments.input_dir)
        arguments.output_dir.mkdir()
        report = arguments.output_dir / "2026-08_monthly_report.xlsx"
        report.write_bytes(b"workbook bytes")
        return [report]

    monkeypatch.setattr("web_app.run", fake_run)
    uploads = {
        "crowdlog": ("crowdlog.csv", b"crowdlog data"),
        "client": ("client.csv", b"client data"),
    }
    assert process_uploads(uploads) == [("2026-08_monthly_report.xlsx", b"workbook bytes")]
    assert temporary_roots and not temporary_roots[0].exists()


def test_default_local_server_address():
    assert HOST == "127.0.0.1"
    assert PORT == 8765


def test_codespaces_defaults_to_forwarded_port(monkeypatch):
    import web_app

    monkeypatch.setenv("CODESPACES", "true")
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    reloaded = importlib.reload(web_app)
    assert reloaded.HOST == "0.0.0.0"
    assert reloaded.PORT == 8080
    monkeypatch.delenv("CODESPACES")
    importlib.reload(web_app)
