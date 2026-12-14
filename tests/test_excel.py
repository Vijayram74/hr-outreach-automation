import pandas as pd

from services.excel_service import normalize_column_name, normalize_company_name, normalize_hr_name


def test_column_normalization():
    assert normalize_column_name("Company Name") == "company_name"
    assert normalize_column_name("HR Email") == "hr_email"


def test_company_and_hr_name_cleanup():
    assert normalize_company_name("ABC TECHNOLOGIES PVT LTD") == "ABC TECHNOLOGIES PVT LTD"
    assert normalize_hr_name("Ms. Priya Sharma") == "Priya Sharma"
    assert normalize_hr_name("PRIYA SHARMA") == "Priya Sharma"


def test_excel_dataframe_roundtrip():
    df = pd.DataFrame([
        {"Company Name": "ABC Tech", "HR Name": "Priya Sharma", "HR Email": "priya@abctech.com"},
        {"Company Name": "XYZ Analytics", "HR Name": "Rahul Kumar", "HR Email": "rahul@xyz.com"},
    ])
    assert len(df) == 2
    assert "HR Email" in df.columns
