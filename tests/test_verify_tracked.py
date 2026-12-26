"""The check that follows SWAPs: same verdicts as the operator check, and it rejects broken routes."""
import pytest
from qiskit import QuantumCircuit

from candor.verify import check_unitary_tracked, check_unitary_transpiled


def original():
    qc = QuantumCircuit(3)
    qc.h(0); qc.cx(0, 1); qc.t(1); qc.rzz(0.4, 1, 2)
    return qc


def routed(width=6, swap=True, last=(2, 3)):
    """Logical 0, 1, 2 start on device qubits 0, 1, 3; one SWAP brings qubit 1 to device qubit 2."""
    qc = QuantumCircuit(width)
    qc.h(0); qc.cx(0, 1); qc.t(1)
    if swap:
        qc.swap(1, 2)
    qc.rzz(0.4, *last)
    return qc


@pytest.mark.parametrize("check", [check_unitary_tracked, check_unitary_transpiled])
@pytest.mark.parametrize("circuit, final, verdict", [
    (routed(), (0, 2, 3), "passed"),
    (routed(), (2, 0, 3), "failed"),                          # wrong final positions
    (routed(last=(0, 3)), (0, 2, 3), "failed"),               # gate on the wrong logical qubit
    (routed(swap=False, last=(1, 3)), (0, 1, 3), "passed"),
])
def test_agrees_with_the_operator_check(check, circuit, final, verdict):
    qc, start, end = original(), (0, 1, 3), final
    if check is check_unitary_transpiled and circuit.count_ops().get("swap"):
        qc = QuantumCircuit(4)                                # it needs the idle qubit that was moved
        qc.compose(original(), range(3), inplace=True)
        start, end = start + (2,), end + (1,)
    assert check(qc, circuit, start, end).label == verdict


def test_does_not_depend_on_how_many_device_qubits_are_touched():
    n = 40
    qc, circuit = QuantumCircuit(2), QuantumCircuit(n)
    qc.h(0); qc.cx(0, 1)
    circuit.h(0)
    for p in range(n - 2):
        circuit.swap(p, p + 1)
    circuit.cx(n - 2, n - 1)
    assert check_unitary_transpiled(qc, circuit, (0, n - 1), (n - 2, n - 1)).skipped
    assert check_unitary_tracked(qc, circuit, (0, n - 1), (n - 2, n - 1)).verified
    circuit.x(n - 1)
    assert check_unitary_tracked(qc, circuit, (0, n - 1), (n - 2, n - 1)).label == "failed"


def test_a_gate_on_an_empty_device_qubit_fails():
    circuit = routed()
    circuit.x(5)
    assert check_unitary_tracked(original(), circuit, (0, 1, 3), (0, 2, 3)).label == "failed"


def test_a_missing_gate_fails():
    circuit = routed()
    del circuit.data[-1]
    assert check_unitary_tracked(original(), circuit, (0, 1, 3), (0, 2, 3)).label == "failed"


def test_a_swap_of_the_program_itself():
    qc = QuantumCircuit(2)
    qc.h(0); qc.swap(0, 1); qc.t(0)
    assert check_unitary_tracked(qc, qc, (0, 1), (0, 1)).verified
    without = QuantumCircuit(2)
    without.h(0); without.t(0)
    assert check_unitary_tracked(qc, without, (0, 1), (0, 1)).label == "failed"


def test_too_many_logical_qubits_is_skipped_not_passed():
    qc = QuantumCircuit(11)
    status = check_unitary_tracked(qc, qc, tuple(range(11)), tuple(range(11)))
    assert status.skipped and not status.verified
