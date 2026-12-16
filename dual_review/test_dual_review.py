"""The fixtures are synthetic policy inputs, never human labels."""

import json
import time
from pathlib import Path
from unittest.mock import patch
import pytest
from dual_review import compare, save, signature
from ui_demo import live_server


def item(**params):
    return dict(
        dict(
            evidence_id="F001",
            work_key="W",
            citing_ref={"title": "A paper"},
            quotes=[{"text": "We implemented W."}],
            llm_mode="llm",
            text_status="fulltext_located",
            primary_impact_type="method_adoption",
            polarity="positive",
            nature_judgments=[{"confidence": "high"}],
        ),
        **params
    )


def run(row, probs=(0.8, 0.8, 0.1)):
    return compare("x", [row], cache={}, worker=lambda pairs: [probs])["rows"][0]


def test_disagreement_is_non_destructive():
    r = item()
    a = run(r)
    assert (a["common"], a["role_only"], a["cls_only"]) == ("A", "-", "B")
    assert a["state"] == "disagree" and r["needs_review"] and a["was_confirmed"]
    assert r["primary_impact_type"] == "method_adoption" and r["polarity"] == "positive"


def test_agreement_and_threshold():
    r = item()
    assert run(r, (0.5, 0.4999, 0.2))["state"] == "agree" and not r["needs_review"]
    assert run(item(needs_review=True), (0.7, 0.1, 0.1))["needs_review"]
    assert run(item(text_status="context_only"), (0.7, 0.1, 0.1))["needs_review"]


def test_empty_set_is_not_missing():
    a = run(item(primary_impact_type="background_mention"), (0.1, 0.1, 0.1))
    assert a["state"] == "agree" and a["cls"] == a["role"] == "-"


@pytest.mark.parametrize("quotes", [[], None, [{"text": " "}], [{}]])
def test_no_sentence_no_comparison(quotes):
    a = compare("x", [item(quotes=quotes)], cache={}, worker=lambda _: pytest.fail())[
        "rows"
    ][0]
    assert a["state"] == "missing_text" and a["cls"] is None and a["needs_review"]


def test_fallback_not_counted():
    a = run(item(llm_mode="fallback"))
    assert a["state"] == "fallback" and a["common"] is None and not a["was_confirmed"]


def test_failure_is_visible():
    def offline(pairs):
        raise FileNotFoundError

    a = compare("x", [item()], cache={}, worker=offline)
    assert a["summary"]["missing_model"] == 1 and a["summary"]["pending"] == 1
    assert a["rows"][0]["cls"] is None


def test_changed_text_and_batch_dedup():
    cache = {"scores": {signature("W", "We implemented W."): [0.8, 0, 0]}}
    new = item(quotes=[{"text": "Another context"}], evidence_id="F002")

    def predict(pairs):
        assert pairs == [("W", "Another context")]
        return [[0, 0.9, 0]]

    data = compare("x", [item(), new, dict(new, evidence_id="F003")], cache, predict)
    assert [r["source"] for r in data["rows"]] == ["cache", "inference", "inference"]
    assert data["summary"]["disagree"] == 2


def test_live_result_is_run_specific(tmp_path):
    target = tmp_path / "x"
    data = compare("x", [item()], cache={}, worker=lambda pairs: [[0.5, 0.6, 0]])
    save(target, data)
    progress = tmp_path / "progress.jsonl"
    progress.write_text('{"event":"done","scholar":"x"}\n', encoding="utf8")
    with patch.dict(
        live_server.RUNS,
        {"test": dict(scholar="x", label="X", progress=progress, started=time.time())},
    ):
        assert live_server._status("test")["dual"] == data
    assert (
        len(json.loads((target / "review_queue.json").read_text(encoding="utf8"))) == 1
    )


def test_prioritize_and_exclude_training_papers():
    from dual_review import priority_records

    base = dict(
        work="W", title="A Study", split="other", state="disagree", was_confirmed=False
    )
    rows = [
        dict(base, key="1"),
        dict(base, key="2", title="A-study", was_confirmed=True),
        dict(base, key="3", work="W2"),
        dict(base, key="4", title="unseen", split="overlap"),
        dict(base, key="5", title="training", split="train"),
        dict(base, key="6", title="agreed", state="agree"),
        dict(base, key="7", title="", split="unknown"),
    ]
    assert [r["key"] for r in priority_records(rows)] == ["2", "3"]
