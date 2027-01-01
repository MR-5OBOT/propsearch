#!/usr/bin/env python3
"""Read official prop firm pages, prove every value, print the black PDF. Standard library only.

  propsearch.py links <domain> [word ...]     official page addresses that contain any of the words
  propsearch.py fetch <dir> <url> [url ...]   save each official page as text, hidden tabs included
  propsearch.py pdf <dir> <report.json>       check every value against the saved pages, then print
"""
import concurrent.futures, contextlib, datetime, glob, gzip, html, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit

UA = "Mozilla/5.0 (compatible; propsearch)"
OUT = Path.home() / "Documents/propsearch"
BLOCK = re.compile(r"Security Checkpoint|<title>Just a moment|cf-chl-|Edge IP Restricted|Attention Required! \| Cloudflare")
NOISE = re.compile(r"^(class(Name)?|style|src\w*|href|url|link|guid|id|ID|uid|key|nonce|type|mime_type|subtype|icon|filename|filesize|width|height|sizes|status|name|slug|lang|rel|media|as|crossOrigin|integrity|property|content|charSet|author|date(_gmt)?|modified(_gmt)?|menu_order|filter|ping\w*|to_ping|comment_\w+|post_(?!content$|title$)\w+|@\w+)$")


def base(host):
    p = host.lower().split(":")[0].split(".")
    return ".".join(p[-3:] if len(p) > 2 and len(p[-1]) == 2 and p[-2] in ("co", "com", "org") else p[-2:])


def browser():
    home, env = Path.home(), os.environ.get
    places = [p for f in ("chrome-headless-shell", "chrome") for p in sorted(glob.glob(str(home / ".cache/ms-playwright/chromium*/*" / f)), reverse=True)]
    places += filter(None, map(shutil.which, ("chromium", "google-chrome-stable", "google-chrome", "brave", "brave-browser",
                                              "helium-browser", "microsoft-edge-stable", "microsoft-edge")))
    places += [f"{top}/Applications/{app}.app/Contents/MacOS/{app}" for app in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium")
               for top in ("", home)]
    places += [f"{env(top)}/{exe}" for exe in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                                               "BraveSoftware/Brave-Browser/Application/brave.exe", "Chromium/Application/chrome.exe")
               for top in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if env(top)]
    exe = env("PROPSEARCH_BROWSER") or next(filter(os.path.isfile, places), None)
    return exe or sys.exit("No Chromium browser found. Install Chrome, Edge or Brave, or set PROPSEARCH_BROWSER to its path.")


@contextlib.contextmanager
def tempdir():
    """A temp folder. On Windows the browser can hold a file for a moment, so a failed delete is not an error."""
    path = tempfile.mkdtemp()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def chrome(*args):
    """What the browser prints, and if the page was too slow to finish. The browser gives what it has after 25 seconds."""
    start = time.monotonic()
    with tempdir() as prof:
        try:
            r = subprocess.run([browser(), "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--timeout=25000", *args],
                               capture_output=True, timeout=40)
        except subprocess.TimeoutExpired:
            return "", True
        slow = time.monotonic() - start >= 25
    return r.stdout.decode("utf8", "ignore"), slow


class Left(Exception):
    """The address sent us to a website that isn't the firm's."""


def site(url):
    return base(urlsplit(url).hostname or "")


def stay(url, final):
    if site(final) != site(url):
        raise Left(f"this link leaves {site(url)} and goes to {site(final) or 'an unknown site'}")


def landed(log):
    """The last address the tab opened, from the browser's own network log. Pages can also jump with JavaScript."""
    tabs = [x for x in log.splitlines() if '"request_type":"main frame"' in x]
    return (re.findall(r'"url":"([^"]+)"', tabs[-1]) or [""])[0] if tabs else ""


def render(url):
    """The page as a browser draws it, only if the tab is still on the same website."""
    for wait in (["--virtual-time-budget=20000"], []):  # waiting for late content can leave a slow page half loaded: then try without
        with tempdir() as tmp:
            log = Path(tmp) / "net.json"
            h, slow = chrome(*wait, f"--log-net-log={log}", "--dump-dom", url)
            if h:
                stay(url, landed(log.read_text("utf8", "ignore") if log.exists() else ""))
        if not slow or len(" ".join(visible(h) + embedded(h))) >= 1500:
            break
    return h, slow


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
        stay(url, r.url)
        raw = r.read()
    return (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf8", "ignore")


def clean(t):
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"<[^>]+>", " ", html.unescape(t))).strip()


def visible(h):
    h = re.sub(r"<(script|style|svg|noscript)\b.*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"</?(p|div|li|ul|tr|td|th|h\d|br|section|button|option|label)\b[^>]*>", "\n", h, flags=re.I)
    return [x for x in map(clean, h.split("\n")) if x]


def embedded(h):
    """Plan data inside scripts. This is where tabs you have not clicked live."""
    rsc = "".join(json.loads(f'"{m}"') for m in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', h, re.S))
    raw, chunks = rsc.encode(), {}
    for m in re.finditer(rb"(?<![0-9a-f])([0-9a-f]{1,4}):T([0-9a-f]+),", raw):
        chunks["$" + m[1].decode()] = raw[m.end():m.end() + int(m[2], 16)].decode("utf8", "ignore")
    other = [s for s in re.findall(r"<script\b[^>]*>(.*?)</script>", h, re.S)
             if "__next_f" not in s and re.search(r"profit.?target|drawdown|daily.?loss|\"price", s, re.I)]
    lines, seen = [], set()
    for src in [rsc, *other]:
        for k, v in re.findall(r'"([A-Za-z_@][\w @.-]*)":\s*("(?:[^"\\]|\\.)*"|-?\d[\d.]*|true|false)', src):
            try:
                v = json.loads(v, strict=False) if v[0] == '"' else v
            except ValueError:
                continue
            if src is rsc and v.startswith("$"):  # Next.js writes a real "$5" as "$$5"; a single "$5" points to another part
                if not v.startswith("$$") and v not in chunks:
                    continue
                v = v[1:] if v.startswith("$$") else chunks[v]
            t = clean(re.sub(r"\s*\n\s*", " ", v))
            if NOISE.match(k) or not t or re.match(r"https?://|/|#[0-9a-f]{3,8}$", t):
                continue
            if len(t) > 80 and t in seen:
                continue
            seen.add(t)
            lines.append(f"{k}: {t}")
    return lines


def page(url):
    """The page's text and a note. No text means it was not saved, and the note says why."""
    why, slow = "", False
    try:
        h = get(url)
    except Left as e:
        return None, f"NOT SAVED: {e}"
    except Exception as e:
        h, why = "", str(e)
    text, data = visible(h), embedded(h)
    if BLOCK.search(h) or len(" ".join(text + data)) < 1500:  # refused or drawn by JavaScript: open it in a plain browser
        try:
            h, slow = render(url)
        except Left as e:
            return None, f"NOT SAVED: {e}"
        text, data = visible(h), embedded(h)
    if not h or BLOCK.search(h) or len(" ".join(text + data)) < (1500 if why else 200):  # a refused page that stays short is an error page
        return None, "NOT SAVED: too slow, nothing readable after two tries" if slow else f"BLOCKED or empty ({why or 'nothing readable on the page'})"
    return "\n".join([*text, "", "== page data, hidden tabs included ==", *data]), "SLOW, parts may be missing" if slow else ""


def fetch(out, urls):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    def one(url):
        text, note = page(url)
        if text is None:
            return f"{url}  {note}"
        u = urlsplit(url)
        f = out / (re.sub(r"[^a-z0-9]+", "-", (u.hostname.removeprefix("www.") + u.path).lower()).strip("-") + ".txt")
        f.write_text(f"{url}\n{datetime.datetime.now().isoformat(timespec='seconds')}\n{text}", "utf8")
        return f"{f}  {len(text) // 1000}k  {note}".rstrip()
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        print(*ex.map(one, urls), sep="\n")


def links(domain, words):
    root = "https://" + re.sub(r"^https?://|/.*$", "", domain)
    found, maps, done = {root + "/"}, [root + "/sitemap.xml"], 0
    try:
        try:
            home = get(root)
            if BLOCK.search(home):
                raise ValueError
        except Left:
            raise
        except Exception:
            home, _ = render(root)
    except Left as e:
        sys.exit(f"STOPPED: {e}. Make sure that is still the same firm, then run links with its new domain.")
    found |= {urljoin(root, html.unescape(x)).split("#")[0] for x in re.findall(r'href="([^"]+)"', home)}
    try:
        maps = re.findall(r"(?im)^sitemap:\s*(\S+)", get(root + "/robots.txt")) or maps
    except Exception:
        pass
    while maps and done < 25:  # shortcut: 25 sitemap files at most, raise it if a firm's pages go missing
        done += 1
        try:
            locs = re.findall(r"<loc>\s*(?:<!\[CDATA\[)?([^<\]\s]+)", get(maps.pop(0)))
        except Exception:
            continue
        maps += [x for x in locs if ".xml" in x]
        found |= {x for x in locs if ".xml" not in x}
    asset = re.compile(r"\.(css|js|png|jpe?g|svg|webp|avif|ico|woff2?|pdf|mp4)(\?|$)|/_next/|/wp-(content|json|admin)", re.I)
    keep = [u for u in found if u.startswith("http") and site(u) == site(root) and not asset.search(u)
            and (not words or any(w.lower() in u.lower() for w in words))]
    print(*sorted(keep, key=lambda u: (-sum(w.lower() in u.lower() for w in words), len(urlsplit(u).path.split("/")), len(u)))[:80], sep="\n")


MONEY = {"usd": "$", "dol": "$", "eur": "€", "gbp": "£", "pou": "£"}
WORD = r"(usd|dollars?|eur|euros?|gbp|pounds?)\b"
NUM = r"\d+(?:\.\d+)?"


def norm(t):
    """Same text for "$ 2,000", "2K USD" and "$2000". The sign stays on its number."""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t.lower())
    t = re.sub(rf"({NUM}) ?k\b", lambda m: f"{float(m[1]) * 1000:g}" if float(m[1]) < 1000 else m[0], t)
    t = re.sub(r"\bus ?\$", "$", t)
    t = re.sub(rf"([$€£]\s*)?({NUM})\s*{WORD}", lambda m: (m[1] or MONEY[m[3][:3]]).strip() + m[2], t)
    t = re.sub(rf"\b{WORD}", lambda m: MONEY[m[1][:3]], t)
    t = re.sub(rf"(?<![$€£\d.])({NUM})([$€£])(?!\d)", r"\2\1", t)
    t = re.sub(r"([$€£])\s+(?=\d)", r"\1", t)
    t = re.sub(rf"(?<![$€£\d.])({NUM})\s+([$€£])(?!\d)", r"\2\1", t)
    t = re.sub(r"(?<=\d)\s+%|(?<=\d)\s*per ?cent\b", "%", t)
    t = re.sub(r"(?<!\d)[.:/]|[.:/](?!\d)", " ", t)
    return " ".join(re.sub(r"[^a-z0-9%.:/$€£]+", " ", t).split())


def nums(t):
    """Every number with its sign. C$ and A$ are not $."""
    return set(re.findall(rf"(?:\b[ac](?=\$))?[$€£]?{NUM}%?", norm(t)))


def amount(x):
    return float(x.strip("ac$€£%"))


def shows(x, quote):
    """The quote has this number with the same sign. A sign in the label, like "Loss (%): 5", counts too."""
    have, bare = nums(quote), x.strip("ac$€£%")
    return x in have or (x != bare and bare in have and x.replace(bare, "") in norm(quote).split())


def on_page(quote, text):
    """"a ... b" means b comes after a, close by and inside the same plan tab."""
    parts = [re.escape(norm(q)) for q in quote.split("...")]
    return all(parts) and re.search(r"(?<!\S)" + r"(?!\S)(?:(?!tab title).){0,1500}?(?<!\S)".join(parts) + r"(?!\S)", text)


def fits(size, price, text, m):
    """In the page text around the quote, does this price belong to this account size or to the one next to it?"""
    left, mid = text[:m.start()].split()[-12:], m[0].split()
    t = left + mid + text[m.end():].split()[:12]
    n = [amount(x) if re.fullmatch(rf"[$€£]?{NUM}", x) and not re.fullmatch(r"(19|20)\d\d", x) else 0 for x in t]

    # shortcut: amounts up to a fifth of the size count as a loss limit or target, not as another size. Raise it if a firm's do more
    def other(i):
        return 0 <= i < len(n) and n[i] >= 2500 and n[i] > size / 5 and n[i] != size

    def row(i, over):
        lo = hi = i
        while lo and n[lo - 1] > over:
            lo -= 1
        while hi + 1 < len(n) and n[hi + 1] > over:
            hi += 1
        return n[lo:hi + 1], i - lo

    for j in range(len(left), len(left) + len(mid)):
        if n[j] != price:
            continue
        said = re.match(r"for (?:an? |the |your )?[$€£]?(\d{4,})", " ".join(t[j + 1:j + 4]))  # "$249 for a $50K account"
        if said:
            if float(said[1]) == size:
                return True
            continue
        i = next((i for i in range(j - 1, len(left) - 1, -1) if n[i] == size or other(i)), None)
        if i is None:
            continue
        if n[i] == size and not other(i - 1) and not other(i + 1):
            return True
        sizes, (prices, k) = row(i, 999)[0], row(j, 0)  # a row of sizes above a row of prices: same column
        if len(sizes) == len(prices) > 1 and sizes[k] == size:
            return True
    return False


FREE = r"\b(?:not?|never|without|\w+n t) (?:\w+ ){0,3}?(?:prohibit|forbid|ban|restrict)\w*"  # "no restrictions" is not a ban
BAN = (r"prohibit|forbid|\bbanned|disallow|\brestrict|\bexcept\b|\bcannot\b|\bcan t\b|\b(?:can|may|must) not\b"
       r"|\b(?:not|never|no longer|\w+n t) (?:\w+ ){0,2}(?:allow|permit|accept|possible|support)")
NO = BAN + r"|\b(?:no|not|never|avoid|\w+n t)\b|violat|breach|illegal|terminat"


def banned(quote, text):
    """Does the quote say no or set a limit, or start right after the word "not"?"""
    m = on_page(quote, text)
    return bool(re.search(BAN, re.sub(FREE, " ", norm(quote)))
                or m and re.search(r"(?:\bnot|\bnever|\bno|n t)(?: be)?$", text[:m.start()].rstrip()))


def question(quote):
    """"Is news trading allowed?" proves nothing without its answer."""
    return bool(re.match(r"(?:can|could|is|are|do|does|may|whether)\b", norm(quote))) and "?" not in quote.strip()[:-1]


OTHERS = "".join(rf"(?<!\b{w} )" for w in ("south", "north", "northern", "equatorial", "new", "american", "british"))


def names(country, text):
    """Is the country named here? Niger is not Nigeria, and Sudan is not South Sudan."""
    words = "|".join(re.escape(norm(c)) for c in country if norm(c))
    return bool(re.search(rf"{OTHERS}(?<!\S)(?:{words})(?!\S)(?! bissau)", norm(text)))


def near(country, quote, text):
    """Is the country named in the quoted list or just around it?"""
    m = on_page(quote, text)
    return bool(m) and names(country, text[max(0, m.start() - 800):m.end() + 800])


def check(rep, pages):
    """Every shown value needs a quote that is on an official page and contains the same numbers."""
    bad, every, sites = [], [], rep.get("sites") or []
    if not sites:
        bad.append("sites is missing: list the firm's own domain, like the5ers.com")

    def prove(where, shown, proof):
        shown = [str(x).strip() for x in shown]
        if not proof and all(x in ("", "-", "Not stated") for x in shown):
            return
        if not proof:
            bad.append(f"{where}: no proof. \"Not stated\" stands alone, any other word needs a quote")
        for url, quote in proof:
            if url not in pages:
                bad.append(f"{where}: page was not fetched: {url}")
            elif not on_page(quote, pages[url]):
                bad.append(f"{where}: quote is not on {url}: {quote[:90]}")
            if site(url) not in sites:
                bad.append(f"{where}: {site(url)} is not one of the firm's own websites in sites: {sites}")
        quotes = [q for _, q in proof]
        every.extend(quotes)
        lost = sorted(x for x in nums(" | ".join(shown)) if not any(shows(x, q) for q in quotes))
        if proof and lost:
            bad.append(f"{where}: not in the quotes with the same sign ($, €, £, %): {lost}")
        says = {w for x in shown for w in re.findall(r"^(not allowed|allowed|limited)\b", x.lower())}
        if proof and says == {"allowed"} and any(banned(q, pages.get(u, "")) for u, q in proof):
            bad.append(f"{where}: says Allowed, but the page says no or sets a limit there")
        if says and proof and all(map(question, quotes)):
            bad.append(f"{where}: the quote is only the question, add the answer")
        if proof and "not allowed" in says and not any(re.search(NO, re.sub(FREE, " ", norm(q))) for q in quotes):
            bad.append(f"{where}: says Not allowed, but no quote says no")

    def tie(where, name, price, proof):
        """The price must belong to the size in the plan's name."""
        sizes = [amount(x) for x in nums(name) if amount(x) >= 1000]
        if price and len(sizes) != 1:
            bad.append(f"{where}: put the account size in the name, like $100K")
        for x in price if len(sizes) == 1 else []:
            if not any(u in pages and (m := on_page(q, pages[u])) and fits(sizes[0], amount(x), pages[u], m) for u, q in proof):
                bad.append(f"{where}: no quote ties {x} to the {sizes[0]:,.0f} size. Quote from that size to its price, "
                           "or the full row of sizes and the full row of prices")

    def money(t):
        return sorted(x for x in nums(t) if not x[0].isdigit())

    if isinstance(rep.get("country"), str):
        rep["country"] = [rep["country"]]
    country = rep.get("country")
    if country is None:
        bad.append("country is missing: ask which country the user lives in. Write [] only if they don't want to say")
    elif not country and rep.get("access"):
        bad.append("access: leave it out when there is no country")
    elif country and not any(map(norm, country)):
        bad.append("country: write its English name first")
    elif country and not rep.get("access"):
        bad.append(f"access is missing: say if the firm accepts people living in {country[0]}")
    for m in rep.get("access", []) if country and any(map(norm, country)) else []:
        where, status, proof = f"{country[0]}, {m['firm']}", m["status"], m.get("proof", [])
        prove(where, [status, m.get("text", "")], proof)
        named = any(names(country, q) for _, q in proof)
        if status not in ("Accepted", "Not accepted", "Not on the banned list", "Not stated"):
            bad.append(f"{where}: unknown status {status}")
        elif status in ("Accepted", "Not accepted") and not named:
            bad.append(f"{where}: '{status}' needs a quote that names {country[0]}")
        elif status == "Accepted" and any(banned(q, pages.get(u, "")) for u, q in proof):
            bad.append(f"{where}: says Accepted, but the page says no or sets a limit there")
        elif status == "Not on the banned list" and any(near(country, q, pages.get(u, "")) for u, q in proof):
            bad.append(f"{where}: {country[0]} is named in or right next to the quoted list, read it again")
    for p in rep.get("plans", []):
        limits = [x for x in (p.get("max_loss"), p.get("daily_loss"), *p.get("targets", [])) if x]
        prove(p["name"], [p["price"], *(f"${x}" if p.get("unit") == "$" else f"{x}%" for x in limits)], p.get("proof", []))
        tie(p["name"], p["name"], money(p["price"]) or sorted(nums(p["price"])), p.get("proof", []))
    for s in rep.get("sheets", []):
        prove(s["title"] + " phases", [v for _, v in s.get("phases", [])], s.get("proof", []))
        tie(s["title"] + " sub", s["title"], money(s.get("sub", "")), s.get("proof", []))
        for r in s["rows"]:
            prove(f"{s['title']}, {r['rule']}", r["by"] if "by" in r else [r["all"]], r.get("proof", []))
    for r in rep.get("rules", []):
        if r["status"] not in ("Allowed", "Limited", "Not allowed", "Not stated"):
            bad.append(f"{r['rule']}: unknown status {r['status']}")
        prove(r["rule"], [r["status"], r.get("text", "")], r.get("proof", []))
    for c in rep.get("conflicts", []):
        for v in c["values"]:
            prove(c["title"], [v["value"]], v.get("proof", []))
            tie(c["title"], c["title"], money(v["value"]), v.get("proof", []))
    for d in rep.get("differences", []):
        prove(d["name"], [d["text"]], d.get("proof", []))
    free = " ".join([rep["headline"], rep.get("note", ""), *(s.get("sub", "") for s in rep.get("sheets", []))])
    lost = sorted(x for x in nums(free) if not any(shows(x, q) for q in every))
    if lost:
        bad.append(f"headline, note or sub: numbers without proof: {lost}")
    return bad


def pdf(folder, report):
    rep, pages, times = json.loads(Path(report).read_text("utf8")), {}, {}
    for f in Path(folder).glob("*.txt"):
        url, when, text = f.read_text("utf8").split("\n", 2)
        pages[url], times[url] = norm(text), datetime.datetime.fromisoformat(when)
    bad = check(rep, pages)
    if bad:
        sys.exit("NOT PRINTED. Fix these in the report, never loosen a quote to fit:\n- " + "\n- ".join(bad))
    used = sorted({u for u in pages if u in json.dumps(rep, ensure_ascii=False)})
    oldest = min(times[u] for u in used)
    if datetime.datetime.now() - oldest > datetime.timedelta(hours=2):
        sys.exit("NOT PRINTED. The saved pages are over 2 hours old. Fetch them again.")
    rep.update(checked=f"{oldest.day} {oldest:%B %Y, %H:%M}", pages=used)
    data = json.dumps(rep, ensure_ascii=False).replace("<", "\\u003c")
    page_html = (Path(__file__).parent.parent / "template.html").read_text("utf8").replace("__DATA__", data)
    OUT.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "-", f"{rep['firm']} {rep['topic']}".lower()).strip("-")
    out = OUT / f"{name}-{oldest:%Y-%m-%d-%H%M}.pdf"
    with tempdir() as tmp:
        src = Path(tmp) / "report.html"
        src.write_text(page_html, "utf8")
        chrome("--virtual-time-budget=8000", "--no-pdf-header-footer", f"--print-to-pdf={out}", src.as_uri())
    print(out if out.exists() and out.stat().st_size > 5000 else sys.exit("The browser did not make the PDF."))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")  # Windows can't print every sign otherwise
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "links":
        links(a[1], a[2:])
    elif len(a) >= 3 and a[0] == "fetch":
        fetch(a[1], a[2:])
    elif len(a) == 3 and a[0] == "pdf":
        pdf(a[1], a[2])
    else:
        sys.exit(__doc__)
