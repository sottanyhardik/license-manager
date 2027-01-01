import pytest

from apps.core import materialized_views


# ---------------------------------------------------------------------------

_VIEW_SQL_WITH_TRANSACTION_TYPE = (
    materialized_views.LICENSE_BALANCE_VIEW,
    materialized_views.ITEM_BALANCE_VIEW,
)


@pytest.mark.parametrize("sql", _VIEW_SQL_WITH_TRANSACTION_TYPE)
def test_view_sql_never_compares_transaction_type_to_word_forms(sql):
    assert "'DEBIT'" not in sql
    assert "'CREDIT'" not in sql


@pytest.mark.parametrize("sql", _VIEW_SQL_WITH_TRANSACTION_TYPE)
def test_view_sql_uses_canonical_transaction_type_codes(sql):
    from apps.core.constants import CREDIT, DEBIT

    assert f"rd.transaction_type = '{DEBIT}'" in sql
    assert f"rd.transaction_type IN ('{DEBIT}', '{CREDIT}')" in sql


def test_canonical_codes_fit_the_transaction_type_column():
    """The codes the SQL filters on must be storable in the real column."""
    from apps.core.constants import CREDIT, DEBIT
    from apps.bill_of_entry.models import RowDetails

    field = RowDetails._meta.get_field("transaction_type")
    stored_codes = {choice[0] for choice in field.choices}

    assert {DEBIT, CREDIT} == stored_codes
    for code in (DEBIT, CREDIT):
        assert len(code) <= field.max_length
