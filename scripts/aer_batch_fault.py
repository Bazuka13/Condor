"""Reproduce the simulator fault of 26 December 2026 (docs/KNOWN_ISSUES.md K-33).

qiskit-aer picks a method per circuit when method="automatic". When one call holds a large circuit
first (statevector) and a smaller one after it (density_matrix), and the noise contains a
relaxation channel with T2 > T1, the smaller circuit's counts are wrong. The same circuit is right alone,
right when it comes first, and right when either method is forced for the whole call.

Everything here is SIMULATION. Writes results/hardware_v3/simulator_fault.json.
"""
import json, os, sys, warnings
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")

import qiskit, qiskit_aer, qiskit_ibm_runtime  # noqa: E402
from qiskit import QuantumCircuit, qpy  # noqa: E402
from qiskit_aer import AerSimulator  # noqa: E402
from qiskit_aer.noise import NoiseModel, thermal_relaxation_error  # noqa: E402

OUT = "results/hardware_v3/simulator_fault.json"
DAY3 = "results/hardware_v3/dry_run/dryrun-day3_executed.qpy"


def ones(n):
    """Ideal output: always all ones. The T gate keeps Aer off its stabilizer method."""
    qc = QuantumCircuit(n)
    qc.x(range(n)); qc.t(0); qc.measure_all()
    return qc


def minimal(t2, sizes, method="automatic", shots=1000):
    """Share of shots with the right answer, for each circuit of one call."""
    noise = NoiseModel()
    noise.add_all_qubit_quantum_error(thermal_relaxation_error(100.0, t2, 1.0), ["x"])
    result = AerSimulator(noise_model=noise, method=method).run([ones(n) for n in sizes], shots=shots, seed_simulator=1).result()
    return [dict(qubits=n, method_used=e.metadata["method"], correct_share=result.get_counts(i).get("1" * n, 0) / shots)
            for i, (n, e) in enumerate(zip(sizes, result.results))]


def day3(batches, shots=4000):
    """The circuits of the day-3 dry run: share of shots that read all zeros."""
    from qiskit_ibm_runtime.fake_provider import FakeFez
    with open(DAY3, "rb") as f:
        circuits = qpy.load(f)
    out = []
    for pubs, method in batches:
        simulator = AerSimulator.from_backend(FakeFez(), method=method)
        result = simulator.run([circuits[i] for i in pubs], shots=shots, memory=True, seed_simulator=1).result()
        out.append(dict(pubs_in_one_call=list(pubs), method=method, circuits=[
            dict(pub=i, method_used=e.metadata["method"], active_qubits=e.metadata["num_qubits"],
                 all_zeros_share=sum(int(m, 16) == 0 for m in e.data.memory) / shots) for i, e in zip(pubs, result.results)]))
    return out


if __name__ == "__main__":
    small = [dict(t1=100.0, t2=t2, circuits_in_one_call=sizes, method=method, result=minimal(t2, sizes, method))
             for t2 in (80.0, 150.0) for sizes, method in (([3], "automatic"), ([3, 12], "automatic"), ([12, 3], "automatic"),
                                                            ([12, 3], "statevector"), ([12, 3], "density_matrix"))]
    real = day3([((i,), "automatic") for i in range(12)] + [(tuple(range(12)), "automatic"), ((0, 4), "statevector"), ((4, 0), "automatic")])      # a forced density matrix needs over 4 GB here
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(source="SIMULATION", versions=dict(qiskit=qiskit.__version__, qiskit_aer=qiskit_aer.__version__, qiskit_ibm_runtime=qiskit_ibm_runtime.__version__),
                       minimal=small, day3_batch=real), f, indent=1)
        f.write("\n")
    for r in small:
        print(f"T1 100 T2 {r['t2']:.0f} {r['method']:14s}", [(c["qubits"], c["method_used"], c["correct_share"]) for c in r["result"]])
    for r in real:
        print(r["method"], [(c["pub"], c["active_qubits"], c["method_used"][:7], round(c["all_zeros_share"], 3)) for c in r["circuits"]])
