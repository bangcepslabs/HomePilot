import pytest
from homepilot.db.database import database_capacity_state


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        (0, "UNKNOWN"),
        (1_073_741_823, "OK"),
        (1_073_741_824, "WARNING"),
        (2_147_483_647, "WARNING"),
        (2_147_483_648, "CRITICAL"),
    ],
)
def test_database_capacity_state_uses_db_plus_wal_thresholds(total: int, expected: str) -> None:
    assert database_capacity_state(total, 1_073_741_824, 2_147_483_648) == expected
