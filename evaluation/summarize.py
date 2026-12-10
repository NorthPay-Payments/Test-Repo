"""Summarise eval_results.jsonl into a markdown table. argv: results.jsonl"""
import json
import statistics
import sys
from collections import Counter

with open(sys.argv[1], encoding="utf-8") as f:
    rows = [json.loads(line) for line in f if line.strip()]
tickets = sorted({r["ticket"] for r in rows})


def stats(rs, key):
    vals = [r[key] for r in rs if r[key] is not None]
    if not vals:
        return "–"
    return f"{statistics.mean(vals):,.0f} ({min(vals):,}–{max(vals):,})" if key == "tokens" else \
        f"{statistics.mean(vals):.1f} ({min(vals):.1f}–{max(vals):.1f})"


print("| Ticket | Seeded bug caught | Caught on the right criterion | Correct change passed | Avg tokens (range) | Avg seconds (range) | Avg attempts |")
print("| --- | --- | --- | --- | --- | --- | --- |")
allc, alls = [], []
for t in tickets + ["All"]:
    rs = rows if t == "All" else [r for r in rows if r["ticket"] == t]
    s = [r for r in rs if r["variant"] == "seeded"]; c = [r for r in rs if r["variant"] == "correct"]
    att = statistics.mean(r["iterations"] or 0 for r in rs)
    print(f"| {t} | {sum(r['right'] for r in s)}/{len(s)} | {sum(r['seeded_ac_hit'] for r in s)}/{len(s)} "
          f"| {sum(r['right'] for r in c)}/{len(c)} | {stats(rs, 'tokens')} | {stats(rs, 'seconds')} | {att:.1f} |")

print("\nOutcomes that were not the expected one:")
for r in rows:
    if not r["right"]:
        print(f"- {r['ticket']} {r['variant']} run {r['run']}: {r['status']} {r['errors']} :: "
              f"{(r['error_messages'] or [''])[0][:250]}")
print("\nStatus counts:", dict(Counter((r["variant"], r["status"]) for r in rows)))
