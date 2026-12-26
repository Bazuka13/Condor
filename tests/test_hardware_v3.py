"""Third hardware series: nothing can be sent by accident, and the analysis follows the plan
(docs/HARDWARE_PREREG_V3.md). No account and no network."""
from __future__ import annotations

import ast, json, os, sys

import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]

import hw3_analyse as analyse  # noqa: E402
import hw3_run as run  # noqa: E402
from analyse_ibm_job import CheckFailed  # noqa: E402

FLAG = "--owner-approves-submission"


class Backend:
    name = "stub"


@pytest.fixture
def stubs(monkeypatch, tmp_path):
    """Replace the account, the sampler and the routing, and record every use."""
    runtime = pytest.importorskip("qiskit_ibm_runtime")
    used = []

    class Service:
        def backend(self, name):
            used.append("service")
            return Backend()

    class Sampler:
        def __init__(self, mode):
            used.append("sampler")

        def run(self, pubs, shots):
            used.append("SENT")
            return type("Job", (), {"job_id": lambda self: "stub-job"})()

    monkeypatch.setattr(runtime, "QiskitRuntimeService", Service)
    monkeypatch.setattr(runtime, "SamplerV2", Sampler)
    monkeypatch.setattr(run, "build_day", lambda backend, day, used_circuits: ([], [], [], 4000))
    monkeypatch.setattr(run, "DIR", str(tmp_path))
    return used


def call(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["hw3_run.py", *args])
    run.main()


def git_says(monkeypatch, **answers):
    """Stub git: 0 means yes. Keys: tag, unchanged, listed, committed."""
    def git(*args):
        key = {"rev-parse": "tag", "ls-files": "listed"}.get(args[0]) or ("committed" if "HEAD" in args else "unchanged")
        return type("Done", (), {"returncode": 0 if answers.get(key, True) else 1})()
    monkeypatch.setattr(run, "git", git)


def test_a_live_backend_without_the_flag_sends_nothing(monkeypatch, stubs, tmp_path):
    call(monkeypatch, "--day", "1", "--backend", "ibm_fez")
    assert stubs == ["service"] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("missing", ["tag", "unchanged", "listed", "committed"])
def test_the_flag_alone_is_not_enough(monkeypatch, stubs, missing):
    git_says(monkeypatch, **{missing: False})
    with pytest.raises(SystemExit, match="REFUSED"):
        call(monkeypatch, "--day", "1", "--backend", "ibm_fez", FLAG)
    assert stubs == []                                  # stopped before the account was used


def test_the_flag_needs_a_named_backend(monkeypatch, stubs):
    with pytest.raises(SystemExit):
        call(monkeypatch, "--day", "1", FLAG)
    assert stubs == []


def test_one_approval_sends_one_job_and_a_second_is_refused(monkeypatch, stubs, tmp_path):
    git_says(monkeypatch)
    call(monkeypatch, "--day", "1", "--backend", "ibm_fez", FLAG)
    assert stubs.count("SENT") == 1
    assert json.loads((tmp_path / "jobs.jsonl").read_text())["job_id"] == "stub-job"
    for day in ("1", "2"):                              # the same day number, then the same date
        with pytest.raises(SystemExit, match="one job per day"):
            call(monkeypatch, "--day", day, "--backend", "ibm_fez", FLAG)
    assert stubs.count("SENT") == 1


def test_only_one_line_of_the_repository_scripts_can_send_this_job():
    with open(run.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    runs = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "run" and getattr(n.func.value, "id", "") != "subprocess"]
    assert len(runs) == 1
    with open(analyse.__file__, encoding="utf-8") as f:
        text = f.read()
    assert not any(word in text for word in ("SamplerV2", "QiskitRuntimeService", ".run("))


def test_dead_couplers_and_the_qubits_they_cut_off_are_left_out():
    """FakeFez has seven couplers with a placeholder error, and without them two qubits stand alone."""
    fake = pytest.importorskip("qiskit_ibm_runtime.fake_provider")
    full, (hw, dead) = run.from_backend(fake.FakeFez()), run.usable_device(fake.FakeFez())
    alone = {q for q in range(full.n) if all(tuple(sorted((q, v))) in dead for v in full.adj[q])}
    kept = {tuple(sorted((hw.origin[u], hw.origin[v]))) for u, v in hw.edges}
    assert len(dead) == 7 and not kept & set(dead)
    assert max(hw.err(u, v) for u, v in hw.edges) < run.DEAD
    assert len(alone) == 2 and set(range(full.n)) - set(hw.origin) == alone
    assert hw.dist.max() < hw.n                         # everything left is connected


def example(extra_swap):
    """A routed three-qubit circuit whose logical qubits end on 2, 0, 1 or 2, 1, 0."""
    c = QuantumCircuit(3, 3)
    c.h(2), c.cx(2, 0), c.rx(0.4, 1), c.cx(0, 1)
    ends = [2, 0, 1]
    if extra_swap:
        c.swap(0, 1)
        ends = [2, 1, 0]
    c.measure(ends, range(3))
    return c, ends


def pubs():
    out = []
    for cost, extra in (("beta10", False), ("beta0", True)):
        c, ends = example(extra)
        out.append((c, dict(circuit="x", cost=cost, l2p_final=ends, **run.identity(c))))
    logical = QuantumCircuit(3)
    logical.h(0), logical.cx(0, 1), logical.rx(0.4, 2), logical.cx(1, 2)
    return [c for c, _ in out], [p for _, p in out], Statevector(logical).probabilities_dict()


def test_each_pub_is_identified_from_what_was_executed():
    circuits, records, ideal = pubs()
    for i, c in enumerate(circuits):
        assert analyse.check_pub(i, c, records, ideal) == pytest.approx(1)
    with pytest.raises(CheckFailed, match="matches"):   # the two versions in the wrong order
        analyse.check_pub(0, circuits[1], records, ideal)


def test_wrong_bit_order_and_wrong_circuit_are_caught():
    circuits, records, ideal = pubs()
    wrong = [dict(records[0], l2p_final=[0, 2, 1]), records[1]]
    with pytest.raises(CheckFailed, match="measurements read"):
        analyse.check_pub(0, circuits[0], wrong, ideal)
    with pytest.raises(CheckFailed, match="without noise"):
        analyse.check_pub(0, circuits[0], records, {k[::-1]: v for k, v in ideal.items()})


@pytest.mark.parametrize("low, high, expected", [
    (0.001, 0.03, "THE COST HELPS"), (-0.03, -0.001, "THE COST HURTS"), (-0.004, 0.006, "NULL"),
    (-0.02, 0.02, "NULL"), (-0.004, 0.021, "INCONCLUSIVE"), (None, None, "INCONCLUSIVE")])
def test_outcomes_are_the_pre_registered_ones(low, high, expected):
    assert analyse.outcome(low, high).startswith(expected)


def test_the_wider_interval_is_quoted():
    pairs = [dict(measured_difference=d, distinct_problem=g) for d, g in ((0.01, "a"), (0.02, "a"), (-0.01, "b"), (0.0, "c"))]
    r = analyse.family_interval(pairs)
    assert r["mean"] == pytest.approx(0.005) and (r["pairs"], r["distinct_problems"]) == (4, 3)
    widths = [i[1] - i[0] for i in (r["t_interval"], r["bootstrap_interval"])]
    assert r["high"] - r["low"] == pytest.approx(max(widths))


@pytest.mark.parametrize("counts", [{"000": 4000}, {"000": 3760, "001": 240}, {"101": 4000}, {}])
def test_collapsed_counts_are_rejected(counts):
    """All zeros, the 94% zeros the simulator fault produces, any other single outcome, no counts."""
    with pytest.raises(SystemExit, match="REJECTED"):
        run.reject_collapsed([{"000": 500, "111": 500}, counts], "job")


def test_ordinary_counts_pass_the_guard():
    run.reject_collapsed([{"000": 500, "111": 500}, {"000": 700, "001": 800, "111": 500}], "job")


def test_rejected_counts_are_still_saved(tmp_path):
    """A paid job's raw counts must survive the rejection."""
    class Counts:
        def get_counts(self):
            return {"00": 4000}
    result = [type("Pub", (), {"data": type("Data", (dict,), {"c": Counts()})(c=None)})()]
    with pytest.raises(SystemExit, match="REJECTED"):
        run.save_results(str(tmp_path), "job", [QuantumCircuit(1)], result, "HARDWARE")
    with open(tmp_path / "job_counts.json", encoding="utf-8") as f:
        assert json.load(f)["counts"] == [{"00": 4000}]


def test_no_planned_circuit_could_trip_the_guard():
    """The likeliest ideal outcome of every planned circuit is far below the guard's share."""
    with open(run.PLAN, encoding="utf-8") as f:
        planned = [e["circuit"] for family in json.load(f)["candidates"].values() for e in family]
    builders = {e["name"]: e["build"] for e in run.expanded_set()}
    assert len(planned) == 78
    assert max(max(analyse.ideal_distribution(builders[name]()).values()) for name in planned) < 0.15 + 5e-3


def test_the_dry_run_sends_one_circuit_per_call():
    """Several circuits in one simulator call can come back wrong (KNOWN_ISSUES K-33)."""
    with open(run.__file__, encoding="utf-8") as f:
        assert "[send_job([c]).result()[0] for c in circuits]" in f.read()
