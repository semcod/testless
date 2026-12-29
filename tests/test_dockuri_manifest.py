from __future__ import annotations

import dataclasses
import importlib
import json
import re
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
PKG_DIR = SRC_DIR / "testless"
MANIFEST_PATH = SRC_DIR / "dockuri.json"

EXPECTED_OPERATION_IDS = {
    "read_testless_operation_catalog",
    "match_testless_intent",
    "load_testless_config",
    "find_testless_dead_tests",
    "find_testless_duplicate_tests",
    "render_testless_smoke_test",
}
ALLOWED_EFFECTS = {"pure", "read"}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            msg = f"Duplicate JSON key: {key}"
            raise ValueError(msg)
        result[key] = value
    return result


def _load_manifest() -> dict[str, Any]:
    raw = MANIFEST_PATH.read_text(encoding="utf-8")
    data = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    if not isinstance(data, dict):
        msg = "Manifest root must be a JSON object"
        raise TypeError(msg)
    return data


def _resolve_runtime_ref(runtime_ref: str) -> Callable[..., Any]:
    rel_path, attr_name = runtime_ref.split(":", 1)
    target = (ROOT / rel_path).resolve()
    pkg_root = PKG_DIR.resolve()
    src_root = SRC_DIR.resolve()
    if not target.is_relative_to(pkg_root) or not target.is_file():
        msg = f"runtimeRef outside src/testless/ or missing: {runtime_ref}"
        raise AssertionError(msg)
    module_name = ".".join(target.relative_to(src_root).with_suffix("").parts)
    module = importlib.import_module(module_name)
    fn = getattr(module, attr_name)
    if not callable(fn):
        msg = f"runtimeRef target is not callable: {runtime_ref}"
        raise TypeError(msg)
    return cast(Callable[..., Any], fn)


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    msg = f"Unsupported schema type: {expected!r}"
    raise AssertionError(msg)


def _validate_subset(instance: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema:
        expected = schema["const"]
        if type(instance) is not type(expected) or instance != expected:
            raise ValueError(f"{path}: expected const {expected!r}, got {instance!r}")
    if "enum" in schema and not any(
        type(instance) is type(opt) and instance == opt for opt in schema["enum"]
    ):
        raise ValueError(f"{path}: {instance!r} not in enum {schema['enum']!r}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_matches_type(instance, t) for t in types):
            raise ValueError(f"{path}: expected type {types!r}, got {type(instance).__name__}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise ValueError(f"{path}: length {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValueError(f"{path}: {instance!r} does not match pattern {schema['pattern']!r}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            raise ValueError(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            raise ValueError(f"{path}: {instance} > maximum {schema['maximum']}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            raise ValueError(f"{path}: length {len(instance)} < minItems {schema['minItems']}")
        if "items" in schema:
            for idx, item in enumerate(instance):
                _validate_subset(item, schema["items"], f"{path}[{idx}]")
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                raise ValueError(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(instance) - set(props)
            if extra:
                raise ValueError(f"{path}: unexpected additional properties {sorted(extra)!r}")
        for key, sub_schema in props.items():
            if key in instance:
                _validate_subset(instance[key], sub_schema, f"{path}.{key}")


def _validate_schema(instance: Any, schema: dict[str, Any]) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ModuleNotFoundError:
        _validate_subset(instance, schema)
        return
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(instance)


def _validation_error_types() -> tuple[type[Exception], ...]:
    try:
        from jsonschema import ValidationError
    except ModuleNotFoundError:
        return (ValueError,)
    return (ValueError, ValidationError)


class TestDockuriManifest(unittest.TestCase):
    def test_manifest_is_closed_pure_and_non_authoritative(self) -> None:
        manifest = _load_manifest()
        self.assertEqual(manifest.get("schema"), "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest.get("app"), "semcod-testless")
        self.assertEqual(manifest.get("repository"), "https://github.com/semcod/testless")
        self.assertEqual(manifest.get("authority"), "catalog_only_no_execution_grant")
        self.assertIs(manifest.get("grants_execution_authority"), False)

        operations = manifest.get("operations")
        self.assertIsInstance(operations, list)
        assert isinstance(operations, list)
        self.assertEqual(len(operations), 6)

        seen_ids: set[str] = set()
        seen_uris: set[str] = set()
        for op in operations:
            self.assertIsInstance(op, dict)
            assert isinstance(op, dict)
            op_id = op.get("id")
            uri = op.get("uri")
            effects = op.get("effects")
            schema = op.get("inputSchema")

            self.assertIsInstance(op_id, str)
            assert isinstance(op_id, str)
            self.assertNotIn(op_id, seen_ids)
            seen_ids.add(op_id)

            self.assertIsInstance(uri, str)
            assert isinstance(uri, str)
            self.assertTrue(uri.startswith("proc://semcod-testless/"))
            self.assertTrue(uri.endswith("/v1"))
            self.assertNotIn(uri, seen_uris)
            seen_uris.add(uri)

            self.assertIsInstance(effects, list)
            assert isinstance(effects, list)
            self.assertTrue(effects)
            self.assertTrue(set(effects).issubset(ALLOWED_EFFECTS))

            self.assertIsInstance(schema, dict)
            assert isinstance(schema, dict)
            self.assertEqual(schema.get("type"), "object")
            self.assertIs(schema.get("additionalProperties"), False)

        self.assertEqual(seen_ids, EXPECTED_OPERATION_IDS)

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        from testless.ask import ValidationError
        from testless.collect.endpoint_inventory import EndpointInfo
        from testless.collect.fixture_index import FixtureIndex
        from testless.config import TestlessConfig
        from testless.models.coverage_map import CoverageMap

        manifest = _load_manifest()
        operations = manifest["operations"]
        callables: dict[str, Callable[..., Any]] = {
            str(op["id"]): _resolve_runtime_ref(str(op["runtimeRef"]))
            for op in operations
        }
        self.assertEqual(set(callables.keys()), EXPECTED_OPERATION_IDS)

        read_catalog = callables["read_testless_operation_catalog"]
        catalog = read_catalog()
        self.assertIsInstance(catalog, dict)
        self.assertEqual(catalog.get("schema"), "testless.apifit-catalog/v1")
        self.assertTrue(catalog.get("operations"))

        match_intent = callables["match_testless_intent"]
        spec = match_intent("find duplicates")
        self.assertIn("find duplicates", spec.en_phrases)
        with self.assertRaises(ValidationError):
            match_intent("delete; rm -rf /")

        load_config = callables["load_testless_config"]
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_path = Path(tmp_dir) / "testless.yml"
            cfg_path.write_text(
                "packages:\n  - demo\nmin_duplicate_score: 0.9\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_path)
            self.assertIsInstance(cfg, TestlessConfig)
            self.assertEqual(cfg.packages, ["demo"])
            self.assertEqual(cfg.min_duplicate_score, 0.9)
            with self.assertRaises(FileNotFoundError):
                load_config(Path(tmp_dir) / "missing.yml")

        find_dead = callables["find_testless_dead_tests"]
        self.assertEqual(find_dead([], CoverageMap()), [])

        find_dups = callables["find_testless_duplicate_tests"]
        self.assertEqual(find_dups([], CoverageMap(), FixtureIndex()), [])

        render_smoke = callables["render_testless_smoke_test"]
        ep = EndpointInfo(
            path="/health",
            method="GET",
            module="app",
            handler="health",
        )
        rendered = render_smoke(ep)
        self.assertIn("def test_health_success(client):", rendered)
        self.assertIn('"/health"', rendered)

    def test_all_six_output_schemas_are_closed_and_validate_live_outputs(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        manifest = _load_manifest()
        by_id = {str(op["id"]): op for op in manifest["operations"]}
        self.assertEqual(set(by_id), EXPECTED_OPERATION_IDS)
        for op_id, op in by_id.items():
            out_schema = op.get("outputSchema")
            self.assertIsInstance(out_schema, dict, op_id)
            assert isinstance(out_schema, dict)
            if out_schema.get("type") == "object":
                self.assertIs(out_schema.get("additionalProperties"), False, op_id)
            elif out_schema.get("type") == "array":
                items = out_schema.get("items")
                self.assertIsInstance(items, dict, op_id)
                assert isinstance(items, dict)
                self.assertIs(items.get("additionalProperties"), False, op_id)

        err_types = _validation_error_types()

        from testless.analyze.dead_tests import find_dead_tests
        from testless.analyze.duplicate_tests import find_duplicates
        from testless.ask import match_intent, operation_catalog
        from testless.collect.endpoint_inventory import EndpointInfo
        from testless.collect.fixture_index import FixtureIndex
        from testless.config import load_config
        from testless.models.coverage_map import CoverageMap
        from testless.models.findings import DeadTestFinding, DuplicateFinding
        from testless.suggest.smoke import render_smoke_test

        # 1. read_testless_operation_catalog
        cat_schema = by_id["read_testless_operation_catalog"]["outputSchema"]
        cat_out = operation_catalog()
        _validate_schema(cat_out, cat_schema)
        with self.assertRaises(err_types):
            _validate_schema({**cat_out, "schema": "testless.apifit-catalog/v2"}, cat_schema)
        with self.assertRaises(err_types):
            _validate_schema({**cat_out, "extra": True}, cat_schema)

        # 2. match_testless_intent
        mi_schema = by_id["match_testless_intent"]["outputSchema"]
        mi_out = json.loads(json.dumps(dataclasses.asdict(match_intent("find duplicates"))))
        _validate_schema(mi_out, mi_schema)
        with self.assertRaises(err_types):
            _validate_schema({**mi_out, "extra": True}, mi_schema)

        # 3. load_testless_config
        cfg_schema = by_id["load_testless_config"]["outputSchema"]
        cfg_out = load_config(None).model_dump(mode="json")
        _validate_schema(cfg_out, cfg_schema)
        with self.assertRaises(err_types):
            _validate_schema({**cfg_out, "min_duplicate_score": 1.5}, cfg_schema)
        with self.assertRaises(err_types):
            _validate_schema({**cfg_out, "extra": True}, cfg_schema)

        # 4. find_testless_dead_tests
        dead_schema = by_id["find_testless_dead_tests"]["outputSchema"]
        _validate_schema(find_dead_tests([], CoverageMap()), dead_schema)
        dead_sample = DeadTestFinding(node_id="tests/test_a.py::test_x", file="tests/test_a.py").model_dump(
            mode="json"
        )
        _validate_schema([dead_sample], dead_schema)
        with self.assertRaises(err_types):
            _validate_schema([{**dead_sample, "unique_lines": -1}], dead_schema)
        with self.assertRaises(err_types):
            _validate_schema([{**dead_sample, "extra": True}], dead_schema)

        # 5. find_testless_duplicate_tests
        dup_schema = by_id["find_testless_duplicate_tests"]["outputSchema"]
        _validate_schema(find_duplicates([], CoverageMap(), FixtureIndex()), dup_schema)
        dup_sample = DuplicateFinding(
            test_a="tests/test_a.py::test_1",
            test_b="tests/test_a.py::test_2",
            score=0.95,
        ).model_dump(mode="json")
        _validate_schema([dup_sample], dup_schema)
        with self.assertRaises(err_types):
            _validate_schema([{**dup_sample, "score": 1.5}], dup_schema)
        with self.assertRaises(err_types):
            _validate_schema([{**dup_sample, "extra": True}], dup_schema)

        # 6. render_testless_smoke_test
        smoke_schema = by_id["render_testless_smoke_test"]["outputSchema"]
        ep = EndpointInfo(path="/health", method="GET", module="app", handler="health")
        _validate_schema(render_smoke_test(ep), smoke_schema)
        with self.assertRaises(err_types):
            _validate_schema("", smoke_schema)
