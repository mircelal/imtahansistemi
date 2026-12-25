from app.services.system_brain import clean_note, parse_brain_reply


def test_parse_brain_reply_reads_answer_and_safe_notes():
    answer, notes = parse_brain_reply(
        '```json\n{"answer":"Son imtahan hazırdır.","remember":["Nəticə hesabatına baxır","şifrə 12345678","qısa"]}\n```'
    )
    assert answer == "Son imtahan hazırdır."
    assert notes == ["Nəticə hesabatına baxır"]


def test_clean_note_drops_secrets():
    assert clean_note("password is hidden") == ""
    assert clean_note("Skan səhifəsini tez-tez açır") == "Skan səhifəsini tez-tez açır"
    assert clean_note("4-cü sinif suallarına baxır") == "4-cü sinif suallarına baxır"
