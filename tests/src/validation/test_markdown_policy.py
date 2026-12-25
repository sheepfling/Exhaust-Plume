"""Check the scope of the repository's Markdown CI policy."""

from scripts.check_rumdl import MARKDOWN_FILES, ROOT


def test_product_guides_are_in_markdown_policy() -> None:
  required = {
    'README.md',
    'docs/product_mvp.md',
    'docs/product_suite_master_plan_v1.md',
    'docs/product_suite_execution_roadmap_v1.md',
    'docs/visualization_evaluation_plan_v1.md',
  }
  assert required <= set(MARKDOWN_FILES)
  assert len(MARKDOWN_FILES) == len(set(MARKDOWN_FILES))
  assert all((ROOT / path).is_file() for path in MARKDOWN_FILES)
####
