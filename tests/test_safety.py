import pytest

from app.services.sql_safety import UnsafeSQLError, validate_read_only


def test_adds_a_safe_limit():
    assert validate_read_only('SELECT * FROM "dataset_people"', 'dataset_people').endswith('LIMIT 200')


@pytest.mark.parametrize('sql', [
    'DELETE FROM "dataset_people"',
    'SELECT * FROM "dataset_people"; DROP TABLE "dataset_people"',
    'SELECT * FROM "dataset_people" -- no',
])
def test_rejects_unsafe_sql(sql):
    with pytest.raises(UnsafeSQLError):
        validate_read_only(sql, 'dataset_people')
