"""Offline MyJ6 check. Run from repository root: python myj6_offline.py 2026-12-25
Uses final historical results, not point-in-time publication timestamps.
Never writes forecasts or changes strategy. Requires stable 39-machine layout.
"""
import json
import math
import sys
from datetime import date, datetime, timedelta, time
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo


def evaluate(end, root=Path("history"), keep_top3=False):
    one = timedelta(days=1)
    numbers = list(range(2201, 2240))
    history, scores, skipped = [], [], []
    weights = [0.] * 7
    for i in range(45):
        day = end - (44-i)*one
        data = json.loads((root/"machines"/str(day)/"myj6.json").read_text())
        rows = {r["number"]: r for r in data}
        if len(data) != 39 or sorted(rows) != numbers or any(
            r["date"] != str(day) or r["model_id"] != "myj6" or
            any(type(r[k]) is not int for k in ("games", "bb", "rb", "difference")) or
            min(r["games"],r["bb"],r["rb"]) < 0 or r["bb"]+r["rb"] > r["games"]
            for r in data):
            raise ValueError(f"Missing or invalid rows: {day}")
        if i < 3:
            history.append(rows)
            continue

        def features(n):
            last = history[-1][n]
            recent = [h[n] for h in history[-3:]]
            games = sum(r["games"] for r in recent)
            return [1, last["difference"]/2000, last["games"]/8000,
                    sum(r["difference"] for r in recent)/6000,
                    (sum(r["bb"] for r in recent)*270-games)/(games+3000),
                    (sum(r["rb"] for r in recent)*320-games)/(games+3000),
                    int(last["games"] <= 1000 and last["difference"] < 0)]

        x = {n:features(n) for n in numbers}
        prob = {n:1/(1+math.exp(-sum(w*v for w,v in zip(weights,x[n])))) for n in numbers}
        gains = {n:rows[n]["difference"] for n in numbers}
        path = root/"forecasts"/f"{day}.json"
        if i >= 15:
            f = json.loads(path.read_text()) if path.exists() else {}
            m = f.get("models",{}).get("myj6",{})
            if m.get("status") != "ready":
                skipped.append(str(day))
            else:
                stamp = datetime.fromisoformat(f["created_at"]).astimezone(ZoneInfo("Asia/Tokyo"))
                if stamp.date()!=day or stamp.time()>time(8,50) or f["date"]!=str(day):
                    raise ValueError(f"Check forecast time {day}")
                rank = [r["number"] for r in m["rankings"][m["selection"]["strategy"]]]
                if len(set(rank))!=len(rank) or len(rank)<10 or not set(rank)<=set(numbers):
                    raise ValueError(f"Invalid ranks {day}")
                # Rerank only machines eligible in that morning's saved forecast.
                cut = 3 if keep_top3 else 0
                trial = rank[:cut] + sorted(rank[cut:],key=lambda n:-prob[n])
                scores.append((str(day),mean(gains.values()),[gains[n] for n in rank[:10]],
                               [gains[n] for n in trial[:10]]))
        # One full-day gradient step after prediction, with L2 regularization.
        for k,w in enumerate(weights):
            weights[k] = .99*w + .25*mean((int(gains[n]>0)-prob[n])*x[n][k] for n in numbers)
        history.append(rows)
    if not scores:
        raise ValueError("No comparable forecasts")
    report = {"end":str(end),"days":len(scores),"excluded":skipped}
    for lo,hi in [(0,3),(3,10),(0,10)]:
        for j,name in [(2,"saved"),(3,"trial")]:
            values = [v for row in scores for v in row[j][lo:hi]]
            report[f"{name}_{lo+1}_{hi}"] = [len(values),sum(v>0 for v in values),
                round(mean(values),2), round(mean(values)-mean(r[1] for r in scores),2)]
        report[f"trial_better_days_{lo+1}_{hi}"] = sum(sum(r[3][lo:hi])>sum(r[2][lo:hi]) for r in scores)
    return report


if __name__ == "__main__":
    print("Metrics: count, positive count, mean difference, lift vs all 39")
    for fixed in (False, True):
        print("Keep top three:",fixed)
        print(json.dumps(evaluate(date.fromisoformat(sys.argv[1]),keep_top3=fixed),indent=2))
