# Task 4: Canary Rollout Controller

Kathavan Audio Pvt Ltd, its releases and its traffic are fictional, made up for a Torodo internship task. All data is synthetic.

This is a simple rule that decides, minute by minute during a canary release, whether to **stop** (send everyone back to the old version) or **go on**. It was tried on all 40 past rollouts in [history/](history/).

| File | What it is |
|---|---|
| [canary_rule.py](canary_rule.py) | Loads and cleans the data, has the rule `should_stop()`, and replays all 40 runs with each set of limits |
| [results.txt](results.txt) | Output of `python canary_rule.py --verbose`: the limits table and the decision for every run |
| [make_charts.py](make_charts.py) | Draws the two charts. Its output (the numbers per minute) is in [charts-data.txt](charts-data.txt) |
| [charts/R01.svg](charts/R01.svg), [charts/R26.svg](charts/R26.svg) | The two charts |
| [tests/test_canary_rule.py](tests/test_canary_rule.py) | The tests, with small made-up numbers. Output in [test-output.txt](test-output.txt) |

Standard-library Python only. Run it with:

```
python canary_rule.py --verbose     # the limits table and every decision
python make_charts.py               # the two charts
python -m unittest -v               # the tests
```

## 1. Cleaning the data first

The old scraper had bugs. Before judging anything, `load_metrics()` fixes three of them:

| Problem | Example | What the loader does |
|---|---|---|
| Some rows are written twice | `R01,3,canary,/v1/playback/,...` appears twice (63 copied rows in all) | Counts each row only once |
| The same route has two names | `/v1/search` and `/v1/search/`, `/v1/playback` and `/v1/playback/` | Adds all routes together, so the name doesn't matter |
| Some minutes are missing | R06 has no minutes 2 and 3; R12 has no 3 and 4; also R09 and R29 | Skips them, there is nothing to judge |

Without the first fix, the copied minutes would count their requests and errors twice.

## 2. One release, minute by minute: two charts

Share of errors = `errors_5xx / requests`, for each minute, for the old version (baseline) and the new one (canary). The numbers are in [charts-data.txt](charts-data.txt).

**R01, a good release.** Both lines stay below 0.6% and cross each other. They just bounce around because there are only a few errors.

![R01 chart](charts/R01.svg)

**R26, a bad release (memory leak).** The new version starts normal, then its errors grow every minute up to 3%, while the old one stays around 0.2%.

![R26 chart](charts/R26.svg)

## 3. The rule

```python
def should_stop(base_requests, base_errors, canary_requests, canary_errors,
                ratio=3.0, min_requests=200, min_gap=0.005):
    if canary_requests < min_requests:
        return False
    base = error_share(base_requests, base_errors)
    canary = error_share(canary_requests, canary_errors)
    return canary > ratio * base and canary - base >= min_gap
```

`judge_run()` walks through a run minute by minute. After each minute it adds up the numbers so far for both versions (always over the same minutes) and asks `should_stop()`. The first "stop" ends the run.

## 4. Changing the limits: the table

Each row was tried on all 40 runs (10 bad, 30 good). "Gap" is how many percentage points higher the new version's error share must be. "Window" is which minutes are added up. "Warm-up" is how many minutes at the start are skipped.

| Limits | ratio | min requests | min gap | window | warm-up | Bad stopped | Good stopped by mistake |
|---|---|---|---|---|---|---|---|
| A: example rule | 2.0 | 200 | 0 pt | whole run | 0 min | 8 of 10 | 17 of 30 |
| B: last 3 minutes only | 2.0 | 200 | 0 pt | 3 min | 0 min | 10 of 10 | 24 of 30 |
| C: B + gap of 1 point | 2.0 | 200 | 1 pt | 3 min | 0 min | 5 of 10 | 1 of 30 |
| D: C + skip first minute | 2.0 | 200 | 1 pt | 3 min | 1 min | 5 of 10 | 0 of 30 |
| E: whole run, skip 2 min, gap 0.5 | 2.0 | 200 | 0.5 pt | whole run | 2 min | 6 of 10 | 2 of 30 |
| **F: E with ratio 3 (chosen)** | **3.0** | **200** | **0.5 pt** | **whole run** | **2 min** | **6 of 10** | **1 of 30** |

What each change taught me:

- **A** catches 8 bad releases, but only because it stops almost everything. It stops 17 good releases too. When the old version has 1 error in 1000 requests, the new one only needs 2 or 3 errors to be "twice as bad".
- **B** is even worse. With only 3 minutes of data the numbers are smaller and jump around more.
- **C** adds a minimum gap of 1 percentage point. This removes almost all the false stops, because a few random errors are never 1 point higher. But it misses one more bad release.
- **D** skips the first minute. R03 ("cold cache after deploy") had a few errors right after the deploy and then was fine. That gives 0 false stops but only 5 caught.
- **E and F** go back to the whole run, skip the first 2 minutes and lower the gap to 0.5 points. This also catches R37 (creator uploads failing). Raising the ratio from 2 to 3 (F) removed one of E's two false stops.

**I chose F.** It catches 6 of 10 bad releases with only 1 false stop. D has no false stops but misses R37. A missed bad release reaches every user, while a false stop only means running the canary again, so one extra catch is worth one false stop.

## 5. The tests

[tests/test_canary_rule.py](tests/test_canary_rule.py) has four tests with small made-up numbers, and all pass ([test-output.txt](test-output.txt)):

1. Stops when the new version clearly has more errors: old 2 in 1000, new 10 in 250.
2. Goes on when there are too few requests: new 5 in 100 looks bad, but 100 requests is too few.
3. Goes on when both versions have the same error share: 3% each, like a database problem that hits every server.
4. Skips the warm-up minutes: errors only in minutes 0 and 1 don't cause a stop.

## 6. The rule in plain words, its mistakes, and what a person must still decide

**The rule.** Wait until the new version has served at least 200 requests, and ignore the first 2 minutes after the deploy, because a fresh server often throws a few errors while it warms up. Then, after every minute, compare the share of failed requests (5xx errors) on the new version with the old version over the same minutes. Stop the release and send everyone back to the old version if the new one fails **more than 3 times as often** and **at least 0.5 percentage points more** (for example 0.8% against 0.2%). Otherwise go on. The second condition is there because with very few errors, "3 times as many" can just mean 3 errors instead of 1, which is luck, not a bug. Comparing against the old version over the same minutes also means a problem that hits every server, like the database failovers in R10 and R28, doesn't stop the release.

**Its mistakes.** Over the 40 past rollouts it stopped 6 of the 10 bad releases (R04, R17, R26, R30, R37, R39), all within 3 to 7 minutes. It stopped 1 good release by mistake: R11, where the new version had 2 errors in 348 requests against 1 in 3,193 for the old one. That was bad luck with very small numbers. It missed 4 bad releases. A rule on 5xx errors can only catch these by luck (as rule B did, while also stopping 24 good ones), because they didn't produce more 5xx errors:

- R08, R22 and R33 were **slow** (database lock, missing index, logging change). The rule only looks at errors, not speed.
- R12 logged users out with **401** errors, which are 4xx, not 5xx.

To catch those, the rule would also need to check latency (from the `b25` to `binf` buckets) and 4xx errors per route.

**What a person must still decide.**
- How many false stops are acceptable in exchange for catching more bad releases. I chose 1 false stop for 6 catches, but that is a business choice.
- Whether a release that is meant to change things is fine. R19 was expected to give more 4xx on `/v1/upload`, and only the release notes say so.
- What to do when the rule says "go on" but the release is slow or logging people out, because this rule can't see that.
- Whether the limits still fit when the traffic changes, for example at night or during a sale.
- Whether to really roll back a stop that might be noise, like R11.
