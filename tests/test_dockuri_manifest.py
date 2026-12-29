from __future__ import annotations

import importlib
import json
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
