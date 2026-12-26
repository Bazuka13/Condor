"""Tests that the dependency files agree with each other and with reality.

Covers docs/KNOWN_ISSUES.md E-2: ``requirements.txt`` used to carry loose
specifiers (notably ``qiskit>=1.0``) that disagreed with the pinned
``requirements.lock.txt``. A reader following the README could install a
materially different environment from the one that produced the results --
Qiskit 1.x, for instance, still ships the StochasticSwap routing pass whose
absence CANDOR's baseline naming now depends on (K-8).

These tests are deliberately cheap: they parse files, they do not install
anything.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = REPO_ROOT / "requirements.txt"
LOCKFILE = REPO_ROOT / "requirements.lock.txt"


def _canonical(name: str) -> str:
    """PEP 503 canonical distribution name."""
    return re.sub(r"[-_.]+", "-", name).strip().lower()


def _parse(path: Path) -> Dict[str, str]:
    """Parse a pinned requirements file into {canonical_name: version}.

    Raises if any requirement is not an exact ``==`` pin, which is the property
    we actually care about.
    """
    out: Dict[str, str] = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "==" not in line:
            raise AssertionError(
                f"{path.name}:{lineno}: requirement {line!r} is not an exact pin. "
                "Every dependency must be pinned so the environment is reproducible."
            )
        name, _, version = line.partition("==")
        out[_canonical(name)] = version.strip()
    return out


@pytest.fixture(scope="module")
def direct_deps() -> Dict[str, str]:
    return _parse(REQUIREMENTS)


@pytest.fixture(scope="module")
def locked_deps() -> Dict[str, str]:
    return _parse(LOCKFILE)


def test_both_dependency_files_exist() -> None:
    assert REQUIREMENTS.is_file(), "requirements.txt is missing"
    assert LOCKFILE.is_file(), "requirements.lock.txt is missing"


def test_requirements_are_all_exact_pins(direct_deps: Dict[str, str]) -> None:
    """E-2: no loose specifiers. _parse raises on anything that is not ``==``."""
    assert direct_deps, "requirements.txt declared no dependencies"
    for name, version in direct_deps.items():
        assert version, f"{name} has an empty version pin"


def test_lockfile_is_all_exact_pins(locked_deps: Dict[str, str]) -> None:
    assert len(locked_deps) > 50, (
        f"requirements.lock.txt has only {len(locked_deps)} entries; it should pin "
        "the full transitive closure"
    )


def test_every_direct_dependency_appears_in_the_lockfile(
    direct_deps: Dict[str, str], locked_deps: Dict[str, str]
) -> None:
    missing = sorted(name for name in direct_deps if name not in locked_deps)
    assert not missing, (
        f"declared in requirements.txt but absent from requirements.lock.txt: {missing}. "
        "reproduce.sh installs the lock file, so these would never be installed."
    )


def test_direct_dependency_versions_match_the_lockfile(
    direct_deps: Dict[str, str], locked_deps: Dict[str, str]
) -> None:
    """The core of E-2: the two files must not disagree about any version."""
    disagreements = {
        name: (version, locked_deps[name])
        for name, version in direct_deps.items()
        if name in locked_deps and locked_deps[name] != version
    }
    assert not disagreements, (
        "requirements.txt and requirements.lock.txt disagree "
        f"(name: requirements.txt vs lock): {disagreements}"
    )


def test_dev_extras_are_pinned_and_stay_out_of_the_lock(locked_deps: Dict[str, str]) -> None:
    """requirements-dev.txt adds packages and never changes a locked version."""
    extras = _parse(REPO_ROOT / "requirements-dev.txt")
    assert "pytket" in extras and "mqt-qmap" in extras
    assert not set(extras) & set(locked_deps)


def test_qiskit_is_pinned_to_2x(direct_deps: Dict[str, str]) -> None:
    """Qiskit 1.x still has StochasticSwap; CANDOR's naming assumes 2.x (K-8).

    ``qiskit>=1.0`` was the specific loose pin recorded in E-2.
    """
    version = direct_deps.get("qiskit")
    assert version is not None, "qiskit is not declared in requirements.txt"
    major = int(version.split(".")[0])
    assert major >= 2, (
        f"requirements.txt pins qiskit=={version}. Qiskit 1.x still provides the "
        "'stochastic' routing plugin, which tests/test_baseline_naming.py asserts "
        "is absent. Pin 2.x."
    )


def test_installed_environment_matches_the_direct_pins(
    direct_deps: Dict[str, str],
) -> None:
    """The environment running these tests must match what the files claim.

    This is what makes the other tests more than bookkeeping: it catches an
    environment that has drifted from its own lock file.
    """
    from importlib.metadata import PackageNotFoundError, version as installed_version

    drift = {}
    for name, want in direct_deps.items():
        try:
            have = installed_version(name)
        except PackageNotFoundError:
            drift[name] = (want, "NOT INSTALLED")
            continue
        if have != want:
            drift[name] = (want, have)

    assert not drift, (
        "the active environment does not match requirements.txt "
        f"(name: pinned vs installed): {drift}. Rebuild it with ./reproduce.sh env"
    )
