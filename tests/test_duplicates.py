from services.excel_service import normalize_hr_name


def test_duplicate_like_values_are_handled():
    first = normalize_hr_name("Ms. Priya Sharma")
    second = normalize_hr_name("PRIYA SHARMA")
    assert first == second
    assert first == "Priya Sharma"
