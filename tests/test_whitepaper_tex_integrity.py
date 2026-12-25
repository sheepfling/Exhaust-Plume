from __future__ import annotations

from collections import Counter
import hashlib
from pathlib import Path
import json
import re
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
WHITEPAPER_DIR = REPO_ROOT / "docs" / "whitepaper"
MAIN_TEX = WHITEPAPER_DIR / "main.tex"
SOURCE_ROOT = REPO_ROOT / "src" / "exhaust_plume"
ARCHITECTURE = WHITEPAPER_DIR / "system_architecture.md"


def _strip_tex_comments(source: str) -> str:
    cleaned: list[str] = []
    for line in source.splitlines(keepends=True):
        comment_at: int | None = None
        for index, character in enumerate(line):
            if character != "%":
                continue
            ####
            slash_count = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == "\\":
                slash_count += 1
                cursor -= 1
            ####
            if slash_count % 2 == 0:
                comment_at = index
                break
            ####
        ####
        if comment_at is None:
            cleaned.append(line)
        else:
            cleaned.append(line[:comment_at])
            if line.endswith("\n"):
                cleaned.append("\n")
            ####
        ####
    ####
    return "".join(cleaned)
####


def _command_arguments(source: str, command_pattern: str) -> list[str]:
    return re.findall(command_pattern, source)
####


def _included_image_paths(source: str) -> set[str]:
    image_pattern = r"(?<!\\)\\includegraphics(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}"
    return {path.strip() for path in _command_arguments(source, image_pattern)}
####


def _strip_outer_backticks(value: str) -> str:
    cleaned = value.strip()
    return cleaned[1:-1] if cleaned.startswith("`") and cleaned.endswith("`") else cleaned
####


def test_architecture_module_census_matches_current_package_tree() -> None:
    source_files = [
        path
        for path in SOURCE_ROOT.rglob("*")
        if path.is_file() and path.suffix in {".py", ".yaml", ".yml"}
    ]
    package_counts: Counter[str] = Counter()
    for path in source_files:
        relative = path.relative_to(SOURCE_ROOT)
        group = f"{relative.parts[0]}/" if len(relative.parts) > 1 else "Package root"
        package_counts[group] += 1
    ####

    architecture = ARCHITECTURE.read_text(encoding="utf-8")
    inventory = architecture.split(
        "## Source-tree module inventory", maxsplit=1
    )[1].split("## Interface rules", maxsplit=1)[0]
    package_table = inventory.split("The two largest model/evidence clusters", maxsplit=1)[0]
    documented_packages = {
        name.strip(): int(count)
        for name, count in re.findall(
            r"^\| `?([^`|]+)`? \| ([0-9]+) \| [^|]* \|$",
            package_table,
            re.MULTILINE,
        )
    }
    assert documented_packages == dict(package_counts)

    python_count = sum(path.suffix == ".py" for path in source_files)
    yaml_count = sum(path.suffix in {".yaml", ".yml"} for path in source_files)
    yaml_count_text = "one" if yaml_count == 1 else str(yaml_count)
    yaml_plural = "" if yaml_count == 1 else "s"
    assert re.search(
        rf"inventory contains {python_count} Python files and {yaml_count_text}\s+"
        rf"YAML resource{yaml_plural} "
        rf"\({len(source_files)} files total\)",
        inventory,
    )

    cluster_table = inventory.split(
        "The two largest model/evidence clusters", maxsplit=1
    )[1].split("The MOC implementation and validation support", maxsplit=1)[0]
    documented_clusters = {
        (cluster.strip(), _strip_outer_backticks(group)): int(count)
        for cluster, group, count in re.findall(
            r"^\| `([^`]+)` \| (.+) \| ([0-9]+) \|$",
            cluster_table,
            re.MULTILINE,
        )
    }
    actual_clusters: Counter[tuple[str, str]] = Counter()
    for path in (SOURCE_ROOT / "models").rglob("*.py"):
        relative = path.relative_to(SOURCE_ROOT / "models")
        group = relative.parts[0] + "/" if len(relative.parts) > 1 else "package `__init__.py`"
        actual_clusters[("models/", group)] += 1
    ####
    for path in (SOURCE_ROOT / "validation").glob("*.py"):
        name = path.name
        if name.startswith("moc_"):
            group = "moc_*.py"
        elif name.startswith("fpa_"):
            group = "fpa_*.py"
        elif name.startswith("shock_train"):
            group = "shock_train*.py"
        elif name.startswith("lane_"):
            group = "lane_*.py"
        elif name.startswith("measurement"):
            group = "measurement*.py"
        elif name.startswith("sensor"):
            group = "sensor*.py"
        else:
            group = "other files, including package initializer"
        ####
        actual_clusters[("validation/", group)] += 1
    ####
    assert documented_clusters == dict(actual_clusters)
####


def test_whitepaper_source_index_is_current() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "generate_whitepaper_source_index.py"),
            "--check",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    source_index = (REPO_ROOT / "docs" / "whitepaper" / "source_index.md").read_text(
        encoding="utf-8"
    )
    summary_lines = [
        line.removeprefix("  Summary: ").strip()
        for line in source_index.splitlines()
        if line.startswith("  Summary: ")
    ]
    assert summary_lines, "the source index contains no module summaries"
    assert all(summary_lines), "the source index contains an empty module summary"
    assert not any(
        summary.startswith(
            (
                "No module-level docstring.",
                "@author",
                "References:",
                "Equations from",
                "These functions",
            )
        )
        for summary in summary_lines
    ), "module summaries must describe module roles, not missing-docstring or metadata boilerplate"

    path_match_lines = [
        line
        for line in source_index.splitlines()
        if line.startswith("  Path-matched test:")
    ]
    assert len(path_match_lines) == len(summary_lines), (
        "every indexed Python module must state whether an exact path-matched "
        "test file exists"
    )
    test_targets = re.findall(
        r"^  Path-matched test: \[`[^`]+`\]\(([^)]+)\)\.$",
        source_index,
        re.MULTILINE,
    )
    linked_test_lines = sum(
        line.startswith("  Path-matched test: [`") for line in path_match_lines
    )
    assert len(test_targets) == linked_test_lines
    for target in test_targets:
        resolved_target = (WHITEPAPER_DIR / target).resolve()
        assert resolved_target.is_relative_to(REPO_ROOT)
        assert resolved_target.is_file(), f"missing path-matched test: {target}"
    ####

    import_reference_lines = [
        line
        for line in source_index.splitlines()
        if line.startswith("  Static test-import references:")
    ]
    assert len(import_reference_lines) == len(summary_lines), (
        "every indexed Python module must state whether tests import it "
        "directly or through an explicit package re-export"
    )
    import_targets = re.findall(
        r"^  - \[`[^`]+`\]\(([^)]+)\)$",
        source_index,
        re.MULTILINE,
    )
    for target in import_targets:
        resolved_target = (WHITEPAPER_DIR / target).resolve()
        assert resolved_target.is_relative_to(REPO_ROOT)
        assert resolved_target.is_file(), f"missing test-import reference: {target}"
    ####
    assert "Neither proves that an assertion exercises a module." in source_index
    reexported_module_entry = source_index.split(
        "- [`caustic_continuation.py`](../../src/exhaust_plume/models/moc/caustic_continuation.py)",
        maxsplit=1,
    )[1].split("\n- [`", maxsplit=1)[0]
    assert (
        "tests/src/models/moc/test_caustic_bridge.py" in reexported_module_entry
    ), "package re-exports must map to the importing test module"
####


def test_manuscript_repository_path_citations_resolve() -> None:
    source = _strip_tex_comments(MAIN_TEX.read_text(encoding="utf-8"))
    code_references = _command_arguments(
        source,
        r"(?<!\\)\\code\s*\{([^{}]+)\}",
    )
    repository_prefixes = (
        "src/",
        "tests/",
        "fixtures/",
        "scripts/",
        "docs/",
        "output/",
    )
    unresolved: list[str] = []
    for reference in code_references:
        value = reference.strip()
        if not value.startswith(repository_prefixes):
            continue
        ####
        path_value = value.split("::", maxsplit=1)[0]
        if any(character in path_value for character in "*?["):
            exists = any(REPO_ROOT.glob(path_value))
        else:
            exists = (REPO_ROOT / path_value).exists()
        ####
        if not exists:
            unresolved.append(value)
        ####
    ####
    assert not unresolved, f"repository paths cited in main.tex do not resolve: {unresolved}"
####


def test_whitepaper_tex_labels_citations_and_figures_resolve() -> None:
    source = _strip_tex_comments(MAIN_TEX.read_text(encoding="utf-8"))

    labels = _command_arguments(
        source,
        r"(?<!\\)\\label\s*\{([^{}]+)\}",
    )
    label_counts = Counter(labels)
    duplicate_labels = sorted(label for label, count in label_counts.items() if count > 1)
    assert labels, "main.tex contains no labels"
    assert not duplicate_labels, f"duplicate labels: {duplicate_labels}"

    reference_pattern = (
        r"(?<!\\)\\(?:ref|eqref|autoref|pageref|nameref|vref|Vref|"
        r"cref|Cref|crefrange|Crefrange)\*?\s*\{([^{}]+)\}"
    )
    referenced_labels = {
        target.strip()
        for group in _command_arguments(source, reference_pattern)
        for target in group.split(",")
    }
    missing_labels = sorted(referenced_labels - set(labels))
    assert not missing_labels, f"references without labels: {missing_labels}"

    bibliography_names = _command_arguments(
        source,
        r"(?<!\\)\\bibliography\s*\{([^{}]+)\}",
    )
    assert bibliography_names, "main.tex declares no bibliography"
    bibliography_paths = [
        WHITEPAPER_DIR / f"{name.strip()}.bib"
        for group in bibliography_names
        for name in group.split(",")
    ]
    missing_bibliographies = [str(path) for path in bibliography_paths if not path.is_file()]
    assert not missing_bibliographies, f"missing bibliography files: {missing_bibliographies}"

    citation_pattern = (
        r"(?<!\\)\\(?:cite|citep|citet|citeauthor|citeyear|nocite)\*?"
        r"\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]+)\}"
    )
    cited_keys = {
        key.strip()
        for group in _command_arguments(source, citation_pattern)
        for key in group.split(",")
    }
    bibliography_source = "\n".join(
        path.read_text(encoding="utf-8") for path in bibliography_paths
    )
    bibtex_key_pattern = r"(?mi)^\s*@(?!(?:comment|string|preamble)\b)\w+\s*\{\s*([^,\s]+)\s*,"
    bibliography_key_list = re.findall(bibtex_key_pattern, bibliography_source)
    bibliography_key_counts = Counter(bibliography_key_list)
    duplicate_keys = sorted(
        key for key, count in bibliography_key_counts.items() if count > 1
    )
    assert not duplicate_keys, f"duplicate bibliography keys: {duplicate_keys}"
    bibliography_keys = set(bibliography_key_list)
    missing_keys = sorted(cited_keys - bibliography_keys)
    assert not missing_keys, f"citations without bibliography entries: {missing_keys}"
    uncited_keys = sorted(bibliography_keys - cited_keys)
    assert not uncited_keys, f"bibliography entries not cited in main.tex: {uncited_keys}"

    evidence_register = (WHITEPAPER_DIR / "evidence_register.md").read_text(
        encoding="utf-8",
    )
    crosswalk = evidence_register.split("## WP-08 literature crosswalk", maxsplit=1)[1]
    crosswalk = crosswalk.split("## WP-01 outcome", maxsplit=1)[0]
    crosswalk_keys = Counter(
        key
        for line in crosswalk.splitlines()
        if line.startswith("|")
        for key in re.findall(r"`([^`]+)`", line.split("|", maxsplit=2)[1])
    )
    missing_crosswalk_keys = sorted(bibliography_keys - crosswalk_keys.keys())
    duplicate_crosswalk_keys = sorted(
        key for key, count in crosswalk_keys.items() if count > 1
    )
    assert not missing_crosswalk_keys, (
        f"bibliography keys missing from the literature crosswalk: {missing_crosswalk_keys}"
    )
    assert not duplicate_crosswalk_keys, (
        f"bibliography keys mapped more than once: {duplicate_crosswalk_keys}"
    )

    image_names = _included_image_paths(source)
    assert image_names, "main.tex includes no figures"
    missing_images: list[str] = []
    supported_suffixes = (".pdf", ".png", ".jpg", ".jpeg")
    for image_name in image_names:
        image_path = WHITEPAPER_DIR / image_name.strip()
        candidates = (
            [image_path]
            if image_path.suffix
            else [image_path.with_suffix(suffix) for suffix in supported_suffixes]
        )
        if not any(candidate.is_file() for candidate in candidates):
            missing_images.append(image_name.strip())
        ####
    ####
    assert not missing_images, f"missing included figures: {missing_images}"
####


def test_manuscript_covers_generated_figure_families() -> None:
    source = _strip_tex_comments(MAIN_TEX.read_text(encoding="utf-8"))
    included_images = _included_image_paths(source)
    figure_manifest_path = WHITEPAPER_DIR / "generated" / "figure_manifest.json"
    figure_manifest = json.loads(figure_manifest_path.read_text(encoding="utf-8"))

    core_image_paths: set[str] = set()
    uncovered_figure_ids: list[str] = []
    for figure in figure_manifest["figures"]:
        figure_images = {
            artifact["path"].removeprefix("docs/whitepaper/")
            for artifact in figure["artifacts"]
            if artifact["media_type"] == "image/png"
        }
        core_image_paths.update(figure_images)
        if not figure_images.intersection(included_images):
            uncovered_figure_ids.append(figure["figure_id"])
        ####
    ####
    assert not uncovered_figure_ids, (
        f"generated figure families absent from main.tex: {sorted(uncovered_figure_ids)}"
    )

    sensitivity_manifest_path = (
        WHITEPAPER_DIR / "generated" / "sensitivity" / "sensitivity_manifest.json"
    )
    sensitivity_manifest = json.loads(
        sensitivity_manifest_path.read_text(encoding="utf-8"),
    )
    sensitivity_image_paths = {
        artifact["path"].removeprefix("docs/whitepaper/")
        for artifact in sensitivity_manifest["artifacts"]
        if artifact["path"].endswith(".png")
    }
    missing_sensitivity_images = sorted(sensitivity_image_paths - included_images)
    assert not missing_sensitivity_images, (
        f"sensitivity figures absent from main.tex: {missing_sensitivity_images}"
    )

    unmanifested_images = sorted(included_images - core_image_paths - sensitivity_image_paths)
    assert not unmanifested_images, (
        f"main.tex includes images absent from the whitepaper manifests: {unmanifested_images}"
    )
####


def test_checked_in_artifact_manifests_match_source_and_payload_hashes() -> None:
    figure_manifest = json.loads(
        (WHITEPAPER_DIR / "generated" / "figure_manifest.json").read_text(
            encoding="utf-8",
        ),
    )
    sensitivity_manifest = json.loads(
        (
            WHITEPAPER_DIR
            / "generated"
            / "sensitivity"
            / "sensitivity_manifest.json"
        ).read_text(encoding="utf-8"),
    )

    records = list(figure_manifest["source_files"])
    for figure in figure_manifest["figures"]:
        for key in ("input_files", "implementation_sources", "artifacts"):
            records.extend(figure[key])
        ####
    ####
    for key in ("inputs", "implementation_sources", "artifacts"):
        records.extend(sensitivity_manifest[key])
    ####

    for record in records:
        path = Path(record["path"])
        if not path.is_absolute():
            path = REPO_ROOT / path
        ####
        assert path.is_file(), f"manifest path is missing: {record['path']}"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == record["sha256"], (
            f"stale manifest SHA-256 for {record['path']}: "
            f"expected {record['sha256']}, got {digest}"
        )
    ####
####


def test_tex_comment_stripping_respects_escaped_percent() -> None:
    source = "\\url{https://example.test/a\\%b} % \\label{commented}\n"
    cleaned = _strip_tex_comments(source)

    assert r"\%b" in cleaned
    assert r"\label{commented}" not in cleaned
####
