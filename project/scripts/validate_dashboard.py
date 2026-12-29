"""Optional check: compares every number shown on the browser dashboard with SQL.

Opens ../web/index.html in Chromium, applies all filter combinations and reads the
figures from the page. Expected values come from data/model/fact_shipments.csv, a
different file from the one embedded in the page.

Requires: pip install duckdb playwright && playwright install chromium
"""
import itertools
import os
from pathlib import Path

import duckdb
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"A": "Northline", "B": "Crestway"}
REGIONS = ["Northeast", "Midwest", "West", "South"]
SERVICES = ["Threshold", "Room of Choice", "White Glove"]

con = duckdb.connect()
con.execute(f"""
    CREATE TABLE f AS
    SELECT s.*, d.quarter FROM read_csv('{ROOT / "data/model/fact_shipments.csv"}') s
    JOIN read_csv('{ROOT / "data/model/dim_date.csv"}') d ON d.date = s.promised_date
    WHERE is_eligible = 1""")


def one(where, expr):
    return con.execute(f"SELECT {expr} FROM f WHERE {where}").fetchone()


def pct(hits, total):
    """One decimal, halves rounded up, in exact integer arithmetic."""
    if not total:
        return "–"
    tenths = (2000 * int(hits) + total) // (2 * total)
    return f"{tenths // 10}.{tenths % 10}%"


def rate(where, column="is_on_time"):
    return pct(*one(where, f"sum({column}), count(*)"))


def expected(quarter, item, service):
    base = " AND ".join(["true"] + [f"{c} = '{v}'" for c, v in
                                    (("item_type", item), ("delivery_type", service)) if v])
    w = base + (f" AND quarter = '{quarter}'" if quarter else "")
    n, k = one(w, "count(*), sum(is_on_time)")
    k = k or 0
    out = {"hero": rate(w), "on_time": f"{k:,}", "late": f"{n - k:,}"}
    for c in "AB":
        m, hits = one(f"{w} AND carrier_code = '{c}'", "count(*), sum(is_on_time)")
        out[f"rate_{c}"] = pct(hits, m)
        if m:
            out[f"late_blocks_{c}"] = (200 * int(m - hits) + m) // (2 * m)
        for g in REGIONS:
            out[f"lane_{c}_{g}"] = rate(f"{w} AND carrier_code = '{c}' AND region = '{g}'")
    out["trend"] = [pct(hits, m) for c in "AB" for hits, m in con.execute(
        f"SELECT sum(is_on_time), count(*) FROM f WHERE {base} AND carrier_code = '{c}' GROUP BY quarter ORDER BY quarter").fetchall()]
    late = f"{w} AND is_on_time = 0"
    ranked = lambda col, cond: [(str(a), b) for a, b in con.execute(
        f"SELECT {col} k, count(*) n FROM f WHERE {cond} GROUP BY 1 ORDER BY n DESC, k").fetchall()]
    name = "CASE carrier_code WHEN 'A' THEN 'Northline' ELSE 'Crestway' END"
    out["path"] = []
    if n - k:
        carriers = ranked(name, late)
        cond = f"{late} AND {name} = '{carriers[0][0]}'"
        regions = ranked("region", cond)
        hand = ranked("CASE dc_handoff WHEN 'Left late' THEN 'Late' ELSE 'On time' END", f"{cond} AND region = '{regions[0][0]}'")
        out["path"] = [f"{a} {b}" for a, b in carriers + regions] + sorted(f"{a} {b}" for a, b in hand)
    out["handoff"] = [rate(f"{w} AND dc_handoff = '{h}'") for h in ("Left on time", "Left late")]
    out["dots"] = n - k
    med = one(late, "median(hours_late)")[0]
    out["median"] = None if med is None else med
    out["orders"] = [rate(f"{w} AND delivery_type = '{s}'") for s in SERVICES] + \
                    [rate(f"{w} AND item_type = '{s}'") for s in ("Standard", "Bulky")]
    out["rules"] = [rate(w, c) for c in ("is_on_time", "is_on_time_misread_clock",
                                              "is_on_time_current_promise", "is_on_time_both_mistakes")]
    return out


READ = """() => {
  const all = (s, r = document) => [...r.querySelectorAll(s)], txt = e => e.textContent.trim();
  const go = p => { location.hash = p; draw(); }, gap = id => all('#' + id + ' svg text.bold').map(txt), out = {};
  go('on-time');
  out.hero = txt($('hero')); [out.on_time, out.late] = all('#counts b').map(txt);
  all('#duel > div').forEach((d, i) => out['rate_' + 'AB'[i]] = d.querySelector('h2 b') ? txt(d.querySelector('h2 b')) : '–');
  out.waffle = all('#duel svg:not(.mark)').map(s => all('rect', s).filter(r => r.getAttribute('fill') === 'var(--bad)').length);
  out.trend = all('#trend [aria-label]').map(e => e.getAttribute('aria-label').split(' ')[0]);
  go('where');
  out.path = all('#path .node').map(n => n.firstChild.textContent + ' ' + txt(n.querySelector('b')).replace(',', ''));
  const cells = all('#lanes .lane').map(e => txt(e).replace(/[✓✕]/, ''));
  ['A', 'B'].forEach((c, i) => ['Northeast', 'Midwest', 'West', 'South'].forEach((g, j) => out['lane_' + c + '_' + g] = cells[i * 4 + j]));
  out.handoff = all('#handoff svg text').map(txt).filter(t => /^[\\d.]+%$/.test(t));
  go('how-late');
  out.dots = all('#dots g').length;
  const m = all('#dots svg text').map(txt).find(t => t.startsWith('Half')); out.median = m ? +m.match(/[\\d.]+/)[0] : null;
  out.orders = gap('orders'); out.rules = gap('rules');
  return out; }"""

checks, failures = 0, []
with sync_playwright() as p:
    path = os.environ.get("CHROME_PATH")
    browser = p.chromium.launch(executable_path=path, args=["--no-sandbox"] if path else [])
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.on("pageerror", lambda e: failures.append(("page error", str(e))))
    page.goto((ROOT.parent / "web/index.html").as_uri())
    quarters = ["", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"]
    for combo in itertools.product(quarters, ["", "Standard", "Bulky"], [""] + SERVICES):
        for box, value in zip(("#fq", "#fi", "#fd"), combo):
            page.select_option(box, value)
        got, want = page.evaluate(READ), expected(*combo)
        waffle = got.pop("waffle")
        for i, c in enumerate("AB"):
            if f"late_blocks_{c}" in want:
                got[f"late_blocks_{c}"] = waffle[i]
        # Empty groups have no figure on the page.
        for key in ("handoff", "orders", "rules"):
            want[key] = [v for v in want[key] if v != "–"]
        path_got = got["path"]
        got["path"] = path_got if len(path_got) < 2 else path_got[:-2] + sorted(path_got[-2:]) \
            if len([x for x in path_got if x.startswith(("Late ", "On time "))]) == 2 else path_got
        for key, value in want.items():
            checks += 1
            if key == "median":
                shown = got[key]
                ok = value is None and shown is None or value is not None and shown is not None \
                    and abs(shown - value) <= (0.0501 if value < 1.5 else 0.501)
            else:
                ok = got.get(key) == value
            if not ok:
                failures.append((combo, key, "page", got.get(key), "SQL", value))
    browser.close()

for failure in failures[:20]:
    print("FAIL", *failure)
print(f"{checks - len(failures)} of {checks} dashboard checks pass across 60 filter combinations")
raise SystemExit(bool(failures))
