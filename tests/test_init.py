from datetime import UTC, datetime, timedelta

from pytest import mark

from timeir import get_year_data, holiday_occasion


def test_holiday() -> None:
    assert holiday_occasion(1403, 1, 1) == 'جشن نوروز/جشن سال نو'


def test_not_a_holiday() -> None:
    assert holiday_occasion(1403, 6, 21) is None


@mark.online
def test_get_year_data_online() -> None:
    # force updating the cache
    year_data = get_year_data(1405, expire_days=0)
    creation_date = datetime.fromisoformat(
        year_data['creation_date']
    ).astimezone(UTC)
    assert creation_date >= (datetime.now(UTC) - timedelta(days=1))
    assert holiday_occasion(1405, 1, 13) == 'جشن سیزده به در'
