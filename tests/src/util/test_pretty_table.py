from exhaust_plume.util.pretty_table import PrettyTable


def test_row_index_option_overrides_table_default() -> None:
  table = PrettyTable([{'value': 42}], show_row_index=True)
  assert '#' in table.get_string()
  assert '#' not in table.get_string(show_row_index=False)
  assert '#' in PrettyTable([{'value': 42}]).get_string(show_row_index=True)
####
