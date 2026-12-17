"""Offline post-holdout diagnosis; never used by a policy or timed harness."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

STRATEGIES = ("direct", "reference", "retransmit")
WEIGHT = 65536
WORKLOADS = ("telemetry", "compressible", "high_alert", "full_retrieval", "small_records")
PHASES = ("cold", "warm1", "warm2", "post_append", "postwarm1", "postwarm2")
DEFAULT = Path("validation/2026-12-17/adaptive-negotiation")


def read_rows(path):
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            for k in ("consumers", "cpu_ns", "decision_cpu_ns", "source_cpu_ns",
                      "total_cpu_ns", "total_bytes", "cache_hint_count", "cache_refs",
                      "cache_hits", "source_calls", "upstream_bytes", "downstream_bytes"):
                row[k] = int(row[k])
            for k in ("objective", "objective_per_consumer"):
                row[k] = float(row[k])
            row["predictions"] = json.loads(row["predictions"])
            assert row["cpu_ns"] + row["source_cpu_ns"] == row["total_cpu_ns"]
            assert row["total_bytes"] == row["upstream_bytes"] + row["downstream_bytes"]
            close(row["objective"], row["total_cpu_ns"]/1e6 + row["total_bytes"]/WEIGHT)
            yield row


def close(a, b):
    if not math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-10):
        raise ValueError(f"inconsistent values: {a} != {b}")


def components(row):
    return dict(source=row["source_cpu_ns"]/1e6,
                host=row["cpu_ns"]/1e6,
                wire=row["total_bytes"]/WEIGHT)


def predicted(calibration, profile, work, phase, strategy, hints, n):
    phase = "cold" if strategy == "reference" and not hints else phase
    rows = calibration[work, phase, strategy]
    assert len(rows) == 2
    ncal = sum(r["consumers"] for r in rows)
    p = {k: sum(components(r)[k] for r in rows)*n/ncal for k in ("source", "host", "wire")}
    raw = profile["arf"][work][phase][strategy]
    close(p["source"] + p["host"], raw["cpu_ns"]*n/1e6)
    close(p["wire"], raw["bytes"]*n/WEIGHT)
    return p


def describe(rows):
    bad = [r for r in rows if r["regret"] > .08]
    return dict(waves=len(rows), bad=len(bad), severe=sum(r["regret"] > .15 for r in rows),
                choices=dict(Counter(r["chosen"] for r in rows)),
                winners=dict(Counter(r["best"] for r in rows)),
                bad_same_strategy=sum(r["chosen"] == r["best"] for r in bad),
                bad_witness_route_gap_gt8=sum(r["witness_route_gap_pct"] > 8 for r in bad),
                witness_route_gap_gt8=sum(r["witness_route_gap_pct"] > 8 for r in rows),
                mean_regret_pct=100*mean(r["regret"] for r in rows),
                median_regret_pct=100*median(r["regret"] for r in rows),
                chosen_cost=sum(r["actual_J"] for r in rows),
                direct_witness_cost=sum(r["direct_witness_J"] for r in rows),
                reference_witness_cost=sum(r["reference_witness_J"] for r in rows),
                retransmit_witness_cost=sum(r["retransmit_witness_J"] for r in rows))


def error_stats(records):
    result = {}
    for key in ("J", "CPU", "source", "host", "wire"):
        actual = sum(r[f"actual_{key}"] for r in records)
        pred = sum(r[f"pred_{key}"] for r in records)
        result[key] = dict(signed_aggregate_pct=100*(actual/pred-1) if pred else None,
                           median_absolute_pct=median(100*abs(r[f"actual_{key}"]/r[f"pred_{key}"]-1)
                                                      for r in records if r[f"pred_{key}"] > 0),
                           sum_absolute_J_units=sum(abs(r[f"actual_{key}"]-r[f"pred_{key}"]) for r in records))
    return result


def analyze(base):
    profile = json.loads((base/"calibration-profile.json").read_text())
    original = json.loads((base/"decision-metrics.json").read_text())
    calibration = defaultdict(list)
    count_cal = count_hold = 0
    for work in WORKLOADS:
        for row in read_rows(base/f"calibration.seed2025.{work}.waves.csv"):
            count_cal += row["consumers"]
            if row["variant"] == "arf":
                calibration[work, row["phase"], row["strategy"]].append(row)
    hold = defaultdict(dict)
    for seed in (2026, 2027):
        for work in WORKLOADS:
            for row in read_rows(base/f"holdout.seed{seed}.{work}.waves.csv"):
                count_hold += row["consumers"]
                key = (seed, work, row["scope"], row["phase"])
                assert row["lane"] not in hold[key]
                hold[key][row["lane"]] = row
    assert count_cal == original["calibration_verified"] == 5760
    assert count_hold == original["heldout_verified"] == 9600
    assert len(hold) == original["paired_waves"] == 120
    with (base/"regret.csv").open(newline="") as f:
        prior = {(int(r["seed"]), r["workload"], r["scope"], r["phase"]): r for r in csv.DictReader(f)}
    assert set(prior) == set(hold)
    rows, observations = [], []
    for (seed, work, scope, phase), lanes in sorted(hold.items()):
        assert set(lanes) == {"arf_adaptive", "conventional_adaptive"} | {"witness_"+s for s in STRATEGIES}
        a = lanes["arf_adaptive"]
        witnesses = {s: lanes["witness_"+s] for s in STRATEGIES}
        n, chosen, hints = a["consumers"], a["strategy"], a["cache_hint_count"]
        assert n == 16 and all(r["consumers"] == n for r in lanes.values())
        assert all(witnesses[s]["cache_hint_count"] == hints for s in ("reference", "retransmit"))
        preds = {s: predicted(calibration, profile, work, phase, s, hints, n) for s in STRATEGIES}
        for s in STRATEGIES:
            close(sum(preds[s].values()), a["predictions"][s]*n)
        assert chosen == min(STRATEGIES, key=lambda s: sum(preds[s].values()))
        best = min(STRATEGIES, key=lambda s: witnesses[s]["objective"])
        w, wchosen = witnesses[best], witnesses[chosen]
        regret = a["objective"]/w["objective"]-1
        previous = prior[seed, work, scope, phase]
        assert previous["strategy"] == chosen and previous["best_strategy"] == best
        close(regret, float(previous["regret"]))
        ac, bc = components(a), components(w)
        pa, pb = preds[chosen], preds[best]
        residual = {k: ac[k]-pa[k]-(bc[k]-pb[k]) for k in ac}
        margin = sum(pa.values())-sum(pb.values())
        same_run = a["objective"]-wchosen["objective"]
        route_gap = wchosen["objective"]-w["objective"]
        close(a["objective"]-w["objective"], margin+sum(residual.values()))
        close(a["objective"]-w["objective"], same_run+route_gap)
        r = dict(seed=seed, workload=work, scope=scope, phase=phase, consumers=n,
                 chosen=chosen, best=best, regret=regret, actual_J=a["objective"],
                 best_J=w["objective"], predicted_chosen_J=sum(pa.values()),
                 predicted_best_J=sum(pb.values()), predicted_margin_J=margin,
                 source_residual_J=residual["source"], host_residual_J=residual["host"],
                 wire_residual_J=residual["wire"],
                 same_strategy_execution_gap_J=same_run, witness_route_gap_J=route_gap,
                 witness_route_gap_pct=100*route_gap/w["objective"],
                 cache_hint_count=hints, decision_cpu_ms=a["decision_cpu_ns"]/1e6)
        for s, wr in witnesses.items():
            r[s+"_witness_J"] = wr["objective"]
            r[s+"_source_calls"] = wr["source_calls"]
            r[s+"_cache_refs"] = wr["cache_refs"]
            r[s+"_cache_hits"] = wr["cache_hits"]
            r[s+"_predicted_J"] = sum(preds[s].values())
            p, c = preds[s], components(wr)
            observations.append(dict(seed=seed, workload=work, phase=phase, strategy=s,
                                     hints=hints, refs=wr["cache_refs"], hits=wr["cache_hits"],
                                     source_calls=wr["source_calls"], pred_J=sum(p.values()),
                                     actual_J=sum(c.values()), pred_CPU=p["source"]+p["host"],
                                     actual_CPU=c["source"]+c["host"],
                                     **{f"pred_{k}": v for k,v in p.items()},
                                     **{f"actual_{k}": v for k,v in c.items()}))
        rows.append(r)
    bad = [r for r in rows if r["regret"] > .08]
    close(1-len(bad)/len(rows), original["within_8_pct"])
    close(sum(r["regret"] > .15 for r in rows)/len(rows), original["beyond_15_pct"])
    fields = ("predicted_margin_J", "source_residual_J", "host_residual_J", "wire_residual_J",
              "same_strategy_execution_gap_J", "witness_route_gap_J", "decision_cpu_ms")
    breakdown = {k: sum(r[k] for r in bad) for k in fields}
    breakdown["observed_gap_J"] = sum(r["actual_J"]-r["best_J"] for r in bad)
    breakdown["CPU_dominates_absolute_residual_waves"] = sum(
        abs(r["source_residual_J"]+r["host_residual_J"]) > abs(r["wire_residual_J"]) for r in bad)
    breakdown["absolute_same_strategy_gap_dominates_route_gap_waves"] = sum(
        abs(r["same_strategy_execution_gap_J"]) > r["witness_route_gap_J"] for r in bad)
    close(breakdown["observed_gap_J"], breakdown["same_strategy_execution_gap_J"]+breakdown["witness_route_gap_J"])
    close(breakdown["observed_gap_J"], sum(breakdown[k] for k in fields[:4]))
    # This retrospective sensitivity is not a new policy evaluation:
    # the witnesses inherit the adaptive arm's actual cache history.
    same_runs = [100*(r["actual_J"]/r[r["chosen"]+"_witness_J"]-1) for r in rows]
    selected_ref = [r for r in rows if r["chosen"] == "reference"]
    selected_detail = {}
    for s in STRATEGIES:
        rs = [r for r in rows if r["chosen"] == s]
        pred = sum(r["predicted_chosen_J"] for r in rs)
        selected_detail[s] = dict(waves=len(rs), actual_J=sum(r["actual_J"] for r in rs),
                                  predicted_J=pred, chosen_witness_J=sum(r[s+"_witness_J"] for r in rs),
                                  actual_minus_predicted_pct=100*(sum(r["actual_J"] for r in rs)/pred-1))
    result = dict(
        input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(base.glob("*"))
                      if p.is_file()},
        verified_response_counts=dict(calibration=count_cal, holdout=count_hold,
                                      adaptive_arf=sum(r["consumers"] for r in rows)),
        all=describe(rows), by_workload={w:describe([r for r in rows if r["workload"]==w]) for w in WORKLOADS},
        by_phase={p:describe([r for r in rows if r["phase"]==p]) for p in PHASES},
        by_seed={str(s):describe([r for r in rows if r["seed"]==s]) for s in (2026,2027)},
        by_chosen={s:describe([r for r in rows if r["chosen"]==s]) for s in STRATEGIES},
        bad_gap_decomposition=breakdown,
        selected_strategy_prediction=selected_detail,
        reference_selection_diagnostic=dict(
            chosen_waves=len(selected_ref),
            cold_estimate_on_post_append_without_hints=sum(r["phase"]=="post_append" and not r["cache_hint_count"] for r in selected_ref),
            wins=sum(r["best"]=="reference" for r in selected_ref),
            witness_route_gap_gt8=sum(r["witness_route_gap_pct"]>8 for r in selected_ref),
            actual_J=sum(r["actual_J"] for r in selected_ref),
            predicted_J=sum(r["predicted_chosen_J"] for r in selected_ref),
            direct_witness_J=sum(r["direct_witness_J"] for r in selected_ref),
        ),
        witnessed_repeat_gap_not_noise_estimate=True,
        same_strategy_repeat=dict(median_signed_pct=median(same_runs),
                                  median_abs_pct=median(map(abs,same_runs)),
                                  abs_gt8=sum(abs(v)>8 for v in same_runs),
                                  signed_gt8=sum(v>8 for v in same_runs)),
        witness_prediction_error={s:error_stats([r for r in observations if r["strategy"]==s]) for s in STRATEGIES},
        witness_prediction_by_workload={w:{s:error_stats([r for r in observations if r["strategy"]==s and r["workload"]==w])
                                            for s in STRATEGIES} for w in WORKLOADS},
        reference_state={label:dict(waves=len(rs), total_refs=sum(r["refs"] for r in rs),
                                   total_hits=sum(r["hits"] for r in rs),
                                   errors=error_stats(rs))
                         for label,rs in (("no_pre_wave_hints",[r for r in observations if r["strategy"]=="reference" and not r["hints"]]),
                                          ("has_pre_wave_hints",[r for r in observations if r["strategy"]=="reference" and r["hints"]]))},
        interpretation="Post-holdout descriptive analysis, not retraining or a new gate. Matched witnesses inherit actual adaptive cache state; grouping and scheduling differ. No explicit hit-probability or isolated reconstruction-time predictor exists."
    )
    return result, rows, observations


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=DEFAULT)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result, rows, obs = analyze(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/"diagnosis.json").write_text(json.dumps(result, indent=2)+"\n")
    outputs = [("wave-decomposition.csv", rows)]
    outputs.extend((f"witness-predictions.{s}.csv", [r for r in obs if r["strategy"]==s]) for s in STRATEGIES)
    for name, records in outputs:
        with (args.output/name).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    print(json.dumps({k: result[k] for k in ("all","bad_gap_decomposition","same_strategy_repeat","by_workload","by_chosen","witness_prediction_error","reference_state")}, indent=2))


if __name__ == "__main__":
    main()
