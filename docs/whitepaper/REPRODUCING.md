# Reproducing the whitepaper artifacts

The figures and sensitivity tables are generated from repository code and
versioned fixture inputs. Their manifests record source and output hashes,
runtime package versions, platform, and the hash of the reference dependency
lock. This is reproducibility of artifact construction, not physical
validation.

## December 2026 integration

The checked-in figures are historical artifacts. On the unified branch the
conservative residual-history case stops because the solver did not accept
the expected update. Source hashes in the original figure manifest refer to
the earlier implementation. Preserve the recorded set by testing figure
generation with `python scripts/generate_whitepaper_figures.py --output-dir
build/whitepaper-check`. The sensitivity study regenerates separately.

## Reference environment

`requirements.in` pins the direct package versions used for the reviewed
artifact set and its workflow tests. `requirements.lock` pins the transitive
resolution with SHA-256 hashes for CPython 3.12.3 on Apple Silicon macOS. It is
a whitepaper-generation environment only; it does not narrow the package's
supported Python range or replace the CI matrix (Python 3.10--3.13). The lock
does not freeze macOS fonts or graphics libraries, so bit-for-bit rendering on
other operating systems is not claimed.

## Compile the manuscript PDF

From the repository root, compile the existing manuscript and bibliography to
an isolated output directory:

```sh
LATEX_BUILD_DIR="$(mktemp -d /tmp/exhaust-plume-latex.XXXXXX)"
latexmk -cd -pdf -interaction=nonstopmode -halt-on-error -file-line-error \
  -outdir="$LATEX_BUILD_DIR" -auxdir="$LATEX_BUILD_DIR" \
  docs/whitepaper/main.tex
```

The resulting file is `$LATEX_BUILD_DIR/main.pdf`. `-cd` makes the manuscript
directory the TeX working directory, so `references.bib` and the generated
figures resolve relative to `main.tex`; `latexmk` runs the required BibTeX and
LaTeX passes. Record `latexmk -v` and `pdflatex --version` with a review build.
Check the final log for unresolved references/citations and box warnings, then
inspect the rendered pages: a successful compile is not a layout review.

The Python lock above does not pin a TeX distribution or its packages, and
the manuscript date uses `\today`. Therefore this recipe does not promise
byte-identical PDFs across dates or TeX installations. A publication record
must additionally identify the reviewed source revision and the delivered
PDF's SHA-256; the current working-tree review copy is not such a release pin.

Create an isolated environment and verify the artifact workflows:

```sh
WHITEPAPER_VENV="$(mktemp -d /tmp/exhaust-plume-whitepaper.XXXXXX)"
uv venv --python 3.12.3 "$WHITEPAPER_VENV"
uv pip sync --require-hashes --python "$WHITEPAPER_VENV/bin/python" \
  docs/whitepaper/requirements.lock
MPLCONFIGDIR="$WHITEPAPER_VENV/matplotlib-cache" \
  "$WHITEPAPER_VENV/bin/python" -m pytest -q \
  tests/test_whitepaper_tex_integrity.py \
  tests/src/products/test_whitepaper_figure_workflow.py \
  tests/src/products/test_whitepaper_sensitivity_workflow.py
```

The manuscript-integrity tests check the architecture census and exhaustive
source index against the current package tree, repository paths cited by the
manuscript (including intentional globs), unique labels, resolved cross-
references, fully cited BibTeX keys, the evidence-register literature
crosswalk, included figure paths, generated figure-family coverage, and every
sensitivity PNG. They also verify each checked-in figure/sensitivity manifest's
source, input, and artifact SHA-256 records, so stale bundled outputs fail even
when an isolated temporary generation succeeds. These source-level guards do
not replace LaTeX compilation or visual inspection; alternative images within
a covered family may intentionally remain outside the manuscript and are
listed in the evidence register.

Regenerate the navigational source index after package files or module
docstrings change, then verify it with the integrity tests:

```sh
"$WHITEPAPER_VENV/bin/python" scripts/generate_whitepaper_source_index.py
"$WHITEPAPER_VENV/bin/python" scripts/generate_whitepaper_source_index.py --check
```

The index uses each module's first docstring line and explicitly marks any
missing module docstrings. The current source tree documents all 391 modules;
the integrity test checks freshness and guards against a missing summary.
This navigation aid does not imply a semantic audit or test coverage for
every listed module.

Regenerate the checked-in artifact bundles from the repository root with the
same environment:

```sh
"$WHITEPAPER_VENV/bin/python" scripts/generate_whitepaper_figures.py
"$WHITEPAPER_VENV/bin/python" scripts/generate_whitepaper_sensitivity.py
```

These commands update files under `docs/whitepaper/generated/`. The figure
workflow test checks all 19 figure paths and 60 numeric/image payload hashes;
the sensitivity workflow test checks all five studies and 13 payload hashes.
Both tests also check that the manifests refer to the checked-in lock and
report the installed PyYAML version. The figure workflow suite also checks
that every direct pin from `requirements.in` exists at the same version in the
lock and every resolved package has a SHA-256 hash.

The dependency lock can be refreshed from its direct inputs with:

```sh
uv pip compile docs/whitepaper/requirements.in \
  --python-version 3.12.3 \
  --python-platform aarch64-apple-darwin \
  --generate-hashes \
  --output-file docs/whitepaper/requirements.lock
```

Refreshing that lock changes the environment identity recorded by the
generators. Regenerate both artifact bundles and rerun the two workflow tests
before treating the manifests as current.
