import csv, random
import os
from datetime import date, timedelta

random.seed(42)
start = date(2026, 11, 3)
clients = {
    "BrightSmile Dental": (200, 20, 800),
    "UrbanFit Gym":       (150, 15, 600),
    "Sunrise Bakery":     (80, 8, 350),
    "TechNest Software":  (400, 12, 1500),
}

def noise(v, pct=0.08):
    return v * random.gauss(1, pct)

rows = []
for client, (spend, leads, visits) in clients.items():
    for d in range(1, 31):
        day = start + timedelta(days=d - 1)
        wk = 0.85 if day.weekday() >= 5 else 1.0  # weekend dip
        s, l, v = noise(spend), noise(leads) * wk, noise(visits) * wk

        # planted problems
        if client == "BrightSmile Dental" and 22 <= d <= 26:
            l *= 0.25                      # leads drop, spend unchanged
        if client == "UrbanFit Gym" and 18 <= d <= 20:
            s *= 3                         # budget runaway, no extra leads
        if client == "Sunrise Bakery" and 25 <= d <= 28:
            v *= 0.35                      # website traffic collapse
        if client == "Sunrise Bakery" and d == 12:
            s = 0                          # campaign accidentally paused
        if client == "TechNest Software" and 27 <= d <= 30:
            v *= 3; l *= 0.1               # traffic spike, almost no leads

        rows.append([day.isoformat(), client, round(s, 2),
                     max(0, round(l)), max(0, round(v))])

rows.sort(key=lambda r: (r[0], r[1]))
out_path = os.path.join(os.path.dirname(__file__), "clients.csv")
with open(out_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["date", "client", "ad_spend", "leads", "website_visits"])
    w.writerows(rows)
print(len(rows), "rows written to", out_path)