"""Generate the synthetic raw extracts for the Clearhaven Home on-time delivery case.

Everything here is fictional. The Q3 2026 cohort is built from fixed cell counts so it
reconciles to the case reference (1,000 completed deliveries, 920 on time; Carrier A
480/500, Carrier B 440/500). Earlier quarters are drawn at random from the rates below.

Standard library only. Usage: python scripts/generate_data.py
"""
import csv
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SEED = 20260707
rng = random.Random(SEED)
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
UTC = timezone.utc
EXTRACT_AT = datetime(2026, 10, 12, 6, 0, tzinfo=UTC)

CARRIERS = {"A": "Northline Delivery", "B": "Crestway Logistics"}
B_NAME_VARIANTS = ["CRESTWAY LOGISTICS", "Crestway Logistics ", "Crestway"]
STATES = {
    "Northeast": [("NY", "America/New_York"), ("NJ", "America/New_York"),
                  ("PA", "America/New_York"), ("MA", "America/New_York")],
    "Midwest": [("OH", "America/New_York"), ("IL", "America/Chicago"),
                ("MN", "America/Chicago"), ("MO", "America/Chicago")],
    "South": [("GA", "America/New_York"), ("NC", "America/New_York"),
              ("VA", "America/New_York"), ("TX", "America/Chicago")],
    "West": [("CA", "America/Los_Angeles"), ("WA", "America/Los_Angeles"),
             ("AZ", "America/Phoenix"), ("CO", "America/Denver")],
}
DC_TZ = {"Northeast": "America/New_York", "Midwest": "America/New_York",
         "South": "America/New_York", "West": "America/Los_Angeles"}

# US federal holidays, observed dates.
HOLIDAYS = {
    date(2025, 10, 13): "Columbus Day", date(2025, 11, 11): "Veterans Day",
    date(2025, 11, 27): "Thanksgiving Day", date(2025, 12, 25): "Christmas Day",
    date(2026, 1, 1): "New Year's Day", date(2026, 1, 19): "Martin Luther King Jr. Day",
    date(2026, 2, 16): "Washington's Birthday", date(2026, 5, 25): "Memorial Day",
    date(2026, 6, 19): "Juneteenth", date(2026, 7, 3): "Independence Day (observed)",
    date(2026, 9, 7): "Labor Day", date(2026, 10, 12): "Columbus Day",
    date(2026, 11, 11): "Veterans Day", date(2026, 11, 26): "Thanksgiving Day",
    date(2026, 12, 25): "Christmas Day",
}

# Q3 2026 design: (carrier, region) -> clean handoff (n, late), late handoff (n, late)
Q3 = {
    ("A", "Northeast"): ((140, 3), (10, 2)), ("A", "Midwest"): ((131, 3), (9, 2)),
    ("A", "South"): ((78, 3), (12, 3)), ("A", "West"): ((112, 3), (8, 1)),
    ("B", "Northeast"): ((83, 4), (7, 2)), ("B", "Midwest"): ((92, 4), (8, 2)),
    ("B", "South"): ((140, 14), (70, 27)), ("B", "West"): ((92, 5), (8, 2)),
}
QUARTERS = {
    "2025Q4": (date(2025, 10, 1), date(2025, 12, 31)),
    "2026Q1": (date(2026, 1, 1), date(2026, 3, 31)),
    "2026Q2": (date(2026, 4, 1), date(2026, 6, 30)),
    "2026Q3": (date(2026, 7, 1), date(2026, 9, 30)),
    "2026Q4": (date(2026, 10, 13), date(2026, 10, 24)),
}
HIST_VOLUME = {"2025Q4": 1060, "2026Q1": 880, "2026Q2": 960}
# Carrier B in the South drifts: more late DC handoffs, and weaker linehaul too.
B_SOUTH = {"2025Q4": (0.10, 0.060, 0.25), "2026Q1": (0.13, 0.065, 0.28), "2026Q2": (0.22, 0.085, 0.34)}

shipments, promises, orders = [], [], []
counter = 0


def is_working(d):
    return d.weekday() != 6 and d not in HOLIDAYS


def next_working(d, days):
    while days > 0:
        d += timedelta(days=1)
        if is_working(d):
            days -= 1
    return d


def prev_working(d, days):
    while days > 0:
        d -= timedelta(days=1)
        if is_working(d):
            days -= 1
    return d


def at(d, hour, tz):
    base = datetime.combine(d, time(0), ZoneInfo(tz))
    return (base + timedelta(minutes=round(hour * 60))).astimezone(UTC)


def iso(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""


def pick_day(quarter):
    start, end = QUARTERS[quarter]
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    days = [d for d in days if is_working(d)]
    weights = [1.35 if d.month in (11, 12) else 1.0 for d in days]
    return rng.choices(days, weights)[0]


def add(carrier, region, quarter, late_handoff, late, status="DELIVERED", rewrite=None, defect=None):
    """Create one shipment plus its order and promise history."""
    global counter
    counter += 1
    sid, oid = f"SHP{counter:06d}", f"ORD{counter + 40000:06d}"
    state, tz = rng.choice(STATES[region])
    origin = region if rng.random() < 0.95 else rng.choice([r for r in STATES if r != region])
    base = 0.35 if carrier == "A" else 0.45
    odds = base / (1 - base) * (1.8 if late else 1.0)
    bulky = rng.random() < odds / (1 + odds)
    dtype = rng.choices(["Threshold", "Room of Choice", "White Glove"],
                        [20, 35, 45] if bulky else [60, 28, 12])[0]
    value = round(min(6500, rng.lognormvariate(7.25 if bulky else 5.75, 0.45)), 2)

    day = pick_day(quarter)
    window = rng.choices([12, 17, 20], [35, 40, 25])[0]
    promise = at(day, window, tz)

    # Warehouse handoff. Carrier B collects in the afternoon, Carrier A in the morning.
    lag = rng.choice([1, 2]) if late_handoff else rng.choice([2, 3, 4])
    pick_day_ = prev_working(day, lag)
    hour = rng.choice([8, 9, 10, 11]) if carrier == "A" else rng.choice([14, 15, 16, 17])
    sched = at(pick_day_, hour, DC_TZ[origin])
    released = sched + timedelta(minutes=rng.randint(130, 480)) if late_handoff \
        else sched - timedelta(minutes=rng.randint(20, 300))
    picked = max(sched, released) + timedelta(minutes=rng.randint(5, 70))

    delivered = None
    if status in ("DELIVERED", "RETURNED"):
        if not late:
            d = prev_working(day, 1) if (not late_handoff and lag >= 3 and rng.random() < 0.12) else day
            delivered = at(d, rng.uniform(max(8, window - 6), window - 0.05), tz)
        else:
            kind = rng.choices(["same_day", "next_day", "multi"],
                               [22, 46, 32] if late_handoff else [36, 44, 20])[0]
            if kind == "same_day":
                delivered = at(day, window + rng.uniform(0.2, 1.8 if window == 20 else 3.8), tz)
            else:
                shift = 1 if kind == "next_day" else rng.choices([2, 3, 4, 5, 7], [40, 25, 18, 10, 7])[0]
                delivered = at(next_working(day, shift), rng.uniform(8.5, 19), tz)

    created = at(prev_working(day, rng.randint(6, 14)), rng.uniform(8, 22), tz)
    log = [(promise, created, "ORIGINAL")]
    # About 4% of customers ask for a different day before the first promise falls due.
    if rng.random() < 0.04:
        first = at(prev_working(day, rng.randint(2, 4)), window, tz)
        asked = created + (first - created) * rng.uniform(0.2, 0.7)
        log = [(first, created, "ORIGINAL"), (promise, asked, "CUSTOMER_REQUEST")]
    if rewrite:
        new = at(delivered.astimezone(ZoneInfo(tz)).date(), 21.9, tz) \
            if rewrite == "covers" else promise + (delivered - promise) * 0.5
        log.append((new, promise + (min(delivered, new) - promise) * rng.uniform(-0.3, 0.8), "CARRIER_DELAY"))
    for seq, (p, c, reason) in enumerate(log, 1):
        promises.append([sid, seq, iso(p), iso(c), reason])

    if defect == "missing_scan":
        delivered = None
    elif defect == "impossible_scan":
        delivered = picked - timedelta(hours=rng.uniform(5, 40))
    # Carrier A sends UTC. Carrier B sends destination local time with no offset.
    feed = delivered if carrier == "A" or not delivered else delivered.astimezone(ZoneInfo(tz))
    name = CARRIERS[carrier]
    if carrier == "B" and rng.random() < 0.06:
        name = rng.choice(B_NAME_VARIANTS)
    loaded = (delivered or min(promise, EXTRACT_AT - timedelta(days=1))) + timedelta(hours=rng.uniform(8, 30))
    loaded = min(loaded, EXTRACT_AT)
    if status == "CANCELLED":
        released = picked = None
    if status == "IN_TRANSIT" and sched > EXTRACT_AT:
        released = picked = None
        status = "SCHEDULED"
    row = [sid, oid, name, origin, region, state, tz, iso(log[-1][0]), iso(feed), status, dtype,
           iso(sched), iso(released), iso(picked), iso(loaded)]
    shipments.append(row)
    # Feed defects: stale status rows and exact re-sends.
    u = rng.random()
    if status == "DELIVERED" and u < 0.012:
        stale = row.copy()
        stale[8], stale[9], stale[14] = "", "IN_TRANSIT", iso(picked + timedelta(hours=3))
        shipments.append(stale)
    elif u < 0.018:
        shipments.append(row.copy())
    orders.append([oid, iso(created), f"{value:.2f}", int(bulky)])


def add_exceptions(quarter, counts):
    for (carrier, status, defect), n in counts.items():
        for _ in range(n):
            regions = ["South"] * (5 if carrier == "B" else 2) + ["Northeast", "Midwest", "West"] * 2
            add(carrier, rng.choice(regions), quarter, rng.random() < 0.12,
                status == "RETURNED" and rng.random() < 0.2, status, defect=defect)


# History: random draws.
for q, volume in HIST_VOLUME.items():
    cells = list(Q3)
    weights = [sum(x[0] for x in Q3[c]) for c in cells]
    for carrier, region in rng.choices(cells, weights, k=volume):
        share, p_clean, p_late = 0.08, 0.026 if carrier == "A" else 0.045, 0.18 if carrier == "A" else 0.24
        if (carrier, region) == ("B", "South"):
            share, p_clean, p_late = B_SOUTH[q]
        if q == "2025Q4":
            p_clean *= 1.25  # peak season
        handoff = rng.random() < share
        late = rng.random() < (p_late if handoff else p_clean)
        rewrite = None
        if late:
            hide = (0.12 if carrier == "A" else {"2025Q4": 0.12, "2026Q1": 0.18, "2026Q2": 0.28}[q])
            rewrite = "covers" if rng.random() < hide else None
        add(carrier, region, q, handoff, late, rewrite=rewrite)
    add_exceptions(q, {("A", "CANCELLED", None): 16, ("B", "CANCELLED", None): 18,
                       ("A", "RETURNED", None): 9, ("B", "RETURNED", None): 11,
                       ("A", "DELIVERED", "missing_scan"): 1, ("B", "DELIVERED", "missing_scan"): 3,
                       ("B", "DELIVERED", "impossible_scan"): 2})

# Q3 2026: exact counts.
plan = []
for (carrier, region), ((n0, l0), (n1, l1)) in Q3.items():
    plan += [[carrier, region, False, i < l0, None] for i in range(n0)]
    plan += [[carrier, region, True, i < l1, None] for i in range(n1)]
for carrier, covers, partial in (("A", 3, 1), ("B", 22, 4)):
    late_rows = [p for p in plan if p[0] == carrier and p[3]]
    chosen = rng.sample(late_rows, covers + partial)
    for i, p in enumerate(chosen):
        p[4] = "covers" if i < covers else "partial"
rng.shuffle(plan)
for carrier, region, handoff, late, rewrite in plan:
    add(carrier, region, "2026Q3", handoff, late, rewrite=rewrite)
add_exceptions("2026Q3", {("A", "CANCELLED", None): 17, ("B", "CANCELLED", None): 21,
                          ("A", "RETURNED", None): 9, ("B", "RETURNED", None): 13,
                          ("A", "IN_TRANSIT", None): 4, ("B", "IN_TRANSIT", None): 11,
                          ("A", "DELIVERED", "missing_scan"): 2, ("B", "DELIVERED", "missing_scan"): 4,
                          ("A", "DELIVERED", "impossible_scan"): 1, ("B", "DELIVERED", "impossible_scan"): 3})
# Not yet due at the extract.
add_exceptions("2026Q4", {("A", "IN_TRANSIT", None): 34, ("B", "IN_TRANSIT", None): 36})

shipments.sort(key=lambda r: (r[14], r[0]))


def write(name, header, rows):
    with open(RAW / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"{name}: {len(rows):,} rows")


RAW.mkdir(parents=True, exist_ok=True)
write("shipments.csv", ["shipment_id", "order_id", "carrier", "origin_region", "destination_region",
                        "destination_state", "destination_timezone", "promised_at", "delivered_at",
                        "shipment_status", "delivery_type", "scheduled_pickup_at", "dc_released_at",
                        "picked_up_at", "record_loaded_at"], shipments)
write("promise_log.csv", ["shipment_id", "change_seq", "promised_at", "changed_at", "change_reason"], promises)
write("orders.csv", ["order_id", "ordered_at", "order_value", "bulky_item_flag"], orders)
write("carriers.csv", ["carrier_code", "carrier_name", "delivered_at_basis", "sla_target"],
      [["A", CARRIERS["A"], "UTC", 0.95], ["B", CARRIERS["B"], "DESTINATION_LOCAL", 0.95]])
d, cal = date(2025, 10, 1), []
while d <= date(2026, 12, 31):
    cal.append([d.isoformat(), int(d in HOLIDAYS), HOLIDAYS.get(d, "")])
    d += timedelta(days=1)
write("calendar.csv", ["date", "holiday_flag", "holiday_name"], cal)
