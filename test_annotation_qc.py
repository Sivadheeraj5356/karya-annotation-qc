"""Tests for annotation_qc. Runs with pytest or standalone: python3 test_annotation_qc.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import annotation_qc as qc

HERE = os.path.dirname(os.path.abspath(__file__))


def r(item, ann, label):
    return {"item_id": item, "annotator": ann, "label": label}


def test_valid_ratings_have_no_problems():
    ratings = [r("i1", "a", "x"), r("i1", "b", "x")]
    assert qc.validate_ratings(ratings) == []


def test_rejects_empty_ratings():
    assert qc.validate_ratings([])


def test_rejects_missing_label():
    bad = [{"item_id": "i1", "annotator": "a"}]
    problems = qc.validate_ratings(bad)
    assert any("label" in p for p in problems)


def test_rejects_duplicate_rater_per_item():
    ratings = [r("i1", "a", "x"), r("i1", "a", "y")]
    problems = qc.validate_ratings(ratings)
    assert any("duplicate" in p for p in problems)


def test_percent_agreement_pairs():
    assert qc.percent_agreement(["x", "x", "x"]) == 1.0
    assert qc.percent_agreement(["x", "x", "y"]) < 1.0
    assert qc.percent_agreement(["x"]) is None


def test_kappa_perfect_agreement():
    ratings = [r("i1", "a", "x"), r("i1", "b", "x"), r("i2", "a", "y"), r("i2", "b", "y"),
               r("i3", "a", "x"), r("i3", "b", "x"), r("i4", "a", "y"), r("i4", "b", "y")]
    k = qc.cohens_kappa(ratings, "a", "b")
    assert k is not None and abs(k - 1.0) < 1e-9


def test_kappa_worse_than_chance_is_negative():
    ratings = []
    for i, (la, lb) in enumerate([("x", "y"), ("x", "y"), ("y", "x"), ("y", "x")]):
        ratings.append(r("i%d" % i, "a", la))
        ratings.append(r("i%d" % i, "b", lb))
    k = qc.cohens_kappa(ratings, "a", "b")
    assert k is not None and k < 0


def test_kappa_none_without_overlap():
    ratings = [r("i1", "a", "x"), r("i2", "b", "x")]
    assert qc.cohens_kappa(ratings, "a", "b") is None


def test_judge_validation_counts_mismatches():
    ratings = [r("i1", "a", "x"), r("i1", "b", "x"), r("i1", "j", "x"),
               r("i2", "a", "y"), r("i2", "b", "y"), r("i2", "j", "x")]
    rows, acc, n = qc.judge_validation(ratings, "j", ["a", "b"])
    assert n == 2 and acc == 0.5
    assert [row["item_id"] for row in rows if not row["match"]] == ["i2"]


def test_label_share_anomaly():
    ratings = [r("i%d" % i, "a", "same") for i in range(9)] + [r("i9", "a", "other")]
    anomalies = qc.label_distribution_anomalies(ratings, 0.7)
    assert anomalies and anomalies[0][0] == "same"


def test_hotspots_below_threshold():
    ratings = [r("i1", "a", "x"), r("i1", "b", "y"), r("i1", "c", "z"),
               r("i2", "a", "x"), r("i2", "b", "x")]
    spots = qc.disagreement_hotspots(ratings, 2, 0.5)
    ids = [s[0] for s in spots]
    assert "i1" in ids and "i2" not in ids


def test_cli_demo_gate_passes():
    rc = qc.main([os.path.join(HERE, "fixtures", "ratings.json"), "--judge", "judge-v3"])
    assert rc == 0


def test_cli_fails_on_bad_judge():
    rc = qc.main([os.path.join(HERE, "fixtures", "ratings.json"), "--judge", "nobody",
                  "--min-judge-accuracy", "0.9"])
    assert rc == 1


def test_cli_rejects_invalid_ratings():
    bad = os.path.join(HERE, "fixtures", "_bad_tmp.json")
    with open(bad, "w", encoding="utf-8") as fh:
        json.dump([], fh)
    try:
        assert qc.main([bad]) == 2
    finally:
        os.remove(bad)


def test_cli_gate_fails_when_kappa_too_low():
    low = os.path.join(HERE, "fixtures", "_low_tmp.json")
    rows = []
    for i in range(12):
        lab_a = "x" if i % 2 == 0 else "y"
        lab_b = "y" if i % 3 == 0 else "x"
        rows.append(r("i%d" % i, "a", lab_a))
        rows.append(r("i%d" % i, "b", lab_b))
    with open(low, "w", encoding="utf-8") as fh:
        json.dump(rows, fh)
    try:
        assert qc.main([low, "--min-kappa", "0.8"]) == 1
    finally:
        os.remove(low)


def test_report_mentions_gate_and_kappa():
    ratings = [r("i1", "a", "x"), r("i1", "b", "x"), r("i2", "a", "y"), r("i2", "b", "y")]
    kappas = {("a", "b"): qc.cohens_kappa(ratings, "a", "b")}
    text = qc.render_report(ratings, kappas, [], None, 0, [], [], True, [], 0.6, 0.8)
    assert "Gate: PASS" in text and "kappa" in text.lower()


def test_accepts_falsy_but_present_values():
    ratings = [r("i1", "a", 0), r("i1", "b", 1), r(0, "a", False)]
    assert qc.validate_ratings(ratings) == []


def test_rejects_blank_and_null_values():
    ratings = [r("", "a", "x"), r("i1", None, "x"), r("i2", "a", None)]
    problems = qc.validate_ratings(ratings)
    assert len(problems) == 3


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn()
            print("PASS " + fn.__name__)
        except AssertionError as exc:
            failed += 1
            print("FAIL %s: %s" % (fn.__name__, exc))
    print("%d/%d tests passed" % (len(fns) - failed, len(fns)))
    sys.exit(1 if failed else 0)
