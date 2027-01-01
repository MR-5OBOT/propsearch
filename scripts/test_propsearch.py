"""Run: python3 test_propsearch.py"""
import propsearch as p

U = "https://x.com/plan"
BAN = "we can not accept: Cuba, Iran, Syria"
pages = {U: p.norm(BAN + ". " + "x " * 900 + "tab_title: $100K\nrow_label: Price\nval_text: $249\nMaximum Loss: 6% of your initial balance. Cap $2,000 per cycle")}


TAB = "tab_title: $100K ... row_label: Price val_text: $249"


def rep(price="$249", quote=TAB, text="Cap $2K", tq="cap $2,000 per cycle"):
    return {"headline": "One plan", "sites": ["x.com"], "country": ["Morocco", "Moroccan"], "access": [{"firm": "A", "status": "Not on the banned list", "proof": [[U, BAN]]}], "plans": [{"name": "$100K", "price": price, "max_loss": 6, "proof": [[U, quote], [U, "maximum loss: 6% of your initial balance"]]}],
            "rules": [{"rule": "Cap", "status": "Limited", "text": text, "proof": [[U, tq]]}, {"rule": "Margin", "status": "Not stated"}]}


assert p.check(rep(), pages) == []
assert p.check(rep(price="$239"), pages)                          # number not in the quote
assert p.check(rep(quote=TAB[:-1]), pages)  # cut number is not a match
assert p.check(rep(text="Cap $3K"), pages)
assert p.check({**rep(), "rules": [{"rule": "News", "status": "Allowed", "text": "Yes"}]}, pages)  # claim without proof
assert p.check({**rep(), "headline": "Only $99"}, pages)
def live(status, proof, text=BAN, country=("Morocco", "Moroccan")):
    """What the check says about someone living in this country."""
    return p.check({**rep(), "country": list(country), "access": [{"firm": "A", "status": status, "proof": proof}]}, {U: pages[U].replace(p.norm(BAN), p.norm(text))})


assert p.check({**rep(), "country": None}, pages) and p.check({**rep(), "access": []}, pages)  # the country must be asked and answered
assert not p.check({**rep(), "country": [], "access": []}, pages)  # the user doesn't want to say
assert p.check({**rep(), "country": []}, pages) and not p.check({**rep(), "country": "Morocco"}, pages)
assert live("Not stated", [], country=["المغرب"])  # a name no page would use
assert not live("Not stated", []) and live("Accepted", [[U, BAN]])  # "Accepted" must name the country
assert live("Not on the banned list", [[U, BAN]], BAN + ", Morocco")  # list quoted without its last country
assert not live("Not on the banned list", [[U, "Cuba ... Syria"]]) and live("Not on the banned list", [[U, "Cuba ... Syria"]], "Cuba, Morocco, Syria")
assert not live("Not accepted", [[U, "Syria, Morocco"]], BAN + ", Morocco")
assert live("Not accepted", [[U, "Syria"]], country=["Spain"]) and not live("Not accepted", [[U, BAN]], country=["Iran"])
usa = ["United States", "USA", "U.S."]
assert not live("Not accepted", [[U, "Syria, U.S. residents"]], BAN + ", U.S. residents", usa) and not live("Not on the banned list", [[U, BAN]], BAN + ". Contact us", usa)
assert live("Accepted", [[U, "clients from Spain are not accepted"]], BAN + ". clients from Spain are not accepted", ["Spain"])
for here, other in ("Niger", "Nigeria"), ("Sudan", "South Sudan"), ("Guinea", "Guinea-Bissau"), ("Guinea", "Equatorial Guinea"), ("Oman", "Romania"), ("South Korea", "North Korea"), ("Mexico", "New Mexico"):
    assert not p.names([here], f"Cuba, {other}, Syria") and p.names([here], f"Cuba, {here}, Syria") and p.names([other], f"Cuba, {other}, Syria"), (here, other)

# the same number with another sign is another value
assert p.norm("$ 2,000") == p.norm("2K USD") == p.norm("$2000") == p.norm("2000 $") and p.norm("199€") == p.norm("€ 199") == p.norm("EUR 199")
assert p.shows("$249", "Price USD: 249") and p.shows("5%", "Loss (%): 5") and not p.shows("$249", "Price: 249")
assert not p.shows("$199", "Fee is €199") and not p.shows("$5", "5%") and not p.shows("5%", "$5") and not p.shows("$199", "C$199")


def why(text, **part):
    """What the check says about one part of a report, on a page with this text."""
    return p.check({"headline": "h", "sites": ["x.com"], "country": ["Morocco"], "access": rep()["access"], **part}, {U: p.norm(BAN + ". " + "x " * 900 + text)})


def plan(text, name, price, quote):
    return why(text, plans=[{"name": name, "price": price, "proof": [[U, quote]]}])


# a price belongs to the plan's own size
cards = "Starter $50K plan Price $249 Daily loss $2,500 Pro $100K plan Price $449 Daily loss $5,000 Max $200K plan Price $899"
assert not plan(cards, "$50K", "$249", "$50K plan Price $249") and not plan(cards, "$100K", "$449", "$100K ... $449")
assert plan(cards, "$50K", "$449", "$50K plan ... Price $449") and plan(cards, "$100K", "$249", "Price $249 ... $100K plan")
assert plan(cards, "$50K", "$249", "Price $249") and plan(cards, "Starter", "$249", "$50K plan Price $249")  # size left out
table = "Account size $10K $25K $50K $100K Price $79 $149 $249 $449 Max loss 6% 6% 6% 6%"
assert not plan(table, "$50K", "$249", "Account size $10K $25K $50K $100K Price $79 $149 $249 $449")
assert plan(table, "$100K", "$249", "Account size $10K $25K $50K $100K Price $79 $149 $249 $449")  # next column
assert plan(table, "$100K", "$79", "$100K Price $79")  # a cut row hides the other columns
rows = "$50K $249 $2,500 $5,000 $100K $449 $5,000 $10,000 $200K $899 $10,000 $20,000"
assert not plan(rows, "$100K", "$449", "$100K $449") and plan(rows, "$100K", "$899", "$100K ... $899")
faq = "The fee is $249 for a $50K account and $449 for a $100K account"
assert not plan(faq, "$50K", "$249", "$249 for a $50K account") and plan(faq, "$50K", "$449", "$50K account and $449")
assert why(cards, sheets=[{"title": "$50K", "sub": "$449, paid once.", "rows": [], "proof": [[U, "$50K plan ... Price $449"]]}])
assert why(cards, conflicts=[{"title": "$50K has two prices", "values": [{"value": "$449", "proof": [[U, "$100K plan Price $449"]]}]}])


def rule(text, status, quote, more=""):
    return why(text, rules=[{"rule": "News", "status": status, "text": more, "proof": [[U, quote]] if quote else []}])


# the status must agree with the quote
assert rule("News trading is not allowed", "Allowed", "News trading is not allowed")
assert rule("News trading is not allowed", "Allowed", "allowed") and rule("EAs will not be allowed", "Allowed", "be allowed")  # "not" cut off
assert rule("You can't use EAs", "Allowed", "You can't use EAs") and rule("News trading is allowed", "Not allowed", "News trading is allowed")
assert not rule("News trading is allowed", "Allowed", "News trading is allowed")
assert not rule("There are no restrictions on news trading", "Allowed", "There are no restrictions on news trading")
assert not rule("Hedging is strictly prohibited", "Not allowed", "Hedging is strictly prohibited")
assert rule("Copy trading is no longer permitted", "Allowed", "Copy trading is no longer permitted")
assert rule("FTMO restricts orders around news", "Allowed", "FTMO restricts orders around news")
assert not rule("It does not have any restrictions on weekends", "Allowed", "It does not have any restrictions on weekends")
ask = "Is news trading allowed? Yes, on every plan"
assert rule(ask, "Allowed", "Is news trading allowed?") and rule(ask, "Allowed", "Is news trading allowed") and not rule(ask, "Allowed", ask)
assert rule("News", "Maybe", "News")
# "Not stated" stands alone
assert rule("x", "Not stated", "", "but payouts are capped at $500") and not rule("x", "Not stated", "")
assert why("x", sheets=[{"title": "$50K", "rows": [{"rule": "Cap", "all": "Not stated, but 50% is usual"}]}])
# only the firm's own website
assert p.check({**rep(), "sites": []}, pages) and p.check({**rep(), "sites": ["y.com"]}, pages)
p.stay("https://x.com/a", "https://help.x.com/b")
for final in ("https://y.com/a", "https://x.com.y.com/a", ""):
    try:
        p.stay("https://x.com/a", final)
        raise SystemExit(f"{final!r} should be refused")
    except p.Left:
        pass
tab = '{"params":{"request_type":"main frame","url":"%s"}},\n{"params":{"request_type":"other","url":"https://cdn.net/a.js"}},\n'
assert p.landed(tab % "https://x.com/a" + tab % "https://y.com/") == "https://y.com/" and p.landed("") == ""


def moved(url):
    raise p.Left("this link leaves x.com and goes to y.com")


# a slow page is tried again without waiting, and never stops the others
import subprocess
calls, real = [], (p.get, p.chrome, p.landed, p.render)
p.landed = lambda log: "https://x.com/"


def fake(first, second):
    answers = [first, second]
    p.chrome = lambda *a: (calls.append("--virtual-time-budget=20000" in a), answers.pop(0))[1]
    p.get = lambda url: ""
    calls.clear()
    return p.page("https://x.com/slow")


full = "<p>" + "word " * 600 + "</p>"
assert fake(("<p>half</p>", True), (full, True))[1] == "SLOW, parts may be missing" and calls == [True, False]
assert fake((full, False), None)[1] == "" and calls == [True]
assert fake(("", True), ("", True)) == (None, "NOT SAVED: too slow, nothing readable after two tries")
p.get, p.chrome, p.landed, p.render = real
p.browser, run = lambda: "x", subprocess.run


def hang(*a, **k):
    raise subprocess.TimeoutExpired("x", 40)


p.subprocess.run = hang
assert p.chrome("--dump-dom") == ("", True)
p.subprocess.run = run

p.get, p.render = moved, lambda url: 1 / 0  # a redirect is never opened again in the browser
assert p.page("https://x.com/a") == (None, "NOT SAVED: this link leaves x.com and goes to y.com")
two = p.norm("tab_title: A\nPrice: $10\ntab_title: B\nPrice: $20")
assert p.on_page("tab_title: A ... Price: $10", two) and not p.on_page("tab_title: A ... Price: $20", two)  # right tab only
assert p.base("help.ftmo.com") == "ftmo.com" and p.base("www.a.co.uk") == "a.co.uk"
h = '<p>Hi</p><script>self.__next_f.push([1,"{\\"tab_title\\":\\"$$100K\\",\\"val_text\\":\\"$$249\\",\\"className\\":\\"x\\"}"])</script>'
assert p.embedded(h) == ["tab_title: $100K", "val_text: $249"], p.embedded(h)
assert p.embedded('<script>var t={"profit_target":"8%","fee":"$249"}</script>') == ["profit_target: 8%", "fee: $249"]
print("ok")
