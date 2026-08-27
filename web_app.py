"""Local browser interface for Crowdlog reporting.

The server listens only on this computer (127.0.0.1). Uploaded files are placed
in a temporary directory, processed locally, and deleted immediately afterward.
"""

from __future__ import annotations

import html
import os
import secrets
import shutil
import tempfile
import threading
import webbrowser
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, unquote, urlparse

from main import run

IN_CODESPACES = os.environ.get("CODESPACES", "").lower() == "true"
HOST = os.environ.get("HOST", "0.0.0.0" if IN_CODESPACES else "127.0.0.1")
PORT = int(os.environ.get("PORT", "8080" if IN_CODESPACES else "8765"))
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
PROJECT_DIR = Path(__file__).resolve().parent
DOWNLOADS: dict[str, tuple[str, bytes]] = {}
DOWNLOADS_LOCK = threading.Lock()


def page(message: str = "", downloads: list[tuple[str, bytes]] | None = None) -> bytes:
    """Create the responsive browser interface without external assets."""
    result = ""
    if message:
        result_class = "success" if downloads else "notice"
        result += f'<section class="result {result_class}" role="status"><strong>{html.escape(message)}</strong>'
    if downloads:
        result += '<p>Your report is ready to download.</p><div class="downloads">'
        for filename, content in downloads:
            token = secrets.token_urlsafe(24)
            with DOWNLOADS_LOCK:
                DOWNLOADS[token] = (filename, content)
            result += (f'<a class="download" href="/download/{token}/{quote(filename)}">'
                       f'Download {html.escape(filename)}</a>')
        result += "</div><small>Open the workbook and check the Review Needed worksheet.</small>"
    if message:
        result += "</section>"
    stop_form = ('<form class="stop-form" method="post" action="/shutdown">'
                 '<button class="secondary" type="submit">Stop application</button></form>'
                 if HOST in {"127.0.0.1", "localhost"} else "")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Crowdlog Monthly Report</title>
<style>
  :root {{ color-scheme: light; --ink:#172033; --muted:#637083; --line:#dce2ea; --brand:#275dad;
    --brand-dark:#1d4787; --surface:#fff; --background:#f4f6f9; --success:#146c43; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; color:var(--ink); background:var(--background); font:16px/1.5 Arial, Helvetica, sans-serif; }}
  .shell {{ width:min(860px, calc(100% - 32px)); margin:48px auto; }}
  header {{ margin-bottom:24px; }}
  .eyebrow {{ margin:0 0 6px; color:var(--brand); font-size:13px; font-weight:700; letter-spacing:.08em;
    text-transform:uppercase; }}
  h1 {{ margin:0; font-size:clamp(28px, 5vw, 40px); line-height:1.2; letter-spacing:-.02em; }}
  .intro {{ max-width:660px; margin:10px 0 0; color:var(--muted); }}
  .panel {{ padding:28px; border:1px solid var(--line); border-radius:14px; background:var(--surface);
    box-shadow:0 8px 24px rgba(23,32,51,.07); }}
  .fields {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
  .field {{ display:flex; min-width:0; flex-direction:column; gap:8px; }}
  label {{ font-weight:700; }}
  .hint {{ color:var(--muted); font-size:13px; font-weight:400; }}
  input[type=file] {{ width:100%; padding:10px; border:1px solid var(--line); border-radius:9px;
    background:#fafbfd; color:var(--muted); }}
  input[type=file]::file-selector-button {{ margin-right:10px; padding:8px 12px; border:1px solid #c7d0dc;
    border-radius:7px; background:#fff; color:var(--ink); font-weight:700; cursor:pointer; }}
  input[type=file]:focus-visible, button:focus-visible, a:focus-visible {{ outline:3px solid rgba(39,93,173,.25);
    outline-offset:2px; }}
  .actions {{ display:flex; align-items:center; gap:14px; margin-top:24px; }}
  button, .download {{ display:inline-flex; align-items:center; justify-content:center; min-height:44px;
    padding:10px 18px; border:0; border-radius:9px; font:inherit; font-weight:700; text-decoration:none; cursor:pointer; }}
  button[type=submit]:not(.secondary), .download {{ color:#fff; background:var(--brand); }}
  button[type=submit]:not(.secondary):hover, .download:hover {{ background:var(--brand-dark); }}
  button:disabled {{ cursor:wait; opacity:.7; }}
  .privacy {{ margin:0; color:var(--muted); font-size:13px; }}
  .result {{ margin:0 0 20px; padding:16px 18px; border:1px solid var(--line); border-left:4px solid var(--brand);
    border-radius:10px; background:var(--surface); }}
  .result.success {{ border-left-color:var(--success); }}
  .result p {{ margin:5px 0 10px; color:var(--muted); }}
  .result small {{ display:block; margin-top:10px; color:var(--muted); }}
  .downloads {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .stop-form {{ margin-top:16px; text-align:right; }}
  .secondary {{ min-height:auto; padding:7px 10px; border:1px solid var(--line); background:transparent;
    color:var(--muted); font-size:13px; }}
  footer {{ margin-top:18px; color:var(--muted); font-size:13px; text-align:center; }}
  @media (max-width:640px) {{ .shell {{ margin:28px auto; }} .panel {{ padding:20px; }}
    .fields {{ grid-template-columns:1fr; }} .actions {{ align-items:flex-start; flex-direction:column; }} }}
</style></head>
<body>
<main class="shell">
  <header><p class="eyebrow">Monthly reporting</p><h1>Crowdlog Report</h1>
    <p class="intro">Select the current Crowdlog export and Client/JIRA reference file. The application will match,
    validate, aggregate, and prepare the Excel report.</p></header>
  {result}
  <section class="panel" aria-labelledby="upload-heading">
    <h2 id="upload-heading">Upload files</h2>
    <form id="process-form" method="post" action="/process" enctype="multipart/form-data">
      <div class="fields">
        <div class="field"><label for="crowdlog">Crowdlog file <span class="hint">.xlsx or .csv</span></label>
          <input id="crowdlog" type="file" name="crowdlog" accept=".xlsx,.csv" required></div>
        <div class="field"><label for="client">Client/JIRA file <span class="hint">.xlsx or .csv</span></label>
          <input id="client" type="file" name="client" accept=".xlsx,.csv" required></div>
      </div>
      <div class="actions"><button id="process-button" type="submit">Create monthly report</button>
        <p class="privacy">Files are processed for this run only and are not saved by the application.</p></div>
    </form>
  </section>
  {stop_form}
  <footer>Local Crowdlog reporting &middot; No database or external AI service</footer>
</main>
<script>
  document.getElementById('process-form').addEventListener('submit', function () {{
    const button = document.getElementById('process-button');
    button.disabled = true;
    button.textContent = 'Creating report…';
  }});
</script>
</body></html>""".encode("utf-8")


def parse_uploads(content_type: str, body: bytes) -> dict[str, tuple[str, bytes]]:
    """Parse the two browser uploads using only the Python standard library."""
    message = BytesParser(policy=default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
    )
    uploads: dict[str, tuple[str, bytes]] = {}
    if not message.is_multipart():
        return uploads
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        if name and filename:
            uploads[name] = (Path(filename).name, part.get_payload(decode=True) or b"")
    return uploads


def process_uploads(uploads: dict[str, tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """Validate, temporarily save, and process browser uploads."""
    if "crowdlog" not in uploads or "client" not in uploads:
        raise ValueError("Please select both the Crowdlog file and the Client/JIRA file.")
    temporary = Path(tempfile.mkdtemp(prefix="crowdlog_"))
    try:
        paths: dict[str, Path] = {}
        for field in ("crowdlog", "client"):
            filename, contents = uploads[field]
            suffix = Path(filename).suffix.lower()
            if suffix not in {".xlsx", ".csv"}:
                raise ValueError("Files must be Excel (.xlsx) or CSV (.csv) files.")
            if not contents:
                raise ValueError(f"The selected {field} file is empty.")
            path = temporary / f"{field}{suffix}"
            path.write_bytes(contents)
            paths[field] = path
        output_dir = temporary / "output"
        arguments = SimpleNamespace(
            crowdlog=paths["crowdlog"], client=paths["client"], month=None,
            input_dir=temporary, output_dir=output_dir,
            config=PROJECT_DIR / "config" / "settings.json",
        )
        outputs = run(arguments)
        # Hold the finished workbook only in memory for its one-time download.
        # The temporary input and output files are removed in the finally block.
        return [(path.name, path.read_bytes()) for path in outputs]
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        requested = urlparse(self.path).path
        if requested == "/health":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return
        if requested == "/":
            self._send(200, page(), "text/html; charset=utf-8")
            return
        if requested.startswith("/download/"):
            parts = requested.removeprefix("/download/").split("/", 1)
            token = parts[0]
            filename = Path(unquote(parts[1])).name if len(parts) == 2 else ""
            with DOWNLOADS_LOCK:
                download = DOWNLOADS.get(token)
            if download and download[0] == filename and filename.lower().endswith(".xlsx"):
                self._send(200, download[1],
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           f'attachment; filename="{filename}"')
                with DOWNLOADS_LOCK:
                    DOWNLOADS.pop(token, None)
                return
        self._send(404, page("That page or report was not found."), "text/html; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        requested = urlparse(self.path).path
        if requested == "/shutdown" and HOST in {"127.0.0.1", "localhost"}:
            content = b"<!doctype html><html><body><p>Crowdlog has stopped. You may close this page.</p></body></html>"
            self._send(200, content, "text/html; charset=utf-8")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if requested != "/process":
            self._send(404, page("That page was not found."), "text/html; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                raise ValueError("The upload is empty or larger than 100 MB.")
            uploads = parse_uploads(self.headers.get("Content-Type", ""), self.rfile.read(length))
            outputs = process_uploads(uploads)
        except Exception as error:  # HTTP boundary: return a readable page rather than a traceback.
            self._send(400, page(f"Could not create the report: {error}"), "text/html; charset=utf-8")
            return
        self._send(200, page("Processing finished successfully.", outputs), "text/html; charset=utf-8")

    def _send(self, status: int, content: bytes, content_type: str,
              disposition: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> int:
    browser_host = "127.0.0.1" if HOST == "0.0.0.0" else HOST
    address = f"http://{browser_host}:{PORT}"
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Crowdlog is ready at {address}")
    print("Keep this window open while using the page. Close it to stop the application.")
    default_open_browser = "0" if IN_CODESPACES else "1"
    if os.environ.get("OPEN_BROWSER", default_open_browser) == "1":
        threading.Timer(0.5, lambda: webbrowser.open(address)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
