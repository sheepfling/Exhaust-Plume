from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from pathlib import Path
import sys
import textwrap


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPO_ROOT / "src" / "exhaust_plume"
TEST_ROOT = REPO_ROOT / "tests" / "src"
OUTPUT_PATH = REPO_ROOT / "docs" / "whitepaper" / "source_index.md"


def _group(relative: Path) -> str:
    parts = relative.parts
    package = parts[0]
    name = relative.name
    if len(parts) == 1:
        return "package root"
    ####
    if package == "models":
        if len(parts) == 2 and name == "__init__.py":
            return "models package root"
        ####
        return f"models/{parts[1]}"
    ####
    if package == "validation":
        prefixes = (
            "moc_",
            "fpa_",
            "shock_train",
            "lane_",
            "measurement",
            "sensor",
        )
        prefix = next((value for value in prefixes if name.startswith(value)), "other")
        return f"validation/{prefix}"
    ####
    if package == "util":
        return f"util/{parts[1]}" if len(parts) > 1 else "util package root"
    ####
    return package
####


def _summary(path: Path) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    docstring = ast.get_docstring(tree)
    if not docstring:
        return "No module-level docstring."
    ####
    first_line = next((line.strip() for line in docstring.splitlines() if line.strip()), "")
    if len(first_line) > 150:
        first_line = first_line[:147].rstrip() + "..."
    ####
    return first_line
####


def _path_matched_test(relative: Path) -> Path | None:
    """Return an exact mirrored test-module path, without inferring coverage."""
    if relative.name == "__init__.py":
        return None
    ####
    candidate = TEST_ROOT / relative.parent / f"test_{relative.stem}.py"
    return candidate if candidate.is_file() else None
####


def _module_name(relative: Path) -> str:
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    ####
    return "exhaust_plume" + ("." + ".".join(parts) if parts else "")
####


def _test_imports(modules: list[Path]) -> dict[Path, set[Path]]:
    """Map tests to imported source modules, including explicit package re-exports."""
    module_paths = {
        _module_name(path.relative_to(SOURCE_ROOT)): path.relative_to(SOURCE_ROOT)
        for path in modules
    }
    package_exports: dict[tuple[str, str], set[str]] = defaultdict(set)
    for source in modules:
        relative = source.relative_to(SOURCE_ROOT)
        if relative.name != "__init__.py":
            continue
        ####
        package = _module_name(relative)
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            ####
            if node.level:
                package_parts = package.split(".")
                base = package_parts[: len(package_parts) - node.level + 1]
                if node.module:
                    base.extend(node.module.split("."))
                ####
                imported_module = ".".join(base)
            else:
                imported_module = node.module or package
            ####
            for alias in node.names:
                if alias.name == "*":
                    continue
                ####
                exported_name = alias.asname or alias.name
                package_exports[(package, exported_name)].add(imported_module)
                submodule = f"{imported_module}.{alias.name}"
                if submodule in module_paths:
                    package_exports[(package, exported_name)].add(submodule)
                ####
            ####
        ####
    ####

    test_imports: dict[Path, set[Path]] = defaultdict(set)
    for test in sorted((REPO_ROOT / "tests").rglob("test_*.py")):
        tree = ast.parse(test.read_text(encoding="utf-8"), filename=str(test))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    relative = module_paths.get(alias.name)
                    if relative is not None:
                        test_imports[relative].add(test)
                    ####
                ####
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_module = node.module
                relative = module_paths.get(imported_module)
                if relative is not None:
                    test_imports[relative].add(test)
                ####
                for alias in node.names:
                    submodule = f"{imported_module}.{alias.name}"
                    relative = module_paths.get(submodule)
                    if relative is not None:
                        test_imports[relative].add(test)
                    ####
                    for target_module in package_exports.get(
                        (imported_module, alias.name),
                        set(),
                    ):
                        relative = module_paths.get(target_module)
                        if relative is not None:
                            test_imports[relative].add(test)
                        ####
                    ####
                ####
            ####
        ####
    ####
    return test_imports
####


def render_source_index() -> str:
    modules = sorted(SOURCE_ROOT.rglob("*.py"))
    resources = sorted(
        path
        for path in SOURCE_ROOT.rglob("*")
        if path.is_file() and path.suffix in {".yaml", ".yml"}
    )
    grouped: dict[str, list[Path]] = defaultdict(list)
    for path in modules:
        grouped[_group(path.relative_to(SOURCE_ROOT))].append(path)
    ####
    test_imports = _test_imports(modules)

    lines = [
        "# Exhaust-Plume source module index",
        "",
        "Generated by `scripts/generate_whitepaper_source_index.py` from the",
        "current `src/exhaust_plume/` tree. Regenerate it with that script; its",
        "`--check` mode is part of the whitepaper integrity tests.",
        "",
        f"The index contains {len(modules)} Python modules and {len(resources)} packaged YAML",
        f"resource{'s' if len(resources) != 1 else ''}. Each summary is the first nonempty line",
        "of the module docstring (truncated to 150 characters when needed); absent docstrings",
        "are stated explicitly. This is a navigation aid, not a file-by-file",
        "semantic audit or a test-coverage claim. Path matches are exact mirrored",
        "filenames; import references come from static imports and explicit",
        "package re-exports. Neither proves that an assertion exercises a module.",
        "No match may mean dynamic or grouped use. Equations and evidence",
        "boundaries remain in the manuscript crosswalk and evidence register.",
        "",
        "## Python modules",
        "",
    ]
    for group in sorted(grouped, key=str.casefold):
        paths = grouped[group]
        lines.extend((f"### `{group}` ({len(paths)} modules)", ""))
        for path in paths:
            relative = path.relative_to(REPO_ROOT)
            target = "../../" + relative.as_posix()
            summary = _summary(path)
            summary_lines = textwrap.wrap(summary, width=104) or [summary]
            lines.append(f"- [`{path.name}`]({target})")
            lines.append(f"  Summary: {summary_lines[0]}")
            lines.extend(f"  {line}" for line in summary_lines[1:])
            test_path = _path_matched_test(path.relative_to(SOURCE_ROOT))
            if test_path is None:
                lines.append(
                    "  Path-matched test: none found (may be covered by grouped tests)."
                )
            else:
                test_relative = test_path.relative_to(REPO_ROOT)
                test_target = "../../" + test_relative.as_posix()
                lines.append(
                    f"  Path-matched test: [`{test_relative.as_posix()}`]({test_target})."
                )
            ####
            imported_by = sorted(
                test_imports.get(path.relative_to(SOURCE_ROOT), set()),
            )
            if imported_by:
                lines.append("  Static test-import references:")
                for test in imported_by:
                    test_relative = test.relative_to(REPO_ROOT)
                    test_target = "../../" + test_relative.as_posix()
                    lines.append(
                        f"  - [`{test_relative.as_posix()}`]({test_target})"
                    )
                ####
            else:
                lines.append(
                    "  Static test-import references: none found "
                    "(dynamic or grouped use may exist)."
                )
            ####
        ####
        lines.append("")
    ####

    lines.extend(("## Packaged resources", ""))
    if resources:
        for path in resources:
            relative = path.relative_to(REPO_ROOT)
            target = "../../" + relative.as_posix()
            lines.extend(
                (
                    f"- [`{path.name}`]({target})",
                    "  Kind: packaged YAML resource.",
                )
            )
        ####
    else:
        lines.append("No YAML resources are present.")
    ####
    lines.append("")
    return "\n".join(lines)
####


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if the checked-in source index is not up to date",
    )
    args = parser.parse_args()
    rendered = render_source_index()
    if args.check:
        if not OUTPUT_PATH.is_file() or OUTPUT_PATH.read_text(encoding="utf-8") != rendered:
            print(f"source index is stale: regenerate {OUTPUT_PATH.relative_to(REPO_ROOT)}", file=sys.stderr)
            return 1
        ####
        print(f"source index is current: {len(list(SOURCE_ROOT.rglob('*.py')))} modules")
        return 0
    ####
    OUTPUT_PATH.write_text(rendered, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT_PATH.relative_to(REPO_ROOT)} ({len(list(SOURCE_ROOT.rglob('*.py')))} modules)")
    return 0
####


if __name__ == "__main__":
    raise SystemExit(main())
####
