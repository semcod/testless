"""Deterministic PL/EN typed coverage queries and inert scan/planfiles previews."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from testless.analyze.dead_tests import find_dead_tests
from testless.analyze.duplicate_tests import find_duplicates
from testless.analyze.missing_tests import find_missing_tests
from testless.collect.coverage_loader import load_coverage_json
from testless.collect.endpoint_inventory import EndpointInventory
from testless.collect.fixture_index import FixtureIndex
from testless.models.coverage_map import CoverageMap
from testless.models.findings import TestMeta

DUPLICATES_OPERATION = "testless.duplicates.analyze"
MISSING_OPERATION = "testless.missing.analyze"
SELECTION_OPERATION = "testless.selection.analyze"
SCAN_PREVIEW_OPERATION = "testless.scan.preview"
PLANFILES_PREVIEW_OPERATION = "testless.planfiles.preview"

_FORBIDDEN_CHARS = ';&|$`<>\\"'
_SAFE_PROMPT_RE = re.compile(r"^[\w ./\\:@+=,-]+$", re.UNICODE)
_COMPOUND_RE = re.compile(
    r"(?<![/\\._-])\b(?:and|or|then|also|plus|i|oraz|albo|lub|potem|nastepnie)\b(?![/\\._-])",
    re.IGNORECASE,
)
_MUTATING_RE = re.compile(
    r"(?<![/\\._-])\b(?:"
    r"apply|delete|remove|rm|write|mutate|overwrite|commit|push|merge|"
    r"usun|skasuj|zapisz|nadpisz|zmien|modyfikuj"
    r")\b(?![/\\._-])",
    re.IGNORECASE,
)

DEFAULT_LIMIT = 50
MAX_LIMIT = 500


class ValidationError(ValueError):
    """Raised when a query or its parameters fail strict validation."""


@dataclass(frozen=True)
class ParamSpec:
    """Typed parameter definition mapped to CLI flags and ApiFit metadata."""

    name: str
    flag: str
    param_type: str
    description: str
    required: bool = False
    default: Any = None

    def to_apifit_param(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "flag": self.flag,
            "type": self.param_type,
            "required": self.required,
            "default": self.default,
            "description": self.description,
        }

    def to_json_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {
            "type": self.param_type,
            "description": self.description,
        }
        if self.default is not None:
            schema["default"] = self.default
        return schema


@dataclass(frozen=True)
class OperationSpec:
    """Single source of truth for bounded testless query and preview operations."""

    operation_id: str
    entity: str
    operation: str
    mcp_name: str
    title: str
    description: str
    cli_argv: tuple[str, ...]
    pl_phrases: tuple[str, ...]
    en_phrases: tuple[str, ...]
    params: tuple[ParamSpec, ...]
    read_only: bool = True
    effects: tuple[str, ...] = ("read",)
    requires_confirmation: bool = False
    writes_output: bool = False

    def to_apifit_spec(self) -> dict[str, Any]:
        properties = {p.name: p.to_json_schema() for p in self.params}
        required = [p.name for p in self.params if p.required]
        return {
            "id": self.operation_id,
            "entity": self.entity,
            "operation": self.operation,
            "mcpName": self.mcp_name,
            "title": self.title,
            "description": self.description,
            "cliArgv": list(self.cli_argv),
            "readOnly": self.read_only,
            "effects": list(self.effects),
            "requiresConfirmation": self.requires_confirmation,
            "writesOutput": self.writes_output,
            "phrases": {"pl": list(self.pl_phrases), "en": list(self.en_phrases)},
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
            "params": [p.to_apifit_param() for p in self.params],
        }


_COMMON_COVERAGE_PARAM = ParamSpec(
    name="coverage_json",
    flag="--coverage-json",
    param_type="string",
    description="Path to an existing coverage.json artifact inside scope_root.",
)
_COMMON_SOURCES_PARAM = ParamSpec(
    name="sources",
    flag="--source",
    param_type="array",
    description="Source directories within scope_root to inspect.",
)
_COMMON_LIMIT_PARAM = ParamSpec(
    name="limit",
    flag="--limit",
    param_type="integer",
    description="Maximum number of findings returned (1-500).",
    default=DEFAULT_LIMIT,
)

_OPERATIONS: tuple[OperationSpec, ...] = (
    OperationSpec(
        operation_id=DUPLICATES_OPERATION,
        entity="duplicates",
        operation="analyze",
        mcp_name="testless_duplicates_analyze",
        title="Analyze duplicate tests",
        description="Read-only duplicate test detection over an existing coverage context.",
        cli_argv=("testless", "duplicates"),
        pl_phrases=(
            "duplikaty testow",
            "znajdz duplikaty",
            "zduplikowane testy",
            "pokaz duplikaty",
        ),
        en_phrases=(
            "find duplicates",
            "duplicate tests",
            "list duplicates",
            "analyze duplicates",
        ),
        params=(
            _COMMON_COVERAGE_PARAM,
            ParamSpec(
                name="min_overlap",
                flag="--min-overlap",
                param_type="number",
                description="Minimum duplicate similarity threshold in [0.0, 1.0].",
                default=0.85,
            ),
            _COMMON_SOURCES_PARAM,
            _COMMON_LIMIT_PARAM,
        ),
    ),
    OperationSpec(
        operation_id=MISSING_OPERATION,
        entity="missing",
        operation="analyze",
        mcp_name="testless_missing_analyze",
        title="Analyze missing tests",
        description="Read-only suggestion of missing smoke, SQL, HTTP and retry tests.",
        cli_argv=("testless", "missing"),
        pl_phrases=(
            "brakujace testy",
            "znajdz brakujace testy",
            "sugeruj testy",
            "brak testow",
        ),
        en_phrases=(
            "find missing tests",
            "missing tests",
            "suggest tests",
            "analyze missing tests",
        ),
        params=(
            _COMMON_SOURCES_PARAM,
            _COMMON_COVERAGE_PARAM,
            _COMMON_LIMIT_PARAM,
        ),
    ),
    OperationSpec(
        operation_id=SELECTION_OPERATION,
        entity="selection",
        operation="analyze",
        mcp_name="testless_selection_analyze",
        title="Select tests and dead coverage",
        description="Read-only test selection and dead-test analysis from coverage contexts.",
        cli_argv=("testless", "doctor"),
        pl_phrases=(
            "wybierz testy",
            "wybor testow",
            "martwe testy",
            "analiza pokrycia",
            "testy dla pliku",
        ),
        en_phrases=(
            "select tests",
            "test selection",
            "dead tests",
            "coverage analysis",
            "tests for file",
        ),
        params=(
            _COMMON_COVERAGE_PARAM,
            ParamSpec(
                name="target_file",
                flag="--target-file",
                param_type="string",
                description="Optional source file suffix or path filter for test selection.",
            ),
            _COMMON_SOURCES_PARAM,
            _COMMON_LIMIT_PARAM,
        ),
    ),
    OperationSpec(
        operation_id=SCAN_PREVIEW_OPERATION,
        entity="scan",
        operation="preview",
        mcp_name="testless_scan_preview",
        title="Preview pytest scan",
        description="Inert preview of `testless scan` without running pytest or writing artifacts.",
        cli_argv=("testless", "scan"),
        pl_phrases=(
            "skanuj testy",
            "uruchom scan",
            "podglad scan",
            "wykonaj skanowanie",
        ),
        en_phrases=(
            "scan tests",
            "run scan",
            "preview scan",
            "collect coverage",
        ),
        params=(
            _COMMON_SOURCES_PARAM,
            ParamSpec(
                name="out",
                flag="--out",
                param_type="string",
                description="Declared coverage output directory within scope_root (not written in preview).",
            ),
        ),
        read_only=False,
        effects=("execute_tests", "write_coverage"),
        requires_confirmation=True,
        writes_output=True,
    ),
    OperationSpec(
        operation_id=PLANFILES_PREVIEW_OPERATION,
        entity="planfiles",
        operation="preview",
        mcp_name="testless_planfiles_preview",
        title="Preview planfiles generation",
        description="Inert preview of `testless planfiles` without generating YAML files.",
        cli_argv=("testless", "planfiles"),
        pl_phrases=(
            "generuj planfiles",
            "utworz planfiles",
            "podglad planfiles",
            "wygeneruj planfile",
        ),
        en_phrases=(
            "generate planfiles",
            "build planfiles",
            "preview planfiles",
            "emit planfiles",
        ),
        params=(
            _COMMON_COVERAGE_PARAM,
            _COMMON_SOURCES_PARAM,
            ParamSpec(
                name="out",
                flag="--out",
                param_type="string",
                description="Declared planfiles output directory within scope_root (not written in preview).",
            ),
        ),
        read_only=False,
        effects=("write_planfiles",),
        requires_confirmation=True,
        writes_output=True,
    ),
)


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    ascii_folded = ascii_folded.replace("ł", "l").replace("Ł", "l")
    return " ".join(ascii_folded.lower().strip().split())


def match_intent(prompt: str) -> OperationSpec:
    """Resolve a bounded PL/EN query to exactly one OperationSpec."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValidationError("Query prompt must be a non-empty string.")
    if any(ch in prompt for ch in _FORBIDDEN_CHARS) or "\x00" in prompt:
        raise ValidationError("Query prompt contains forbidden characters.")
    normalized = _normalize_text(prompt)
    if not normalized or not _SAFE_PROMPT_RE.fullmatch(normalized):
        raise ValidationError("Query prompt contains unsupported characters.")
    if _MUTATING_RE.search(normalized):
        raise ValidationError("Mutating actions are not allowed via ask; use explicit CLI commands.")
    if _COMPOUND_RE.search(normalized):
        raise ValidationError("Compound multi-action queries are not supported.")

    candidates: list[tuple[int, OperationSpec]] = []
    for spec in _OPERATIONS:
        for phrase in (*spec.pl_phrases, *spec.en_phrases):
            norm_phrase = _normalize_text(phrase)
            if normalized == norm_phrase:
                return spec
            if norm_phrase in normalized:
                candidates.append((len(norm_phrase), spec))

    if not candidates:
        raise ValidationError(f"Unsupported testless query: {prompt!r}")

    candidates.sort(key=lambda item: item[0], reverse=True)
    top_len = candidates[0][0]
    top_ops = {spec.operation_id for length, spec in candidates if length == top_len}
    if len(top_ops) > 1:
        raise ValidationError(f"Ambiguous testless query: {prompt!r}")
    return candidates[0][1]


def operation_catalog() -> dict[str, Any]:
    """Return the typed ApiFit-compatible operation catalog for testless."""
    return {
        "schema": "testless.apifit-catalog/v1",
        "operations": [spec.to_apifit_spec() for spec in _OPERATIONS],
    }


def register_apifit_tools(registry: Any = None) -> list[dict[str, Any]]:
    """Return ApiFit specs and optionally register them if ApiFit exposes a registrar."""
    specs = [spec.to_apifit_spec() for spec in _OPERATIONS]
    if registry is not None:
        register = getattr(registry, "register", None)
        if callable(register):
            for entry in specs:
                register(entry)
    return specs


def _resolve_scope_root(scope_root: str | Path | None) -> Path:
    root = Path(".") if scope_root is None else Path(scope_root)
    if not root.exists() or not root.is_dir():
        raise ValidationError(f"scope_root is not an existing directory: {scope_root!r}")
    return root.resolve()


def _resolve_scoped_path(raw: str | Path, root: Path, *, label: str) -> Path:
    raw_str = str(raw).strip()
    if not raw_str or "\x00" in raw_str:
        raise ValidationError(f"Invalid {label} path.")
    candidate = Path(raw_str)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValidationError(f"{label} escapes scope_root: {raw!r}") from exc
    return resolved


def _validate_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > MAX_LIMIT:
        raise ValidationError(f"limit must be an integer between 1 and {MAX_LIMIT}, got {limit!r}")
    return limit


def _validate_min_overlap(min_overlap: float | None) -> float:
    value = 0.85 if min_overlap is None else float(min_overlap)
    if value < 0.0 or value > 1.0:
        raise ValidationError(f"min_overlap must be in [0.0, 1.0], got {min_overlap!r}")
    return value


def _validate_sources(sources: tuple[str | Path, ...] | list[str | Path], root: Path) -> list[Path]:
    resolved: list[Path] = []
    for item in sources:
        path = _resolve_scoped_path(item, root, label="source")
        if not path.exists() or not path.is_dir():
            raise ValidationError(f"Source directory does not exist: {item!r}")
        resolved.append(path)
    return resolved


def _load_validated_coverage(coverage_json: str | Path | None, root: Path, *, required: bool) -> tuple[Path | None, CoverageMap]:
    if coverage_json is None:
        default_cov = root / ".testless" / "coverage.json"
        if default_cov.is_file():
            coverage_json = default_cov
        elif required:
            raise ValidationError("coverage_json is required for coverage queries.")
        else:
            return None, CoverageMap()

    cov_path = _resolve_scoped_path(coverage_json, root, label="coverage_json")
    if not cov_path.is_file():
        raise ValidationError(f"Coverage artifact does not exist: {coverage_json!r}")
    try:
        payload = json.loads(cov_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError(f"Invalid coverage JSON in {coverage_json!r}: {exc}") from exc
    if not isinstance(payload, dict) or "files" not in payload:
        raise ValidationError(f"Coverage JSON must be an object with 'files': {coverage_json!r}")
    return cov_path, load_coverage_json(cov_path)


def _tests_from_coverage(cov_map: CoverageMap) -> list[TestMeta]:
    all_node_ids: set[str] = set()
    for fc in cov_map.files.values():
        for tests_list in fc.line_to_tests.values():
            all_node_ids.update(tests_list)
    return [
        TestMeta(node_id=nid, file=nid.split("::")[0], name=nid.split("::")[-1])
        for nid in sorted(all_node_ids)
    ]


def _run_duplicates(
    spec: OperationSpec,
    root: Path,
    cov_path: Path,
    cov_map: CoverageMap,
    source_dirs: list[Path],
    min_overlap: float,
    limit: int,
) -> dict[str, Any]:
    tests = _tests_from_coverage(cov_map)
    fixture_index = FixtureIndex()
    scan_roots = source_dirs or ([root / "tests"] if (root / "tests").is_dir() else [])
    for folder in scan_roots:
        fixture_index.scan_directory(folder)
    dups = find_duplicates(tests, cov_map, fixture_index, min_score=min_overlap)
    return {
        "schema": "testless.ask-response/v1",
        "operation": spec.operation_id,
        "readOnly": True,
        "effects": list(spec.effects),
        "coverageJson": str(cov_path),
        "minOverlap": min_overlap,
        "limit": limit,
        "totalFindings": len(dups),
        "duplicates": [d.model_dump(mode="json") for d in dups[:limit]],
    }


def _run_missing(
    spec: OperationSpec,
    root: Path,
    cov_path: Path | None,
    cov_map: CoverageMap,
    source_dirs: list[Path],
    limit: int,
) -> dict[str, Any]:
    scan_dirs = source_dirs
    if not scan_dirs:
        default_src = root / "src"
        scan_dirs = [default_src] if default_src.is_dir() else [root]
    inventory = EndpointInventory()
    for folder in scan_dirs:
        inventory.scan_directory(folder)
    tests = _tests_from_coverage(cov_map)
    findings = find_missing_tests(tests, inventory.endpoints, inventory.services)
    return {
        "schema": "testless.ask-response/v1",
        "operation": spec.operation_id,
        "readOnly": True,
        "effects": list(spec.effects),
        "coverageJson": str(cov_path) if cov_path else None,
        "sources": [str(p) for p in scan_dirs],
        "limit": limit,
        "totalFindings": len(findings),
        "missingTests": [m.model_dump(mode="json") for m in findings[:limit]],
    }


def _matches_target(file_path: str, target_file: str | None, source_dirs: list[Path], root: Path) -> bool:
    norm_file = Path(file_path).as_posix()
    if target_file:
        norm_target = Path(target_file).as_posix().lstrip("./")
        if norm_file != norm_target and not norm_file.endswith(f"/{norm_target}") and not norm_file.endswith(norm_target):
            return False
    if source_dirs:
        rel_prefixes = []
        for sdir in source_dirs:
            try:
                rel_prefixes.append(sdir.relative_to(root).as_posix())
            except ValueError:
                rel_prefixes.append(sdir.as_posix())
        if not any(
            prefix == "." or norm_file == prefix or norm_file.startswith(f"{prefix}/")
            for prefix in rel_prefixes
        ):
            return False
    return True


def _run_selection(
    spec: OperationSpec,
    root: Path,
    cov_path: Path,
    cov_map: CoverageMap,
    source_dirs: list[Path],
    target_file: str | None,
    limit: int,
) -> dict[str, Any]:
    if target_file is not None and not str(target_file).strip():
        raise ValidationError("target_file must not be empty.")
    tests = _tests_from_coverage(cov_map)
    dead = find_dead_tests(tests, cov_map)

    selected_counts: dict[str, int] = {}
    matched_files: list[str] = []
    for file_path in sorted(cov_map.files):
        if not _matches_target(file_path, target_file, source_dirs, root):
            continue
        matched_files.append(file_path)
        fc = cov_map.files[file_path]
        for node_ids in fc.line_to_tests.values():
            for nid in node_ids:
                selected_counts[nid] = selected_counts.get(nid, 0) + 1

    selected = [
        {"nodeId": nid, "coveredLines": selected_counts[nid]}
        for nid in sorted(selected_counts, key=lambda n: (-selected_counts[n], n))
    ]
    return {
        "schema": "testless.ask-response/v1",
        "operation": spec.operation_id,
        "readOnly": True,
        "effects": list(spec.effects),
        "coverageJson": str(cov_path),
        "targetFile": target_file,
        "matchedFiles": matched_files,
        "limit": limit,
        "totalSelected": len(selected),
        "selectedTests": selected[:limit],
        "totalDead": len(dead),
        "deadTests": [d.model_dump(mode="json") for d in dead[:limit]],
    }


def _build_preview(
    spec: OperationSpec,
    root: Path,
    cov_path: Path | None,
    source_dirs: list[Path],
    out: str | Path | None,
) -> dict[str, Any]:
    out_path = _resolve_scoped_path(out, root, label="out") if out is not None else None
    argv = list(spec.cli_argv)
    for src in source_dirs:
        argv.extend(["-s", str(src)])
    if cov_path is not None and spec.operation_id == PLANFILES_PREVIEW_OPERATION:
        argv.extend(["--coverage-json", str(cov_path)])
    if out_path is not None:
        argv.extend(["--out", str(out_path)])
    return {
        "schema": "testless.ask-response/v1",
        "operation": spec.operation_id,
        "readOnly": spec.read_only,
        "dryRun": True,
        "executed": False,
        "written": False,
        "requiresConfirmation": spec.requires_confirmation,
        "writesOutput": spec.writes_output,
        "effects": list(spec.effects),
        "argv": argv,
        "out": str(out_path) if out_path else None,
        "sources": [str(s) for s in source_dirs],
        "coverageJson": str(cov_path) if cov_path else None,
    }


def ask(
    prompt: str,
    *,
    coverage_json: str | Path | None = None,
    sources: tuple[str | Path, ...] | list[str | Path] = (),
    target_file: str | None = None,
    min_overlap: float | None = None,
    limit: int = DEFAULT_LIMIT,
    out: str | Path | None = None,
    scope_root: str | Path | None = None,
) -> dict[str, Any]:
    """Execute a validated PL/EN query or return an inert preview for mutating commands."""
    spec = match_intent(prompt)
    root = _resolve_scope_root(scope_root)
    valid_limit = _validate_limit(limit)
    valid_sources = _validate_sources(sources, root)

    if spec.operation_id == DUPLICATES_OPERATION:
        valid_overlap = _validate_min_overlap(min_overlap)
        cov_path, cov_map = _load_validated_coverage(coverage_json, root, required=True)
        assert cov_path is not None
        return _run_duplicates(spec, root, cov_path, cov_map, valid_sources, valid_overlap, valid_limit)

    if spec.operation_id == SELECTION_OPERATION:
        cov_path, cov_map = _load_validated_coverage(coverage_json, root, required=True)
        assert cov_path is not None
        return _run_selection(spec, root, cov_path, cov_map, valid_sources, target_file, valid_limit)

    if spec.operation_id == MISSING_OPERATION:
        cov_path, cov_map = _load_validated_coverage(coverage_json, root, required=False)
        return _run_missing(spec, root, cov_path, cov_map, valid_sources, valid_limit)

    cov_path, _ = _load_validated_coverage(coverage_json, root, required=False)
    return _build_preview(spec, root, cov_path, valid_sources, out)
