"""Command line: `python -m collections_pipeline run` or `simulate`."""
import argparse
import csv
from datetime import date
from pathlib import Path
from statistics import mean

from .database import ROOT, load
from .engine import load_cadence, run
from .simulation import MONTHS, WARMUP, ablation, compare

PRIORITY = {"high_risk": "High", "standard": "Normal"}


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def command_run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    db = load(args.data, args.as_of, args.db)
    tasks, contacts = run(db, load_cadence())
    names = dict(db.execute("SELECT customer_id, name FROM crm_customers").fetchall())

    aging = [dict(r) for r in db.execute("SELECT * FROM aging ORDER BY past_due DESC")]
    write_csv(out / "aging.csv", aging, list(aging[0]))
    write_csv(out / "internal_tasks.csv", tasks, ["reference", "step", "customer_id", "amount", "note"])
    write_csv(out / "contact_queue.csv", [{**c, "invoices": " ".join(c["invoices"])} for c in contacts],
              ["customer_id", "customer", "contact", "segment", "step", "channel", "amount", "past_due", "oldest_days", "invoices"])

    # File ready to be mapped to CRM tasks. ExternalId avoids duplicates on a second import.
    crm = [dict(ExternalId=f"{t['reference']}:{t['step']}", Account=names[t["customer_id"]], Type="Internal",
                Subject=f"{t['step']} {t['reference']}", Priority="High", DueDate=args.as_of, Description=t["note"]) for t in tasks]
    crm += [dict(ExternalId=f"{c['customer_id']}:{args.as_of}", Account=c["customer"], Type=c["channel"],
                 Subject=f"{c['step']} collections contact", Priority=PRIORITY[c["segment"]], DueDate=args.as_of,
                 Description=f"${c['amount']:,.2f} in {len(c['invoices'])} invoice(s)") for c in contacts]
    write_csv(out / "crm_tasks.csv", crm, ["ExternalId", "Account", "Type", "Subject", "Priority", "DueDate", "Description"])
    (out / "message_drafts.md").write_text("# Message drafts (not sent)\n\n" + "\n\n---\n\n".join(
        f"## {c['customer']} ({c['step']}, {c['channel']})\n\n{c['message']}" for c in contacts) + "\n", encoding="utf-8")

    print(f"As of {args.as_of}")
    print(f"Open balance: ${sum(a['total_open'] for a in aging):,.2f} | Past due: ${sum(a['past_due'] for a in aging):,.2f}")
    print(f"New internal tasks: {len(tasks)} | New customer contacts: {len(contacts)}")
    print(f"Files saved in {out}")


def command_simulate(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    result = compare(args.seed)
    b, a = result["before"], result["after"]
    print(f"DSO:         {b['dso']:.1f} -> {a['dso']:.1f} days ({result['dso_change']:+.1%})")
    print(f"Delinquency: {b['delinquency']:.1%} -> {a['delinquency']:.1%} ({result['delinquency_change']:+.1%})")
    print("\nAverage of 20 random portfolios [min, max]")
    for name, runs in ablation().items():
        cells = [f"{mean(runs[k]):+.0%} [{min(runs[k]):+.0%}, {max(runs[k]):+.0%}]" for k in ("dso_change", "delinquency_change")]
        print(f"  {name:<24} DSO {cells[0]:<22} Delinquency {cells[1]}")

    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [2.2, 1]})
    months = range(WARMUP, MONTHS + 1)
    for data, label, color in ((b, "Manual", "#98A2B3"), (a, "Automated", "#1F3A5F")):
        left.plot(months, data["dso_by_month"], color=color, lw=2.5)
        left.text(MONTHS + 0.2, data["dso_by_month"][-1], label, color=color, va="center", weight="bold")
    left.set(title="DSO (days)", xlabel="Simulated month", ylim=(0, None), xlim=(WARMUP, MONTHS + 2.6), xticks=range(WARMUP, MONTHS + 1, 3))
    bars = right.bar(["Manual", "Automated"], [b["delinquency"] * 100, a["delinquency"] * 100], color=["#98A2B3", "#1F3A5F"], width=0.6)
    right.bar_label(bars, fmt="%.1f%%", padding=3)
    right.set(title="Billed amount unpaid 90+ days", ylim=(0, b["delinquency"] * 125))
    right.set_yticks([])
    for ax in (left, right):
        ax.spines[["top", "right"]].set_visible(False)
        ax.title.set_weight("bold")
    fig.text(0.01, 0.01, "Synthetic data. The result depends on the assumptions in simulation.py.", fontsize=8, color="#667085")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = Path(args.out)
    path.mkdir(parents=True, exist_ok=True)
    fig.savefig(path / "simulation.png", dpi=150)
    print(f"\nChart saved in {path / 'simulation.png'}")


def main():
    parser = argparse.ArgumentParser(prog="collections_pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    r = commands.add_parser("run", help="build aging, tasks, contact queue and message drafts")
    r.add_argument("--as-of", default="2026-12-31", type=lambda v: date.fromisoformat(v).isoformat())
    r.add_argument("--data", default=ROOT / "data" / "training")
    r.add_argument("--db", default=":memory:", help="SQLite file that keeps the action log between runs")
    r.add_argument("--out", default="outputs")
    r.set_defaults(action=command_run)
    s = commands.add_parser("simulate", help="compare the manual and automated processes")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--out", default="outputs")
    s.set_defaults(action=command_simulate)
    args = parser.parse_args()
    args.action(args)


if __name__ == "__main__":
    main()
