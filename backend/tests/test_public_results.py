"""İctimai nəticə lookup sxemləri — yalnız FIN."""

import pytest
from pydantic import ValidationError

from app.schemas.public_results import PublicResultLookupIn


def test_lookup_normalizes_fin():
    p = PublicResultLookupIn(fin_code="ab12cde")
    assert p.fin_code == "AB12CDE"
    assert p.student_number is None


def test_lookup_optional_student_number():
    p = PublicResultLookupIn(fin_code="AB12CDE", student_number="123456")
    assert p.student_number == "123456"


def test_lookup_blank_student_number_becomes_none():
    p = PublicResultLookupIn(fin_code="AB12CDE", student_number="   ")
    assert p.student_number is None


def test_lookup_rejects_bad_fin():
    with pytest.raises(ValidationError):
        PublicResultLookupIn(fin_code="SHORT")
