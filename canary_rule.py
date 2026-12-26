"""Task 4: Canary Rollout Controller - a simple stop / go-on rule.

Reads history/, cleans it, and replays all 40 past canary rollouts minute by
minute through should_stop(). Standard library only.

    python canary_rule.py              # try every limit set, print the table
    python canary_rule.py --verbose    # also show the decision for every run
"""
import argparse
import csv
from pathlib import Path

HISTORY = Path(__file__).resolve().parent / "history"


# --- Loading the old data -------------------------------------------------

def load_metrics(folder=HISTORY):
    """Per run, per minute: {"baseline": [requests, errors_5xx], "canary": [...]}.

    The old scraper had three bugs, handled here:
      1. Some rows are written twice (exact copies). We count each row once.
      2. Some route names have a trailing slash (/v1/search/ and /v1/search).
         We add up all routes, so this cannot split a route in two.
      3. Some minutes are missing. We just skip them: there is nothing to judge.
    """
    seen, runs = set(), {}
    with open(folder / "canary_metrics.csv", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        col = {name: i for i, name in enumerate(header)}
        for values in reader:
            key = tuple(values)
            if key in seen:
                continue
            seen.add(key)
            minute = int(values[col["minute"]])
            slot = runs.setdefault(values[col["run_id"]], {}).setdefault(
                minute, {"baseline": [0, 0], "canary": [0, 0]})
            group = slot[values[col["group"]]]
            group[0] += int(values[col["requests"]])
            group[1] += int(values[col["errors_5xx"]])
    return {run: dict(sorted(minutes.items())) for run, minutes in runs.items()}


def load_outcomes(folder=HISTORY):
    with open(folder / "outcomes.csv", newline="", encoding="utf-8") as f:
        return {row["run_id"]: row["outcome"] for row in csv.DictReader(f)}


def error_share(requests, errors):
    return errors / requests if requests else 0.0


# --- The rule -------------------------------------------------------------

def should_stop(base_requests, base_errors, canary_requests, canary_errors,
                ratio=2.0, min_requests=200, min_gap=0.0):
    """True = stop (roll back), False = go on.

    Stop only when all three are true:
      - the canary has served at least `min_requests` requests (enough to judge),
      - the canary's error share is more than `ratio` times the baseline's,
      - and it is at least `min_gap` higher (e.g. 0.01 = 1 percentage point),
        so a jump from 0.1% to 0.3% on a quiet night does not count.
    """
    if canary_requests < min_requests:
        return False
    base = error_share(base_requests, base_errors)
    canary = error_share(canary_requests, canary_errors)
    return canary > ratio * base and canary - base >= min_gap


def judge_run(minutes, window=None, warmup=0, **limits):
    """Walk through one run minute by minute. Return the minute we stop at, or None.

    Each minute we add up the numbers of the last `window` minutes (None = since the
    start of the run) for both versions, so they are compared over the same minutes.
    The first `warmup` minutes are skipped: a fresh server with a cold cache often
    throws a few errors and then settles down.
    """
    keys = [m for m in minutes if m >= warmup]
    for i, minute in enumerate(keys):
        use = keys[: i + 1] if window is None else [m for m in keys[: i + 1] if m > minute - window]
        b = [sum(minutes[m]["baseline"][k] for m in use) for k in (0, 1)]
        c = [sum(minutes[m]["canary"][k] for m in use) for k in (0, 1)]
        if should_stop(b[0], b[1], c[0], c[1], **limits):
            return minute
    return None


def backtest(metrics, outcomes, window=None, **limits):
    """Return (bad releases stopped, good releases stopped by mistake, per-run decisions)."""
    decisions = {run: judge_run(metrics[run], window, **limits) for run in sorted(metrics)}
    caught = sum(1 for r, m in decisions.items() if m is not None and outcomes[r] == "bad")
    false_stops = sum(1 for r, m in decisions.items() if m is not None and outcomes[r] == "good")
    return caught, false_stops, decisions


# Each limit set we tried, in order. The last one is the chosen rule.
LIMIT_SETS = [
    ("A: example rule", dict(ratio=2.0, min_requests=200, min_gap=0.0, window=None, warmup=0)),
    ("B: last 3 minutes only", dict(ratio=2.0, min_requests=200, min_gap=0.0, window=3, warmup=0)),
    ("C: B + gap of 1 point", dict(ratio=2.0, min_requests=200, min_gap=0.01, window=3, warmup=0)),
    ("D: C + skip first minute", dict(ratio=2.0, min_requests=200, min_gap=0.01, window=3, warmup=1)),
    ("E: whole run, skip 2 min, gap 0.5", dict(ratio=2.0, min_requests=200, min_gap=0.005, window=None, warmup=2)),
    ("F: E with ratio 3 (chosen)", dict(ratio=3.0, min_requests=200, min_gap=0.005, window=None, warmup=2)),
]
CHOSEN = LIMIT_SETS[-1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    metrics, outcomes = load_metrics(), load_outcomes()
    bad_total = sum(1 for o in outcomes.values() if o == "bad")
    good_total = len(outcomes) - bad_total

    print(f"{len(metrics)} runs ({bad_total} bad, {good_total} good)\n")
    print("| Limits | ratio | min requests | min gap | window | warm-up | Bad stopped | Good stopped by mistake |")
    print("|---|---|---|---|---|---|---|---|")
    for name, lim in LIMIT_SETS:
        caught, false_stops, decisions = backtest(metrics, outcomes, **lim)
        window = "whole run" if lim["window"] is None else f"{lim['window']} min"
        print(f"| {name} | {lim['ratio']} | {lim['min_requests']} | {lim['min_gap'] * 100:g} pt | {window} | {lim['warmup']} min "
              f"| {caught} of {bad_total} | {false_stops} of {good_total} |")

    name, lim = CHOSEN
    caught, false_stops, decisions = backtest(metrics, outcomes, **lim)
    print(f"\nChosen rule: {name}")
    for run, minute in decisions.items():
        outcome = outcomes[run]
        said = "go on (never stopped)" if minute is None else f"stop at minute {minute}"
        right = (minute is not None) == (outcome == "bad")
        if args.verbose or not right:
            print(f"  {run} {outcome:4}  {said:24} {'ok' if right else 'MISTAKE'}")


if __name__ == "__main__":
    main()
