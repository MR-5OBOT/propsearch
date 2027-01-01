"""Run: python3 test_browser.py. Opens test pages from this computer in the real browser and prints a PDF."""
import contextlib, http.server, io, json, threading
from pathlib import Path
import propsearch as p

WORDS = "word " * 600
PAGES = {"/plan": "<meta charset=utf-8><p>$100K plan \u2192 Price \u20ac249 " + WORDS,
         "/drawn": "<meta charset=utf-8><script>document.write('<p>Drawn by JavaScript \u2192 ' + 'word '.repeat(600))</script>",
         "/away": "<script>location.href = 'http://localhost:%d/other'</script>",
         "/other": "<p>Another website " + WORDS}


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path, "").replace("%d", str(self.server.server_port)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}"
print("browser:", p.browser())
with p.tempdir() as tmp:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        p.fetch(tmp, [url + "/plan", url + "/drawn", url + "/away"])
    saved = "".join(f.read_text("utf8") for f in Path(tmp).glob("*.txt"))
    assert "\u2192 Price \u20ac249" in saved and "Drawn by JavaScript \u2192" in saved, out.getvalue()
    assert "goes to localhost" in out.getvalue() and "Another website" not in saved, out.getvalue()
    report = {"firm": "Test", "sites": ["0.1"], "topic": "browser", "question": "test", "headline": "The $100K plan costs \u20ac249", "country": [],
              "plans": [{"name": "$100K", "price": "\u20ac249", "proof": [[url + "/plan", "$100K plan \u2192 Price \u20ac249"]]}]}
    (Path(tmp) / "report.json").write_text(json.dumps(report, ensure_ascii=False), "utf8")
    p.OUT = Path(tmp) / "out"
    with contextlib.redirect_stdout(out):
        p.pdf(tmp, Path(tmp) / "report.json")
    made = next(p.OUT.glob("*.pdf")).read_bytes()
    assert made.startswith(b"%PDF") and b"x.com/mr5obot" in made
print("ok")
