from services.validation_service import is_valid_email, validate_template_vars
from services.personalization_service import safe_render


def test_valid_and_invalid_emails():
    assert is_valid_email("priya@abctech.com") is True
    assert is_valid_email("abc") is False
    assert is_valid_email("test@test") is False
    assert is_valid_email("unknown@email") is False


def test_template_validation_flags_unknown_variable():
    errors = validate_template_vars("Dear {{ candidate_nam }}, {{ company_name }}", {"candidate_name", "company_name"})
    assert any("Unknown variable" in e for e in errors)


def test_render_template_uses_values():
    rendered = safe_render("Dear {{ hr_name }}, {{ company_name }}.", {"hr_name": "Priya Sharma", "company_name": "ABC Tech"})
    assert "Dear Priya Sharma" in rendered
    assert "ABC Tech" in rendered
