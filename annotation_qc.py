#!/usr/bin/env python3
"""Annotation quality-control toolkit for human evaluation data.

Computes inter-annotator agreement (percent agreement and Cohen's kappa),
validates an automated judge against human ratings, flags label-distribution
anomalies and per-item disagreement hotspots, and produces a pass/fail QC
gate with a markdown report. Standard library only.
"""
import argparse
import json
import statistics
import sys
from collections import Counter


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_ratings(ratings):
    """ratings: list of {item_id, annotator, label}. Returns problems list."""
    problems = []
    if not isinstance(ratings, list) or not ratings:
        return ["ratings must be a non-empty list"]
    seen = set()
    for i, r in enumerate(ratings):
        where = "rating[%d]" % i
        if not isinstance(r, dict):
            problems.append(where + ": must be an object")
            continue
        for key in ("item_id", "annotator", "label"):
            value = r.get(key)
            if value is None or value == "":
                problems.append(where + ": missing '%s'" % key)
        key = (r.get("item_id"), r.get("annotator"))
        if None not in key and "" not in key:
            if key in seen:
                problems.append(where + ": duplicate rating for item %s by %s" % key)
            seen.add(key)
    return problems


def group_by_item(ratings):
    items = {}
    for r in ratings:
        items.setdefault(r["item_id"], []).append(r)
    return items


def percent_agreement(labels):
    """Pairwise percent agreement for one item's labels."""
    n = len(labels)
    if n < 2:
        return None
    pairs = agree = 0
    for i in range(n):
        for j in range(i + 1, n):
            pairs += 1
            if labels[i] == labels[j]:
                agree += 1
    return agree / pairs


def cohens_kappa(ratings, a1, a2):
    """Cohen's kappa between two annotators over items both rated."""
    items = group_by_item(ratings)
    pairs = []
    for rows in items.values():
        by_ann = {r["annotator"]: r["label"] for r in rows}
        if a1 in by_ann and a2 in by_ann:
            pairs.append((by_ann[a1], by_ann[a2]))
    if not pairs:
        return None
    agree = sum(1 for x, y in pairs if x == y) / len(pairs)
    labels = {l for pair in pairs for l in pair}
    c1 = Counter(x for x, _ in pairs)
    c2 = Counter(y for _, y in pairs)
    expected = sum((c1[l] / len(pairs)) * (c2[l] / len(pairs)) for l in labels)
    if expected >= 1.0:
        return None
    return (agree - expected) / (1.0 - expected)


def judge_validation(ratings, judge, humans):
    """Compare an automated judge's labels against human majority labels."""
    items = group_by_item(ratings)
    rows = []
    for item_id, rs in sorted(items.items()):
        by_ann = {r["annotator"]: r["label"] for r in rs}
        human_labels = [by_ann[a] for a in humans if a in by_ann]
        if judge not in by_ann or not human_labels:
            continue
        majority = Counter(human_labels).most_common(1)[0][0]
        rows.append({
            "item_id": item_id,
            "judge": by_ann[judge],
            "human_majority": majority,
            "match": by_ann[judge] == majority,
        })
    n = len(rows)
    accuracy = (sum(1 for r in rows if r["match"]) / n) if n else None
    return rows, accuracy, n


def label_distribution_anomalies(ratings, max_share):
    """Flag labels whose share of all ratings exceeds max_share."""
    counts = Counter(r["label"] for r in ratings)
    total = sum(counts.values())
    return [
        (label, c / total)
        for label, c in sorted(counts.items())
        if total and c / total > max_share
    ]


def disagreement_hotspots(ratings, min_annotators, threshold):
    """Items whose pairwise agreement falls below threshold."""
    spots = []
    for item_id, rows in sorted(group_by_item(ratings).items()):
        labels = [r["label"] for r in rows]
        if len(labels) < min_annotators:
            continue
        pa = percent_agreement(labels)
        if pa is not None and pa < threshold:
            spots.append((item_id, round(pa, 4), Counter(labels).most_common()))
    return spots


def render_report(ratings, kappas, judge_rows, judge_acc, judge_n, anomalies, hotspots,
                  passed, reasons, min_kappa, min_judge_acc):
    lines = ["# Annotation QC report", ""]
    lines.append("- Ratings: %d" % len(ratings))
    lines.append("- Items: %d" % len(group_by_item(ratings)))
    lines.append("")
    lines.append("## Pairwise agreement (Cohen's kappa)")
    for (a1, a2), k in sorted(kappas.items()):
        lines.append("- %s vs %s: %s" % (a1, a2, ("%.3f" % k) if k is not None else "n/a"))
    lines.append("")
    lines.append("## Judge validation")
    if judge_n:
        lines.append("- Judge accuracy vs human majority: %.3f over %d items" % (judge_acc, judge_n))
        for r in judge_rows:
            if not r["match"]:
                lines.append("- MISMATCH %s: judge=%s human=%s" % (r["item_id"], r["judge"], r["human_majority"]))
    else:
        lines.append("- No overlapping judge/human items")
    lines.append("")
    lines.append("## Label distribution anomalies")
    if anomalies:
        for label, share in anomalies:
            lines.append("- label '%s' share %.2f" % (label, share))
    else:
        lines.append("- none")
    lines.append("")
    lines.append("## Disagreement hotspots")
    if hotspots:
        for item_id, pa, dist in hotspots:
            lines.append("- %s agreement %.2f (%s)" % (item_id, pa, ", ".join("%s x%d" % d for d in dist)))
    else:
        lines.append("- none")
    lines.append("")
    lines.append("## Gate: %s" % ("PASS" if passed else "FAIL"))
    lines.append("- min kappa %.2f, min judge accuracy %.2f" % (min_kappa, min_judge_acc))
    for r in reasons:
        lines.append("- " + r)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="QC report for human evaluation annotations.")
    parser.add_argument("ratings", help="ratings JSON: list of {item_id, annotator, label}")
    parser.add_argument("--judge", default=None, help="annotator id of the automated judge")
    parser.add_argument("--min-kappa", type=float, default=0.6)
    parser.add_argument("--min-judge-accuracy", type=float, default=0.8)
    parser.add_argument("--max-label-share", type=float, default=0.7)
    parser.add_argument("--hotspot-threshold", type=float, default=0.34)
    args = parser.parse_args(argv)

    ratings = load_json(args.ratings)
    problems = validate_ratings(ratings)
    if problems:
        print("# Ratings INVALID\n")
        for p in problems:
            print("- " + p)
        return 2

    annotators = sorted({r["annotator"] for r in ratings})
    humans = [a for a in annotators if a != args.judge]
    kappas = {}
    for i in range(len(humans)):
        for j in range(i + 1, len(humans)):
            kappas[(humans[i], humans[j])] = cohens_kappa(ratings, humans[i], humans[j])

    judge_rows, judge_acc, judge_n = ([], None, 0)
    if args.judge:
        judge_rows, judge_acc, judge_n = judge_validation(ratings, args.judge, humans)

    anomalies = label_distribution_anomalies(ratings, args.max_label_share)
    hotspots = disagreement_hotspots(ratings, 2, args.hotspot_threshold)

    reasons = []
    low_k = [(pair, k) for pair, k in kappas.items() if k is not None and k < args.min_kappa]
    for (a1, a2), k in low_k:
        reasons.append("kappa %s vs %s = %.3f below %.2f" % (a1, a2, k, args.min_kappa))
    if args.judge:
        if judge_acc is None:
            reasons.append("judge '%s' has no overlapping items with humans" % args.judge)
        elif judge_acc < args.min_judge_accuracy:
            reasons.append("judge accuracy %.3f below %.2f" % (judge_acc, args.min_judge_accuracy))
    if anomalies:
        reasons.append("label distribution anomaly: " + ", ".join("'%s' %.2f" % a for a in anomalies))

    passed = not reasons
    print(render_report(ratings, kappas, judge_rows, judge_acc, judge_n, anomalies, hotspots,
                        passed, reasons, args.min_kappa, args.min_judge_accuracy))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
