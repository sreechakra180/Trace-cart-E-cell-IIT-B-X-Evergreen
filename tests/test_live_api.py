"""Live console API: scenario comparisons, Clock-Skew Lab, stress report."""

import pytest
from fastapi.testclient import TestClient

from app.server import app

client = TestClient(app)


def _states(ds):
    return [d["state"] for d in ds]


def test_s09_clock_skew_scenario_v1_accuses_v2_matches():
    r = client.get("/api/live/S09").json()
    assert _states(r["decisions"]) == ["MATCHED"] * 4
    assert _states(r["decisions_v1"]) == ["REVIEW"] * 4
    assert r["clock"]["status"] == "corrected"
    assert abs(r["clock"]["offset_s"] + 47.0) < 2.0


def test_s10_late_scan_reconciled_at_session_close():
    r = client.get("/api/live/S10").json()
    assert _states(r["decisions"]) == ["MATCHED"] * 3
    assert any(d["rule_id"] == "R14" for d in r["decisions"])


def test_s11_barcode_swap_flagged():
    r = client.get("/api/live/S11").json()
    assert [d["rule_id"] for d in r["decisions"] if d["state"] == "REVIEW"] == ["R12"]


def test_s12_timezone_bug_still_catches_real_miss():
    r = client.get("/api/live/S12").json()
    assert sorted(_states(r["decisions"])) == ["MATCHED"] * 4 + ["REVIEW"]
    assert abs(r["clock"]["offset_s"] - 19800.0) < 2.0


def test_lab_endpoint_and_validation():
    r = client.post("/api/lab", json={"skew_s": 60, "n_items": 3, "unscanned": [1]})
    assert r.status_code == 200
    states = _states(r.json()["decisions"])
    assert states.count("REVIEW") == 1 and states.count("MATCHED") == 2
    bad = client.post("/api/lab", json={"skew_s": 10**7, "n_items": 3})
    assert bad.status_code == 422
    bad = client.post("/api/lab", json={"skew_s": 0, "n_items": 50})
    assert bad.status_code == 422


def test_live_rejects_bad_scenario_id():
    assert client.get("/api/live/..%2Fetc").status_code in (400, 404)


def test_root_serves_live_console():
    r = client.get("/")
    assert r.status_code == 200 and "Clock-Skew Lab" in r.text


def test_stress_report_endpoint():
    r = client.get("/api/stress")
    if r.status_code == 404:
        pytest.skip("stress report not generated")
    rep = r.json()
    assert rep["n_sessions"] >= 3000
    assert "TraceCart v2 (ClockSync + session-close)" in rep["results"]
