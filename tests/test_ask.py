"""Tests for deterministic PL/EN coverage queries and inert previews."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import testless.collect.pytest_runner as pytest_runner
import testless.tickets.serializer as serializer
from testless.analyze.dead_tests import find_dead_tests
from testless.analyze.duplicate_tests import find_duplicates
from testless.analyze.missing_tests import find_missing_tests
from testless.ask import (
    DUPLICATES_OPERATION,
    MISSING_OPERATION,
    PLANFILES_PREVIEW_OPERATION,
    SCAN_PREVIEW_OPERATION,
    SELECTION_OPERATION,
    ValidationError,
    ask,
    match_intent,
    operation_catalog,
    register_apifit_tools,
)
from testless.cli import main
from testless.collect.coverage_loader import load_coverage_json
from testless.collect.endpoint_inventory import EndpointInventory
from testless.collect.fixture_index import FixtureIndex
from testless.models.findings import TestMeta


def _write_sample_project(root: Path) -> tuple[Path, Path, Path]:
    src_dir = root / "src" / "demo"
    tests_dir = root / "tests"
    src_dir.mkdir(parents=True)
    tests_dir.mkdir(parents=True)

    app_py = src_dir / "app.py"
    app_py.write_text(
        "import requests\n\ndef get_health():\n    return {'ok': True}\n\n"
        "def app_get(app):\n    @app.get('/health')\n    def health():\n        return get_health()\n",
        encoding="utf-8",
    )

    test_file = tests_dir / "test_demo.py"
    test_file.write_text(
        "def test_a(tmp_path):\n    x = 1\n    return x\n\n"
        "def test_b(tmp_path):\n    x = 1\n    return x\n\n"
        "def test_unique():\n    y = 2\n    return y\n",
        encoding="utf-8",
    )

    cov_path = root / "coverage.json"
    cov_payload = {
        "files": {
            "src/demo/app.py": {
                "contexts": {
                    "1": [f"{test_file}::test_a", f"{test_file}::test_b"],
                    "2": [f"{test_file}::test_a", f"{test_file}::test_b"],
                    "3": [f"{test_file}::test_unique"],
                }
            },
            "src/demo/other.py": {
                "contexts": {
                    "1": [f"{test_file}::test_unique"],
                }
            },
        }
    }
    cov_path.write_text(json.dumps(cov_payload), encoding="utf-8")
    return cov_path, root / "src", tests_dir


@pytest.mark.parametrize(
    ("prompt", "expected_op"),
    [
        ("znajdź duplikaty testów", DUPLICATES_OPERATION),
        ("find duplicates", DUPLICATES_OPERATION),
        ("znajdź brakujące testy", MISSING_OPERATION),
        ("missing tests", MISSING_OPERATION),
        ("wybierz testy", SELECTION_OPERATION),
        ("select tests", SELECTION_OPERATION),
        ("podgląd scan", SCAN_PREVIEW_OPERATION),
        ("preview scan", SCAN_PREVIEW_OPERATION),
        ("podgląd planfiles", PLANFILES_PREVIEW_OPERATION),
        ("preview planfiles", PLANFILES_PREVIEW_OPERATION),
    ],
)
def test_match_intent_pl_en_all_operations(prompt: str, expected_op: str) -> None:
    assert match_intent(prompt).operation_id == expected_op


def test_duplicates_parity_with_analyzer(tmp_path: Path) -> None:
    cov_path, _src_dir, tests_dir = _write_sample_project(tmp_path)

    res = ask("znajdz duplikaty", coverage_json=cov_path, sources=[tests_dir], min_overlap=0.75, scope_root=tmp_path)

    cov_map = load_coverage_json(cov_path)
    tests = [
        TestMeta(node_id=f"{tests_dir / 'test_demo.py'}::test_a", file=str(tests_dir / "test_demo.py"), name="test_a"),
        TestMeta(node_id=f"{tests_dir / 'test_demo.py'}::test_b", file=str(tests_dir / "test_demo.py"), name="test_b"),
        TestMeta(
            node_id=f"{tests_dir / 'test_demo.py'}::test_unique",
            file=str(tests_dir / "test_demo.py"),
            name="test_unique",
        ),
    ]
    fx = FixtureIndex()
    fx.scan_directory(tests_dir)
    expected = [d.model_dump(mode="json") for d in find_duplicates(tests, cov_map, fx, min_score=0.75)]

    assert res["operation"] == DUPLICATES_OPERATION
    assert res["readOnly"] is True
    assert res["duplicates"] == expected
    assert len(res["duplicates"]) == 1


def test_missing_parity_with_analyzer(tmp_path: Path) -> None:
    cov_path, src_dir, _tests_dir = _write_sample_project(tmp_path)

    res = ask("missing tests", coverage_json=cov_path, sources=[src_dir], scope_root=tmp_path)

    inventory = EndpointInventory()
    inventory.scan_directory(src_dir)
    cov_map = load_coverage_json(cov_path)
    nids = sorted({nid for fc in cov_map.files.values() for lst in fc.line_to_tests.values() for nid in lst})
    tests = [TestMeta(node_id=nid, file=nid.split("::")[0], name=nid.split("::")[-1]) for nid in nids]
    expected = [m.model_dump(mode="json") for m in find_missing_tests(tests, inventory.endpoints, inventory.services)]

    assert res["operation"] == MISSING_OPERATION
    assert res["readOnly"] is True
    assert res["missingTests"] == expected
    assert len(res["missingTests"]) >= 1


def test_selection_and_dead_tests_parity(tmp_path: Path) -> None:
    cov_path, _src_dir, tests_dir = _write_sample_project(tmp_path)

    res = ask("select tests", coverage_json=cov_path, target_file="src/demo/app.py", scope_root=tmp_path)

    cov_map = load_coverage_json(cov_path)
    nids = sorted({nid for fc in cov_map.files.values() for lst in fc.line_to_tests.values() for nid in lst})
    tests = [TestMeta(node_id=nid, file=nid.split("::")[0], name=nid.split("::")[-1]) for nid in nids]
    expected_dead = [d.model_dump(mode="json") for d in find_dead_tests(tests, cov_map)]

    assert res["operation"] == SELECTION_OPERATION
    assert res["matchedFiles"] == ["src/demo/app.py"]
    assert res["totalSelected"] == 3
    assert res["deadTests"] == expected_dead
    assert len(res["deadTests"]) == 2
    assert all("test_demo.py" in entry["nodeId"] for entry in res["selectedTests"])
    assert tests_dir.name == "tests"


def test_validation_rejects_bad_inputs(tmp_path: Path) -> None:
    cov_path, src_dir, _ = _write_sample_project(tmp_path)
    outside = tmp_path.parent / "outside_cov.json"

    with pytest.raises(ValidationError):
        ask("", coverage_json=cov_path, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates and missing tests", coverage_json=cov_path, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("delete duplicates", coverage_json=cov_path, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates; rm -rf", coverage_json=cov_path, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=tmp_path / "missing.json", scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=outside, scope_root=tmp_path)
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=bad_json, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("missing tests", sources=[tmp_path / "no-such-dir"], scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=cov_path, min_overlap=1.5, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=cov_path, limit=0, scope_root=tmp_path)
    with pytest.raises(ValidationError):
        ask("find duplicates", coverage_json=cov_path, sources=[src_dir], limit=501, scope_root=tmp_path)


def test_previews_and_reads_have_zero_side_effects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cov_path, src_dir, _ = _write_sample_project(tmp_path)

    def _forbid(*args: object, **kwargs: object) -> object:
        raise AssertionError("Side-effect function must not be called")

    monkeypatch.setattr(pytest_runner, "run_pytest", _forbid)
    monkeypatch.setattr(serializer, "write_planfiles", _forbid)
    monkeypatch.setattr(serializer, "write_summary_json", _forbid)

    before_files = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))

    scan_prev = ask("preview scan", sources=[src_dir], out=tmp_path / "cov_out", scope_root=tmp_path)
    assert scan_prev["operation"] == SCAN_PREVIEW_OPERATION
    assert scan_prev["dryRun"] is True
    assert scan_prev["executed"] is False
    assert scan_prev["requiresConfirmation"] is True
    assert "execute_tests" in scan_prev["effects"]
    assert not (tmp_path / "cov_out").exists()

    plan_prev = ask(
        "generuj planfiles",
        coverage_json=cov_path,
        sources=[src_dir],
        out=tmp_path / "plan_out",
        scope_root=tmp_path,
    )
    assert plan_prev["operation"] == PLANFILES_PREVIEW_OPERATION
    assert plan_prev["dryRun"] is True
    assert plan_prev["written"] is False
    assert plan_prev["requiresConfirmation"] is True
    assert "write_planfiles" in plan_prev["effects"]
    assert not (tmp_path / "plan_out").exists()

    after_files = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    assert before_files == after_files


def test_apifit_catalog_and_native_cli(tmp_path: Path) -> None:
    cov_path, src_dir, tests_dir = _write_sample_project(tmp_path)

    catalog = operation_catalog()
    assert catalog["schema"] == "testless.apifit-catalog/v1"
    op_ids = {op["id"] for op in catalog["operations"]}
    assert op_ids == {
        DUPLICATES_OPERATION,
        MISSING_OPERATION,
        SELECTION_OPERATION,
        SCAN_PREVIEW_OPERATION,
        PLANFILES_PREVIEW_OPERATION,
    }

    registered: list[dict] = []

    class _FakeRegistry:
        def register(self, spec: dict) -> None:
            registered.append(spec)

    returned = register_apifit_tools(_FakeRegistry())
    assert len(returned) == 5
    assert len(registered) == 5

    runner = CliRunner()
    cat_res = runner.invoke(main, ["ask", "--catalog"])
    assert cat_res.exit_code == 0, cat_res.output
    assert DUPLICATES_OPERATION in cat_res.output

    dup_res = runner.invoke(
        main,
        [
            "ask",
            "pokaz duplikaty",
            "--coverage-json",
            str(cov_path),
            "--source",
            str(tests_dir),
            "--min-overlap",
            "0.75",
            "--scope-root",
            str(tmp_path),
        ],
    )
    assert dup_res.exit_code == 0, dup_res.output
    payload = json.loads(dup_res.output)
    assert payload["operation"] == DUPLICATES_OPERATION
    assert len(payload["duplicates"]) == 1

    bad_res = runner.invoke(
        main,
        ["ask", "preview scan", "--source", str(src_dir), "--out", "../escape", "--scope-root", str(tmp_path)],
    )
    assert bad_res.exit_code == 2
