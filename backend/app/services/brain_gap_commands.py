"""Ümumi beyin: qalan açıq yazılar — təsdiqdən sonra mövcud API-yə yazılır."""

from __future__ import annotations

import json
import re
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AiBrainAsset,
    AiBrainBook,
    AiBrainMaterial,
    AiBrainSample,
    AiBrainSet,
    AiBrainSetItem,
    AiBrainSource,
    AiBrainTest,
    AiBrainTestQuestion,
    AiBrainTopic,
    AnswerKey,
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetTemplate,
    Area,
    BankQuestion,
    BankSubject,
    BonusReward,
    BonusRule,
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    Certificate,
    CertificateProgram,
    ContentPost,
    ContentPostComment,
    Course,
    CourseExamListing,
    CourseOperator,
    EssayOperatorPermission,
    EssayTaskAssignment,
    Exam,
    ExamAttempt,
    ExamSaleApplication,
    ExamScoringProfile,
    ExamSession,
    ExamTicket,
    ExamTopicPack,
    ExamType,
    ExamVenue,
    MarkerProfile,
    PaymentIntent,
    Question,
    Region,
    ScanResult,
    ScanSession,
    ScoringFormulaPreset,
    Student,
    SystemBrainMessage,
    StudentBonusAward,
    StudentDevice,
    StudentNotification,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.services.brain_exam_time_command import _parse_baku
from app.services.brain_left_commands import _pick_exam
from app.services.brain_more_commands import _pick_hits
from app.services.brain_remain_commands import _detail, _stop
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _courses, _done, _last, _need_course, _yes
from app.services.brain_third_commands import _req
from app.services.datetime_utils import as_utc_naive
from app.services.voice_brain_tools import BrainActionResult, norm_az

_PREFIX = "gap:"
# key, all regexes, needs, value kind, ask
_SPECS: list[tuple[str, tuple[str, ...], str, str, str]] = [
    ("me_name", (r"\boz\b", r"\bad", r"deyis"), "", "text", "Yeni adınızı yazın."),
    ("me_email", (r"\boz\b", r"e\s*poct|email", r"deyis"), "", "text", "Yeni e-poçtu yazın."),
    ("me_phone", (r"\boz\b", r"telefon", r"deyis"), "", "text", "Yeni telefonu yazın."),
    ("me_delete", (r"\boz\b", r"hesab", r"sil"), "", "none", ""),
    ("news_body", (r"xeber|elan", r"\bmetn", r"deyis"), "post", "text", "Xəbərin mətnini yazın."),
    ("news_summary", (r"xeber|elan", r"qisa", r"deyis"), "post", "text", "Qısa mətni yazın."),
    ("news_kind", (r"xeber|elan", r"\bnov", r"deyis"), "post", "text", "Növü yazın: blog, elan və ya reklam."),
    ("news_badge", (r"xeber|elan", r"nisan", r"deyis"), "post", "text", "Nişanı yazın."),
    ("news_sort", (r"xeber|elan", r"sira", r"deyis"), "post", "int", "Sıra nömrəsini yazın."),
    ("news_pin", (r"xeber|elan", r"berkit", r"deyis|et"), "post", "bool", "Bərkidilsin? Bəli və ya xeyr."),
    ("news_cta", (r"xeber|elan", r"duyme", r"deyis"), "post", "text", "Düymə yazısını yazın."),
    ("news_link", (r"xeber|elan", r"\blink", r"deyis"), "post", "text", "Linki yazın."),
    ("news_unpub", (r"xeber|elan", r"yayimdan\s*cixar|yayimi\s*bagla"), "post", "none", ""),
    ("news_push", (r"xeber|elan", r"yayimla", r"bildiris"), "post", "bool", "Bildiriş göndərilsin? Bəli və ya xeyr."),
    ("eq_answer", (r"imtahan", r"sual", r"duzgun\s*cavab", r"deyis|yaz"), "exam,qnum", "text", "Düzgün cavabı yazın."),
    ("eq_options", (r"imtahan", r"sual", r"variant", r"deyis"), "exam,qnum", "text", "Variantları A=..., B=... kimi yazın."),
    ("eq_points", (r"imtahan", r"sual", r"\bbal", r"deyis"), "exam,qnum", "float", "Balı yazın."),
    ("eq_subject", (r"imtahan", r"sual", r"fenn", r"deyis"), "exam,qnum", "text", "Fənn adını yazın."),
    ("eq_diff", (r"imtahan", r"sual", r"cetinlik", r"deyis"), "exam,qnum", "text", "Çətinlik: asan, orta və ya çətin."),
    ("eq_expl", (r"imtahan", r"sual", r"izah", r"deyis"), "exam,qnum", "text", "İzahı yazın."),
    ("eq_type", (r"imtahan", r"sual", r"\bnov", r"deyis"), "exam,qnum", "text", "Növ: mcq, tf, grid_in və ya essay."),
    ("eq_order", (r"imtahan", r"sual", r"sira", r"deyis"), "exam,qnum", "int", "Yeni sıra nömrəsini yazın."),
    ("bq_answer", (r"bank", r"sual", r"duzgun\s*cavab", r"deyis|yaz"), "bankq", "text", "Düzgün cavabı yazın."),
    ("bq_options", (r"bank", r"sual", r"variant", r"deyis"), "bankq", "text", "Variantları A=..., B=... kimi yazın."),
    ("bq_points", (r"bank", r"sual", r"\bbal", r"deyis"), "bankq", "float", "Balı yazın."),
    ("bq_subject", (r"bank", r"sual", r"fenn", r"deyis"), "bankq", "text", "Fənn adını yazın."),
    ("bq_diff", (r"bank", r"sual", r"cetinlik", r"deyis"), "bankq", "text", "Çətinlik: asan, orta və ya çətin."),
    ("bq_expl", (r"bank", r"sual", r"izah", r"deyis"), "bankq", "text", "İzahı yazın."),
    ("bq_type", (r"bank", r"sual", r"\bnov", r"deyis"), "bankq", "text", "Növ: mcq, tf, grid_in və ya essay."),
    ("tq_answer", (r"test", r"sual", r"cavab", r"deyis"), "test,testq", "text", "Cavabı yazın."),
    ("tq_expl", (r"test", r"sual", r"izah", r"deyis"), "test,testq", "text", "İzahı yazın."),
    ("tq_status", (r"test", r"sual", r"status", r"deyis"), "test,testq", "text", "Status: draft, approved və ya rejected."),
    ("tq_topic", (r"test", r"sual", r"movzu", r"deyis"), "test,testq", "int", "Mövzu nömrəsini yazın."),
    ("si_answer", (r"dest", r"sual", r"cavab", r"deyis"), "set,setitem", "text", "Cavabı yazın."),
    ("si_expl", (r"dest", r"sual", r"izah", r"deyis"), "set,setitem", "text", "İzahı yazın."),
    ("si_status", (r"dest", r"sual", r"status", r"deyis"), "set,setitem", "text", "Status: draft, approved və ya rejected."),
    ("si_choices", (r"dest", r"sual", r"variant", r"deyis"), "set,setitem", "text", "Variantları A=..., B=... kimi yazın."),
    ("si_passage", (r"dest", r"sual", r"oxu", r"deyis"), "set,setitem", "text", "Oxu mətnini yazın."),
    ("mat_grade", (r"material", r"sinif", r"deyis"), "material", "int", "Sinifi yazın."),
    ("mat_subject", (r"material", r"fenn", r"deyis"), "material", "text", "Fənn adını yazın."),
    ("mat_date", (r"material", r"tarix", r"deyis"), "material", "text", "Tarixi yazın."),
    ("mat_notes", (r"material", r"qeyd", r"deyis"), "material", "text", "Qeydi yazın."),
    ("top_grade", (r"movzu", r"sinif", r"deyis", r"ai|beyni"), "topic", "int", "Sinifi yazın."),
    ("top_subject", (r"movzu", r"fenn", r"deyis", r"ai|beyni"), "topic", "text", "Fənn adını yazın."),
    ("top_sub", (r"movzu", r"alt\s*movzu", r"deyis"), "topic", "text", "Alt mövzunu yazın."),
    ("top_sort", (r"movzu", r"sira", r"deyis", r"ai|beyni"), "topic", "int", "Sıra nömrəsini yazın."),
    ("book_sector", (r"dersli", r"bolme", r"deyis"), "book", "text", "Bölmə: az və ya ru."),
    ("book_subject", (r"dersli", r"fenn", r"deyis"), "book", "text", "Fənn kodunu yazın."),
    ("book_grade", (r"dersli", r"sinif", r"deyis"), "book", "int", "Sinifi yazın."),
    ("test_fmt", (r"test", r"format", r"deyis"), "test", "text", "Formatı yazın."),
    ("test_subjects", (r"test", r"fenn", r"deyis"), "test", "text", "Fənnləri vergüllə yazın."),
    ("smp_fmt", (r"numune", r"format", r"deyis"), "sample", "text", "Formatı yazın."),
    ("smp_sector", (r"numune", r"bolme", r"deyis"), "sample", "text", "Bölmə: az və ya ru."),
    ("smp_grade", (r"numune", r"sinif", r"deyis"), "sample", "int", "Sinifi yazın."),
    ("smp_subjects", (r"numune", r"fenn", r"deyis"), "sample", "text", "Fənnləri vergüllə yazın."),
    ("set_pdf", (r"dest", r"pdf"), "set", "text", "Növ: student, teacher və ya key. Yalnız təsdiqlənənlər üçün təsdiq yazın."),
    ("brain_pdf", (r"ai\s*beyni", r"kitabca", r"pdf"), "", "none", ""),
    ("brain_docx", (r"ai\s*beyni", r"kitabca", r"docx|word"), "", "none", ""),
    ("online_essay", (r"onlayn", r"esse", r"bal"), "attempt", "float", "Balı yazın."),
    ("csv_grade", (r"csv", r"coxvariant|mcq", r"qiymet|yoxla"), "exam", "text", "CSV mətnini yazın. Cavab açarı ayrıca soruşulacaq."),
    ("tix_order", (r"bilet", r"sifaris", r"yarat|ver"), "ticket", "text", "Alıcının adı və e-poçtunu yazın."),
    ("tix_person", (r"yerinde", r"sifaris|sat"), "ticket", "text", "FİN kodunu yazın."),
    ("marker_read", (r"marker", r"bildiris", r"oxu"), "", "none", ""),
    ("bonus_claim", (r"bonus", r"teleb"), "award", "none", ""),
    ("feed_like", (r"lent|xeber", r"beyen"), "post", "none", ""),
    ("feed_comment", (r"lent|xeber", r"serh", r"yaz|elave"), "post", "text", "Şərhi yazın."),
    ("feed_cdel", (r"serh", r"sil"), "comment", "none", ""),
    ("stu_profile", (r"kabinet", r"profil", r"deyis"), "", "text", "Sahə və dəyəri yazın: telefon, məktəb, sinif, dil, bio."),
    ("stu_prefs", (r"bildiris", r"ayar", r"deyis"), "", "text", "Açarı yazın: results, news, promos, broadcast, tickets. Sonra bəli/xeyr."),
    ("stu_nread", (r"bildiris", r"oxunmus"), "", "none", ""),
    ("stu_nread1", (r"bildiris", r"oxundu"), "note", "none", ""),
    ("q_chat", (r"sual", r"ai\s*sohbet|sohbet"), "exam,qnum", "text", "Sualı yazın."),
    ("self_check", (r"ozunu\s*yoxla|yoxlama", r"cavab"), "exam", "text", "Variant və cavabları yazın. Məsələn: A 1C 2B."),
    ("online_enroll", (r"onlayn", r"yazil"), "exam", "none", ""),
    ("online_start", (r"onlayn", r"basla"), "exam", "none", ""),
    ("online_save", (r"onlayn", r"cavab", r"yaz|saxla"), "attempt", "text", "Cavabları 1C 2B kimi yazın."),
    ("online_submit", (r"onlayn", r"teslim"), "attempt", "none", ""),
    ("online_beat", (r"heartbeat|nezaret", r"hadise"), "attempt", "text", "Hadisə adını yazın."),
    ("stu_number", (r"sagird", r"nomre", r"deyis"), "student", "text", "Yeni iş nömrəsini yazın."),
    ("stu_fin", (r"sagird", r"\bfin", r"deyis"), "student", "text", "Yeni FİN-i yazın."),
    ("stu_phone", (r"sagird", r"telefon", r"deyis"), "student", "text", "Telefonu yazın."),
    ("stu_email", (r"sagird", r"e\s*poct|email", r"deyis"), "student", "text", "E-poçtu yazın."),
    ("stu_school", (r"sagird", r"mekteb", r"deyis"), "student", "text", "Məktəbi yazın."),
    ("stu_grade", (r"sagird", r"sinif", r"deyis"), "student", "int", "Sinifi yazın."),
    ("stu_lang", (r"sagird", r"\bdil", r"deyis"), "student", "text", "Dil: az və ya rus."),
    ("stu_foreign", (r"sagird", r"xarici", r"deyis"), "student", "text", "Xarici dil: ingilis, alman, fransiz və ya rus."),
    ("stu_bio", (r"sagird", r"\bbio", r"deyis"), "student", "text", "Bio yazın."),
    ("stu_region", (r"sagird", r"bolge", r"deyis"), "student", "int", "Bölgə nömrəsini yazın."),
    ("stu_area", (r"sagird", r"erazi", r"deyis"), "student", "int", "Ərazi nömrəsini yazın."),
    ("stu_move", (r"sagird", r"kurs", r"kecir|deyis"), "student,course", "none", ""),
    ("ex_neg", (r"imtahan", r"menfi", r"deyis|ac|bagla"), "exam", "bool", "Mənfi bal açılsın? Bəli və ya xeyr."),
    ("ex_start", (r"imtahan", r"baslama|baslangic", r"vaxt", r"deyis"), "exam", "time", "Vaxtı 15.01.2028 10:00 kimi yazın."),
    ("ex_end", (r"imtahan", r"bitme", r"deyis"), "exam", "time", "Bitmə vaxtını yazın."),
    ("ex_delivery", (r"imtahan", r"kecirilme|catdirilma", r"deyis"), "exam", "text", "Rejim: in_person, online və ya hybrid."),
    ("ex_content", (r"imtahan", r"mezmun", r"deyis"), "exam", "text", "Məzmun: questions və ya answer_key_only."),
    ("ex_shufopt", (r"imtahan", r"variant", r"qarisdir"), "exam", "bool", "Variantlar qarışdırılsın?"),
    ("ex_nav", (r"imtahan", r"navigasiya", r"deyis"), "exam", "text", "Naviqasiya: free və ya no_back."),
    ("ex_results", (r"imtahan", r"netice\s*siyaset", r"deyis"), "exam", "text", "Siyasət: immediate, after_close və ya manual."),
    ("ex_pool", (r"imtahan", r"hovuz", r"deyis"), "exam", "int", "Sual hovuzu sayını yazın."),
    ("ex_timing", (r"imtahan", r"vaxt\s*rejim", r"deyis"), "exam", "text", "Vaxt rejimi: sync və ya flexible."),
    ("ex_cat", (r"imtahan", r"kateqoriya", r"deyis"), "exam", "text", "Kateqoriyanı yazın."),
    ("ex_preset", (r"imtahan", r"kart\s*sablon", r"deyis"), "exam", "int", "Şablon nömrəsini yazın."),
    ("ex_stock", (r"imtahan", r"stok\s*kart", r"deyis"), "exam", "int", "Stok nömrəsini yazın."),
    ("ex_capacity", (r"imtahan", r"tutum", r"deyis"), "exam", "text", "Tutumu 5:az=30 kimi yazın."),
    ("ex_pubat", (r"imtahan", r"netice", r"yayim\s*vaxt", r"deyis"), "exam", "time", "Yayım vaxtını yazın."),
    ("ex_region", (r"imtahan", r"bolge", r"deyis"), "exam", "int", "Bölgə nömrəsini yazın."),
    ("ex_area", (r"imtahan", r"erazi", r"deyis"), "exam", "int", "Ərazi nömrəsini yazın."),
    ("ex_venueid", (r"imtahan", r"kataloq\s*mekan|mekan\s*nomre", r"deyis"), "exam", "int", "Məkan nömrəsini yazın."),
    ("ex_price", (r"imtahan", r"siyahi\s*qiymet", r"deyis"), "exam", "float", "Siyahı qiymətini yazın."),
    ("ex_currency", (r"imtahan", r"valyuta", r"deyis"), "exam", "text", "Valyutanı yazın."),
    ("ex_policy", (r"imtahan", r"qiymetlendirme\s*siyaset", r"deyis"), "exam", "text", "Siyasəti JSON kimi yazın."),
    ("ex_subjord", (r"imtahan", r"fenn\s*sira", r"deyis"), "exam", "text", "Fənn kodlarını vergüllə yazın."),
    ("ex_kinds", (r"imtahan", r"sual\s*tip|araliq", r"deyis"), "exam", "text", "Aralıqları JSON kimi yazın."),
    ("se_end", (r"sessiya", r"bitme", r"deyis"), "session", "time", "Bitmə vaxtını yazın."),
    ("se_region", (r"sessiya", r"bolge", r"deyis"), "session", "int", "Bölgə nömrəsini yazın."),
    ("se_area", (r"sessiya", r"erazi", r"deyis"), "session", "int", "Ərazi nömrəsini yazın."),
    ("se_venue", (r"sessiya", r"kataloq\s*mekan", r"deyis"), "session", "int", "Məkan nömrəsini yazın."),
    ("se_cat", (r"sessiya", r"kateqoriya", r"deyis"), "session", "text", "Kateqoriyanı yazın."),
    ("se_mode", (r"sessiya", r"rejim", r"deyis"), "session", "text", "Rejim: in_person, online və ya hybrid."),
    ("se_price", (r"sessiya", r"qiymet", r"deyis"), "session", "float", "Qiyməti yazın."),
    ("se_cap", (r"sessiya", r"tutum", r"deyis"), "session", "text", "Tutumu yazın."),
    ("se_prop", (r"sessiya", r"vaxt", r"yay"), "session", "none", ""),
    ("se_scan", (r"sessiya", r"kurs", r"skan\s*qiymet", r"deyis"), "session,course", "float", "Skan qiymətini yazın."),
    ("co_own", (r"kurs", r"oz\s*imtahan", r"icaze"), "course", "bool", "Öz imtahan icazəsi açılsın?"),
    ("co_check", (r"kurs", r"cavab\s*yoxla", r"icaze"), "course", "bool", "Cavab yoxlama icazəsi açılsın?"),
    ("co_design", (r"kurs", r"kart\s*dizayn", r"icaze"), "course", "bool", "Kart dizayn icazəsi açılsın?"),
    ("co_scan", (r"kurs", r"skan\s*qiymet", r"deyis"), "course", "int", "Skan qiymətini qəpiklə yazın."),
    ("bo_desc", (r"bonus", r"tesvir", r"deyis"), "reward", "text", "Təsviri yazın."),
    ("bo_type", (r"bonus", r"\bnov", r"deyis"), "reward", "text", "Növ: certificate, free_ticket, free_book, free_pdf, privilege, other."),
    ("bo_stock", (r"bonus", r"stok", r"deyis"), "reward", "int", "Stok limitini yazın."),
    ("bo_course", (r"bonus", r"kurs", r"deyis"), "reward,course", "none", ""),
    ("br_cond", (r"bonus\s*qayda|qayda", r"sert", r"deyis"), "rule", "text", "Şərti JSON kimi yazın."),
    ("br_reward", (r"bonus\s*qayda|qayda", r"mukafat", r"deyis"), "rule", "int", "Mükafat nömrəsini yazın."),
    ("br_active", (r"bonus\s*qayda|qayda", r"aktiv", r"deyis"), "rule", "bool", "Qayda aktiv olsun?"),
    ("br_course", (r"bonus\s*qayda|qayda", r"kurs", r"deyis"), "rule,course", "none", ""),
    ("cp_rule", (r"sertifikat", r"qayda", r"deyis"), "program", "text", "Qayda növünü yazın."),
    ("cp_body", (r"sertifikat", r"\bmetn", r"deyis"), "program", "text", "Mətni yazın."),
    ("cp_sign", (r"sertifikat", r"imza", r"deyis"), "program", "text", "İmza adını yazın."),
    ("cp_title", (r"sertifikat", r"basliq", r"deyis"), "program", "text", "Başlıq yazın."),
    ("cp_sub", (r"sertifikat", r"alt\s*yazi", r"deyis"), "program", "text", "Alt yazını yazın."),
    ("cp_fields", (r"sertifikat", r"sahe", r"deyis"), "program", "text", "Sahələri vergüllə yazın."),
    ("cp_course", (r"sertifikat", r"kurs", r"deyis"), "program,course", "none", ""),
    ("cp_active", (r"sertifikat", r"aktiv", r"deyis"), "program", "bool", "Proqram aktiv olsun?"),
    ("pk_text", (r"movzu\s*paket", r"\bmetn", r"deyis"), "pack", "text", "Mətni yazın."),
    ("pk_sub", (r"movzu\s*paket", r"alt\s*basliq", r"deyis"), "pack", "text", "Alt başlığı yazın."),
    ("pk_grade", (r"movzu\s*paket", r"sinif", r"deyis"), "pack", "int", "Sinifi yazın."),
    ("pk_date", (r"movzu\s*paket", r"tarix", r"deyis"), "pack", "text", "Tarix yazısını yazın."),
    ("pk_session", (r"movzu\s*paket", r"sessiya", r"deyis"), "pack,session", "none", ""),
    ("pk_theme", (r"movzu\s*paket", r"dizayn", r"deyis"), "pack", "text", "Dizayn adını yazın."),
    ("pk_targets", (r"movzu\s*paket", r"hedef", r"deyis"), "pack", "text", "Kurs nömrələrini vergüllə yazın."),
    ("pk_pub", (r"movzu\s*paket", r"yayim", r"deyis|et"), "pack", "bool", "Kurslara yayımlansın?"),
    ("pk_poster", (r"kurs", r"afisa", r"dizayn", r"deyis"), "pack,course", "text", "Poster mövzusunu yazın."),
    ("ty_desc", (r"imtahan\s*nov", r"tesvir", r"deyis"), "etype", "text", "Təsviri yazın."),
    ("ty_code", (r"imtahan\s*nov", r"\bkod", r"deyis"), "etype", "text", "Kodu yazın."),
    ("ty_sort", (r"imtahan\s*nov", r"sira", r"deyis"), "etype", "int", "Sıranı yazın."),
    ("ty_profile", (r"imtahan\s*nov", r"default\s*profil|standart\s*profil", r"deyis"), "etype", "int", "Profil nömrəsini yazın."),
    ("pk_progress", (r"movzu", r"irelileyis", r"yaz"), "pack", "text", "İşarələnən açarları vergüllə yazın."),
    ("view_token", (r"kitabca", r"baxis"), "entitlement", "none", ""),
    ("sheet_audit", (r"cavab\s*kart", r"yoxla"), "exam", "none", ""),
    ("sheet_prev", (r"cavab\s*kart", r"onizleme"), "exam", "int", "Səhifə nömrəsini yazın. Boşdursa 0."),
    ("sheet_ppdf", (r"cavab\s*kart", r"pdf\s*onizleme"), "exam", "none", ""),
    ("stock_pdf", (r"stok", r"pdf"), "stock", "none", ""),
    ("stock_kind", (r"stok", r"nov\s*kart"), "stock", "text", "Sual sayı və tipləri yazın."),
    ("sale_covers", (r"satis", r"kitabca\s*uz"), "course", "text", "Sifariş nömrələrini vergüllə yazın."),
    ("admin_covers", (r"bilet|admin", r"kitabca\s*uz"), "", "text", "Sifariş nömrələrini vergüllə yazın."),
    ("book_print", (r"kitabca", r"cap", r"qeyd"), "exam,course", "none", ""),
    ("dev_unreg", (r"cihaz", r"cixar|deaktiv|sil"), "", "none", ""),
    ("dev_reg", (r"cihaz", r"qeyd"), "", "text", "Platforma və push tokeni yazın."),
    ("dev_ver", (r"cihaz", r"versiya", r"deyis"), "", "text", "Versiyanı yazın."),
    ("logout", (r"\bcixis\b",), "", "none", ""),
    ("register", (r"sagird", r"qeydiyyat"), "", "text", "Ad, FİN və ya e-poçtu yazın."),
    ("app_create", (r"satis", r"muraciet", r"yarat"), "listing", "none", ""),
    ("staff_pass", (r"kurs\s*isci|isci", r"sifre", r"sifirla"), "course,staff", "secret", "Yeni şifrəni yazın."),
    ("staff_edit", (r"kurs\s*isci|isci", r"ad|e\s*poct|telefon", r"deyis"), "course,staff", "text", "Yeni dəyəri yazın."),
    ("tk_title", (r"bilet", r"\bad", r"deyis"), "ticket", "text", "Yeni adı yazın."),
    ("tk_desc", (r"bilet", r"tesvir", r"deyis"), "ticket", "text", "Təsviri yazın."),
    ("tk_quota", (r"bilet", r"kvota", r"deyis"), "ticket", "int", "Kvotanı yazın."),
    ("tk_cur", (r"bilet", r"valyuta", r"deyis"), "ticket", "text", "Valyutanı yazın."),
    ("tk_sale", (r"bilet", r"satis\s*vaxt", r"deyis"), "ticket", "time", "Satış vaxtını yazın."),
    ("tk_event", (r"bilet", r"imtahan\s*vaxt", r"deyis"), "ticket", "time", "İmtahan vaxtını yazın."),
    ("tk_venue", (r"bilet", r"mekan", r"deyis"), "ticket", "text", "Məkanı yazın."),
    ("tk_city", (r"bilet", r"seher", r"deyis"), "ticket", "text", "Şəhəri yazın."),
    ("tk_active", (r"bilet", r"aktiv", r"deyis"), "ticket", "bool", "Bilet aktiv olsun?"),
    ("tk_exam", (r"bilet", r"bagli\s*imtahan", r"deyis"), "ticket,exam", "none", ""),
    ("mk_phone", (r"marker|yoxlayan", r"telefon", r"deyis"), "marker", "text", "Telefonu yazın."),
    ("mk_pass", (r"marker|yoxlayan", r"sifre", r"deyis"), "marker", "secret", "Yeni şifrəni yazın."),
    ("mk_subj", (r"marker|yoxlayan", r"fenn", r"deyis"), "marker", "text", "Fənnləri vergüllə yazın."),
    ("mk_grade", (r"marker|yoxlayan", r"sinif", r"deyis"), "marker", "text", "Sinifləri vergüllə yazın."),
    ("mk_rate", (r"marker|yoxlayan", r"fenn\s*tarif", r"deyis"), "marker", "text", "Fənn tarifini riyaziyyat=0.05 kimi yazın."),
    ("mk_limit", (r"marker|yoxlayan", r"limit", r"deyis"), "marker", "int", "Gündəlik limiti yazın."),
    ("mk_notes", (r"marker|yoxlayan", r"qeyd", r"deyis"), "marker", "text", "Qeydi yazın."),
    ("op_phone", (r"esse\s*operator", r"telefon", r"deyis"), "essayop", "text", "Telefonu yazın."),
    ("op_pass", (r"esse\s*operator", r"sifre", r"deyis"), "essayop", "secret", "Yeni şifrəni yazın."),
    ("op_course", (r"esse\s*operator", r"kurs", r"deyis"), "essayop", "text", "Kurs nömrələrini vergüllə yazın."),
    ("op_subj", (r"esse\s*operator", r"fenn", r"deyis"), "essayop", "text", "Fənnləri vergüllə yazın."),
    ("op_perm", (r"esse\s*operator", r"icaze", r"deyis"), "essayop", "text", "İcazə açarını yazın."),
    ("st_desc", (r"stok", r"tesvir", r"deyis"), "stock", "text", "Təsviri yazın."),
    ("st_bind", (r"stok", r"bagla", r"deyis"), "stock", "bool", "Stok aktiv olsun?"),
    ("pr_desc", (r"sablon", r"tesvir", r"deyis"), "preset", "text", "Təsviri yazın."),
    ("pr_bind", (r"sablon", r"bagla", r"deyis"), "preset", "bool", "Şablon aktiv olsun?"),
    ("fm_code", (r"formul", r"\bkod", r"deyis"), "formula", "text", "Kodu yazın."),
    ("fm_desc", (r"formul", r"tesvir", r"deyis"), "formula", "text", "Təsviri yazın."),
    ("fm_sort", (r"formul", r"sira", r"deyis"), "formula", "int", "Sıranı yazın."),
    ("pf_bind", (r"profil", r"bagla|kateqoriya", r"deyis"), "profile", "text", "Kateqoriyanı yazın."),
    ("pf_desc", (r"profil", r"tesvir", r"deyis"), "profile", "text", "Təsviri yazın."),
    ("pf_formula", (r"profil", r"formul", r"deyis"), "profile", "text", "Formula JSON yazın."),
    ("sb_code", (r"bank\s*fenn|fenn", r"qisa\s*kod", r"deyis"), "subject", "text", "Qısa kodu yazın."),
    ("sb_desc", (r"bank\s*fenn|fenn", r"tesvir", r"deyis"), "subject", "text", "Təsviri yazın."),
    ("sb_sort", (r"bank\s*fenn|fenn", r"sira", r"deyis"), "subject", "int", "Sıranı yazın."),
    ("sb_active", (r"bank\s*fenn|fenn", r"aktiv", r"deyis"), "subject", "bool", "Fənn aktiv olsun?"),
    ("of_cur", (r"kitabca", r"kurs\s*qiymet", r"valyuta", r"deyis"), "offer", "text", "Valyutanı yazın."),
    ("ls_cur", (r"satis\s*siyahi", r"valyuta", r"deyis"), "listing", "text", "Valyutanı yazın."),
    ("key_extra", (r"cavab\s*acar", r"elave\s*cavab", r"deyis|yaz"), "exam,qnum", "text", "Əlavə cavabları vergüllə yazın."),
    ("key_points", (r"cavab\s*acar", r"\bbal", r"deyis"), "exam,qnum", "float", "Balı yazın."),
    ("key_tol", (r"cavab\s*acar", r"tolerant", r"deyis"), "exam,qnum", "float", "Toleransı yazın."),
    ("rv_reject", (r"yoxlama", r"redd"), "task", "text", "Qeydi yazın. Boş da olar."),
    ("rv_return", (r"yoxlama", r"duzelis", r"qaytar"), "task", "text", "Qeydi yazın."),
    ("rv_edit", (r"yoxlama", r"bal", r"deyisib\s*tesdiq|tesdiq"), "task", "float", "Təsdiq balını yazın."),
    ("rv_note", (r"yoxlama", r"qeyd", r"yaz"), "task", "text", "Qeydi yazın."),
    ("rv_bulk", (r"toplu", r"tesdiq", r"qeyd"), "", "text", "Toplu təsdiq qeydini yazın."),
    ("rv_reopen", (r"tesdiq", r"yoxlama", r"geri"), "task", "none", ""),
    ("cert_reason", (r"sertifikat", r"legv", r"sebeb"), "student", "text", "Ləğv səbəbini yazın."),
    ("pay_note", (r"yoxlayan|marker", r"odenis", r"qeyd"), "marker", "text", "Ödəniş qeydini və məbləği yazın."),
    ("award_note", (r"bonus", r"ver", r"qeyd"), "student,reward", "text", "Qeydi yazın."),
    ("wallet_note", (r"balans", r"duzelis", r"qeyd"), "course", "text", "Məbləğ və qeydi yazın."),
    ("nt_kind", (r"bildiris", r"\bnov", r"deyis|yaz"), "", "text", "Bildiriş növünü yazın."),
    ("nt_data", (r"bildiris", r"elave\s*melumat"), "", "text", "Əlavə məlumatı JSON kimi yazın."),
    ("src_name", (r"menbe", r"\bad", r"deyis"), "source", "text", "Mənbə adını yazın."),
    ("plat_scan", (r"platform", r"imtahan", r"skan\s*qiymet"), "exam,course", "int", "Skan qiymətini qəpiklə yazın."),
    ("plat_close", (r"platform", r"imtahan", r"qiymet", r"bagla"), "exam,course", "none", ""),
    ("as_exam", (r"kart", r"teyin", r"imtahan"), "course,exam", "int", "Şablon və ya stok nömrəsini yazın."),
    ("bk_pay", (r"kitabca", r"tesdiq", r"odenis"), "border", "text", "Ödəniş üsulunu yazın: wallet, free və ya admin_grant."),
    ("csv_key", (r"csv", r"cavab\s*acar"), "exam", "text", "Cavab açarını 1=C,2=A kimi yazın."),
    ("ai_run", (r"yoxlama", r"qur", r"ai", r"derhal"), "exam", "none", ""),
    ("book_claude", (r"dersli", r"sehife", r"claude"), "book", "int", "Səhifə nömrəsini yazın."),
    ("open_note", (r"aciq\s*sual", r"bal", r"qeyd"), "exam", "text", "Sual nömrəsi, bal və qeydi yazın."),
    ("mk_note", (r"marker", r"bal", r"qeyd"), "task", "text", "Bal və qeydi yazın."),
    ("task_status", (r"tapsiriq", r"status", r"deyis"), "task", "text", "Status: pending, assigned və ya revision_requested."),
    ("bulk_now", (r"toplu", r"sifaris", r"derhal"), "ticket", "text", "Şagird nömrələrini vergüllə yazın."),
    ("app_reason", (r"muraciet", r"redd|legv", r"sebeb"), "application", "text", "Səbəbi yazın."),
    ("room_name", (r"otaq", r"yarat", r"\bad"), "course", "text", "Otaq adı və tutumu yazın."),
    ("sheet_tpl", (r"kart", r"pdf|qaralama", r"sablon"), "exam", "int", "Şablon nömrəsini yazın."),
    ("sheet_struct", (r"bos\s*kart", r"acarsiz"), "exam", "none", ""),
    ("topic_ai", (r"movzu", r"struktur", r"basliq|sinif"), "", "text", "Mətn, başlıq və sinifi yazın."),
    ("rg_slug", (r"bolge", r"yarat", r"kod|sira"), "", "text", "Ad, kod və sıranı yazın."),
    ("ar_slug", (r"erazi", r"yarat", r"kod|sira"), "region", "text", "Ad, kod və sıranı yazın."),
    ("vn_addr", (r"mekan", r"yarat", r"unvan"), "area", "text", "Ad və ünvanı yazın."),
    ("sale_courses", (r"satis", r"yayim", r"kurs"), "exam", "text", "Kurs nömrələrini vergüllə yazın."),
    ("ai_design", (r"kart", r"dizayn", r"hazir|qeyd"), "", "text", "Dizayn mətnini yazın."),
    ("pay_sync", (r"odenis", r"veziyyet", r"yoxla"), "payment", "none", ""),
    ("tix_pay", (r"sagird", r"bilet", r"odenis"), "ticket", "none", ""),
    ("wallet_top", (r"kurs", r"balans", r"onlayn"), "course", "float", "Məbləği yazın."),
    ("ex_create_x", (r"imtahan", r"yarat", r"dil|tesvir|vaxt|mekan|siyahi|dim"), "", "text", "İmtahan adı və əlavə dəyəri yazın."),
    ("stu_create_x", (r"sagird", r"yarat", r"nomre|fin|e\s*poct|sifre"), "", "text", "Ad və əlavə sahəni yazın."),
    ("se_create_x", (r"sessiya", r"yarat", r"rus|sinif|tarix|mekan|qiymet|dim"), "", "text", "Sessiya adı və əlavə dəyəri yazın."),
    ("tk_create_x", (r"bilet", r"yarat", r"tesvir|kvota|vaxt|mekan"), "course", "text", "Bilet adı və əlavə dəyəri yazın."),
    ("mk_create_x", (r"marker|yoxlayan", r"yarat", r"telefon|fenn|sinif|limit"), "", "text", "Ad, e-poçt, şifrə və əlavəni yazın."),
    ("op_create_x", (r"esse\s*operator", r"yarat", r"telefon|kurs|fenn|icaze"), "", "text", "Ad, e-poçt, şifrə və əlavəni yazın."),
    ("ty_create_x", (r"imtahan\s*nov", r"yarat", r"tesvir|sira|profil"), "", "text", "Ad və əlavəni yazın."),
    ("fm_create_x", (r"formul", r"yarat", r"tesvir|muherrik|sira"), "", "text", "Ad və əlavəni yazın."),
    ("bo_create_x", (r"bonus", r"yarat", r"tesvir|nov|stok|kurs"), "", "text", "Ad və əlavəni yazın."),
    ("set_create_x", (r"dest", r"yarat", r"pay|kart|sira|gedis|numune"), "", "text", "Dəst adı və əlavəni yazın."),
    ("top_create_x", (r"movzu", r"yarat", r"alt\s*movzu|sira"), "", "text", "Mövzu adı və əlavəni yazın."),
    ("bookent_x", (r"kitabca", r"qeydiyyat", r"blok|rejim"), "course", "text", "Sinif, dil, növ və bloku yazın."),
    ("dist_x", (r"aciq\s*sual|yoxlama", r"payla", r"rejim|fenn|yoxlayan|say"), "exam", "text", "Rejim, fənn, yoxlayan və sayı yazın."),
    ("scan_tgt", (r"skan", r"partiya", r"hedef\s*kurs"), "scan,course", "none", ""),
    ("commit_ai", (r"ai", r"bank", r"yaz", r"fenn|imtahan|sira"), "", "text", "Fənn, imtahan və ya sıranı yazın."),
    ("commit_set", (r"dest", r"bank", r"yaz", r"kurs|fenn|imtahan|tesdiq"), "set", "text", "Kurs, fənn, imtahan və ya yalnız təsdiq yazın."),
    ("commit_test", (r"test", r"bank", r"yaz", r"secilmis|sual"), "test", "text", "Sual nömrələrini vergüllə yazın."),
    ("import_tgt", (r"menbe", r"idxal", r"test|numune|format"), "source", "text", "Hədəf: book, test və ya sample. Formatı da yaza bilərsiniz."),
    ("ai_gen_x", (r"\bai\b", r"sual", r"yarat", r"nov|cetinlik|fenn|dim"), "", "text", "Prompt və əlavəni yazın."),
    ("compose_x", (r"imtahan", r"sual", r"yig", r"say|nov|cetinlik|fenn"), "", "text", "Prompt və əlavəni yazın."),
    ("brain_gen_x", (r"ai\s*beyni", r"sual", r"yarat", r"sinif|movzu|cetinlik|nov|variant|fenn"), "", "text", "Fənn və əlavəni yazın."),
    ("free_counts", (r"serbest", r"imtahan", r"yarat|fenn"), "course", "text", "Ad və fənn sayları. Məsələn: Sınaq, Riyaziyyat 20, İngilis 10"),
    ("child_x", (r"sessiya", r"sinif", r"elave", r"sual|kateqoriya|hesablama|variant|dim|etiket"), "session", "text", "Sinif və əlavəni yazın."),
    ("kassa_price", (r"kassa", r"bilet", r"qiymet"), "course,exam", "float", "Qiyməti yazın."),
    ("sold_f", (r"satilmis", r"bilet", r"suzgec"), "", "none", ""),
    ("sold_pdf", (r"satilmis|bilet", r"\buz|cavab\s*kart", r"pdf"), "", "none", ""),
    ("report_x", (r"netic", r"hesabat", r"pdf|excel"), "exam", "text", "PDF və ya Excel yazın."),
    ("sold_xlsx", (r"bilet", r"alan", r"excel"), "", "none", ""),
    ("sess_xlsx", (r"sessiya", r"cavab\s*acar", r"excel"), "session", "none", ""),
    ("tpl_xlsx", (r"cavab\s*acar", r"sablon", r"excel"), "exam", "none", ""),
    ("set_office", (r"dest", r"word|excel|docx|xlsx"), "set", "text", "Word və ya Excel yazın."),
    ("preset_pdf", (r"sablon", r"pdf"), "preset", "none", ""),
    ("cert_pdf", (r"sertifikat", r"pdf"), "cert", "none", ""),
    ("booklet_docx", (r"imtahan", r"kitabca", r"word|docx"), "exam", "none", ""),
    ("course_card", (r"kurs", r"imtahan", r"cavab\s*kart", r"pdf"), "exam,course", "none", ""),
    ("bkl_html", (r"sual\s*kitabca", r"html|preview"), "exam", "none", ""),
    ("bkl_doc", (r"sened|muessise", r"kitabca", r"pdf|word|docx"), "exam", "none", ""),
    ("bkl_dim", (r"sened|\bdim\b", r"uz\s*qapa", r"pdf"), "exam", "none", ""),
    ("dz_pdf", (r"dizayner", r"baglanmamis|imtahansiz", r"cavab\s*kart", r"pdf"), "preset", "none", ""),
    ("bkl_2c", (r"sual\s*kitabca", r"2|iki", r"sutun", r"pdf"), "exam", "none", ""),
    ("bkl_pdf", (r"imtahan", r"sual\s*kitabca", r"pdf"), "exam", "none", ""),
    ("bkl_cover", (r"imtahan", r"kitabca", r"uz\s*qapa", r"pdf"), "exam", "none", ""),
    ("crs_covers", (r"kurs", r"kitabca", r"uz\s*qapa", r"pdf"), "course", "none", ""),
    ("sale_one", (r"\btek\b", r"satilmis|bilet", r"pdf"), "course,order", "none", ""),
    ("admit_pdf", (r"giris", r"bilet", r"pdf"), "order", "none", ""),
    ("cert_prev", (r"sertifikat", r"onizleme", r"pdf"), "program", "none", ""),
    ("qc_pdf", (r"imtahan", r"qurulus", r"kart", r"pdf"), "exam", "none", ""),
    ("bound_pdf", (r"imtahan", r"stok", r"pdf"), "exam", "none", ""),
    ("sheet_get", (r"cavab\s*kart", r"endir"), "exam", "none", ""),
    ("scan_csv", (r"skan", r"csv"), "scan", "none", ""),
    ("scan_json", (r"skan", r"json"), "scan", "none", ""),
    ("fin_csv", (r"maliyye", r"csv"), "", "text", "Növ: marker, kurs və ya əməliyyat."),
    ("ext_book", (r"xarici", r"kitabca", r"endir"), "exam", "none", ""),
    ("acar_csv", (r"cavab\s*acar", r"csv"), "exam", "none", ""),
    ("poster_png", (r"afisa", r"png"), "pack", "none", ""),
    ("sheet_old", (r"kohne", r"cavab\s*kart", r"endir"), "exam", "none", ""),
    ("tix_card", (r"bilet", r"sagird", r"cavab\s*kart"), "exam,course", "none", ""),
    ("poster_story", (r"afisa", r"story|png"), "pack", "none", ""),
    ("sale_jpg", (r"tek", r"satilmis|bilet", r"jpg|uz\s*qapa"), "course,order", "none", ""),
    ("adm_csv", (r"admin", r"bilet", r"csv"), "", "none", ""),
    ("crs_csv", (r"kurs", r"satis", r"csv"), "course", "none", ""),
    ("set_file", (r"dest", r"pdf", r"endir"), "set", "text", "Növ: student, teacher və ya key."),
    ("admit_jpg", (r"giris", r"bilet", r"jpg"), "order", "none", ""),
    ("set_ok", (r"dest", r"tesdiq"), "set", "text", "Növ: PDF, Word və ya Excel. student, teacher və ya key."),
    ("adm_fcsv", (r"admin", r"bilet", r"csv", r"suzgec"), "", "none", ""),
    ("crs_fcsv", (r"kurs", r"satis", r"csv", r"suzgec"), "course", "none", ""),
    ("af_html", (r"afisa", r"html|onizleme"), "pack", "none", ""),
    ("af_look", (r"afisa", r"png", r"dizayn|qeyd|onizleme"), "pack", "none", ""),
    ("af_brand", (r"afisa", r"brend"), "pack,course", "none", ""),
    ("bkl_2cd", (r"sened|muessise", r"2|iki", r"sutun", r"pdf"), "exam", "none", ""),
    ("html_doc", (r"sened|muessise", r"html|preview", r"sutun|parametr"), "exam", "none", ""),
    ("bkv_page", (r"kurs", r"kitabca", r"qorunan|baxis"), "exam,course", "none", ""),
    ("cov_view", (r"satilmis|bilet", r"uz", r"baxis"), "course,order", "none", ""),
    ("png_exam", (r"imtahan", r"cavab\s*kart", r"png"), "exam", "none", ""),
    ("png_dz", (r"dizayner", r"png|kanvas"), "preset", "none", ""),
    ("skn_img", (r"skan", r"kart", r"sekl"), "", "int", "Skan nəticə nömrəsini yazın."),
    ("pg_img", (r"dersli", r"sehife", r"sekl"), "book", "int", "Səhifə nömrəsini yazın."),
    ("as_img", (r"dersli", r"cixar", r"sekl"), "", "none", ""),
    ("ds_img", (r"dest", r"sual", r"sekl"), "set,setitem", "none", ""),
    ("crp_img", (r"aciq\s*sual", r"kesim"), "task", "none", ""),
    ("rev_scan", (r"skan", r"cehd", r"cavab"), "exam", "int", "Skan nəticə nömrəsini yazın."),
    ("cnt_prev", (r"mezmun|xeber", r"onbaxis|onizleme"), "post", "none", ""),
    ("acq_view", (r"elde", r"kitabca", r"baxis"), "entitlement", "none", ""),
    ("ext_look", (r"xarici", r"kitabca", r"onizleme"), "exam", "none", ""),
    ("bkl_prt", (r"kurs", r"kitabca", r"cap"), "exam,course", "none", ""),
    ("room_prt", (r"oturacaq", r"cap"), "course", "none", ""),
    ("bk_read", (r"dersli", r"sehife", r"oxun|metn"), "book", "int", "Səhifə nömrəsini yazın."),
    ("fmt_page", (r"numune", r"sehife"), "sample", "int", "Səhifə nömrəsini yazın."),
    ("bon_open", (r"bonus", r"material"), "award", "none", ""),
    ("own_look", (r"\boz\b", r"netice", r"baxis"), "", "none", ""),
    ("det_look", (r"sagird", r"imtahan", r"detal"), "exam", "none", ""),
    ("crs_res", (r"kurs", r"sagird", r"netice"), "course", "none", ""),
    ("nq_look", (r"numune", r"oxun", r"sual"), "sample", "none", ""),
    ("pg_list", (r"dersli", r"sehife", r"siyahi"), "book", "none", ""),
    ("qc_prt", (r"imtahan", r"qurulus", r"kart", r"cap"), "exam", "none", ""),
    ("note_see", (r"sagird", r"bildiris", r"baxis"), "", "none", ""),
    ("seas_see", (r"movsum", r"reytinq", r"baxis"), "", "none", ""),
    ("cert_see", (r"sagird", r"sertifikat", r"baxis"), "", "none", ""),
    ("rdy_see", (r"imtahan", r"hazirli", r"baxis"), "exam", "none", ""),
    ("dash_see", (r"imtahan", r"dashboard", r"baxis"), "exam", "none", ""),
    ("item_see", (r"hesabat", r"sual", r"analiz"), "exam", "none", ""),
    ("rank_see", (r"hesabat", r"reytinq", r"baxis"), "exam", "none", ""),
    ("onl_see", (r"onlayn", r"cehd", r"baxis"), "attempt", "none", ""),
    ("bk_top", (r"dersli", r"movzu", r"baxis"), "book", "none", ""),
    ("over_see", (r"kurs", r"icmal", r"baxis"), "course", "none", ""),
    ("rate_see", (r"kurs", r"reytinq", r"baxis"), "course", "none", ""),
    ("home_see", (r"idare", r"panel", r"baxis"), "", "none", ""),
    ("rep_see", (r"netic", r"umumi", r"icmal"), "", "none", ""),
    ("summ_see", (r"hesabat", r"umumi", r"baxis"), "exam", "none", ""),
    ("fin_look", (r"\bfin\b", r"netic", r"yoxla"), "", "text", "FİN kodunu yazın."),
    ("ast_see", (r"dersli", r"sek", r"baxis"), "book", "none", ""),
    ("att_see", (r"onlayn", r"cehd", r"siyahi"), "exam", "none", ""),
    ("scn_see", (r"skan", r"netic", r"baxis"), "scan", "none", ""),
    ("qst_see", (r"imtahan", r"sual", r"baxis"), "exam", "none", ""),
    ("bnk_see", (r"sual", r"baza", r"baxis"), "", "none", ""),
    ("oq_see", (r"aciq", r"sual", r"panel"), "", "none", ""),
    ("que_see", (r"muellim", r"yoxlama", r"novbe"), "", "none", ""),
    ("mrk_see", (r"marker", r"kabinet", r"baxis"), "", "none", ""),
    ("fin_see", (r"maliyye", r"icmal", r"baxis"), "", "none", ""),
    ("ent_see", (r"elde", r"kitabca", r"siyahi"), "course", "none", ""),
    ("prt_see", (r"kurs", r"istirak", r"siyahi"), "course", "none", ""),
    ("mkt_see", (r"marketpleys", r"kurs", r"baxis"), "", "none", ""),
    ("chk_see", (r"ozunu", r"yoxlama", r"imtahan"), "", "none", ""),
    ("apl_see", (r"sagird", r"muraciet", r"baxis"), "", "none", ""),
    ("iss_see", (r"verilmis", r"sertifikat", r"baxis"), "program", "none", ""),
    ("map_see", (r"istifadec", r"xerite", r"baxis"), "", "none", ""),
    ("bon_see", (r"sagird", r"bonus", r"baxis"), "", "none", ""),
    ("mov_see", (r"sagird", r"movzu", r"baxis"), "", "none", ""),
    ("tpk_see", (r"movzu", r"paket", r"baxis"), "", "none", ""),
    ("wal_see", (r"kurs", r"balans", r"baxis"), "course", "none", ""),
    ("opr_see", (r"kurs", r"operator", r"baxis"), "course", "none", ""),
    ("scr_see", (r"hesabla", r"profil", r"baxis"), "", "none", ""),
    ("sht_see", (r"cavab", r"sablon", r"baxis"), "", "none", ""),
    ("sal_see", (r"bilet", r"satis", r"icmal"), "course", "none", ""),
    ("b2c_see", (r"b2c", r"satis", r"baxis"), "", "none", ""),
    ("ord_see", (r"kitabca", r"sifaris", r"baxis"), "course", "none", ""),
    ("psh_see", (r"push", r"kampaniya", r"baxis"), "", "none", ""),
    ("rwd_see", (r"bonus", r"mukafat", r"baxis"), "", "none", ""),
    ("prf_see", (r"sagird", r"profil", r"baxis"), "", "none", ""),
    ("act_see", (r"istifadec", r"fealiyyet", r"baxis"), "", "none", ""),
    ("cpg_see", (r"sertifikat", r"proqram", r"baxis"), "", "none", ""),
    ("cand_see", (r"sertifikat", r"namized", r"baxis"), "program,exam", "none", ""),
    ("rd_see", (r"skan", r"oxun", r"baxis"), "", "none", ""),
    ("seat_see", (r"oturacaq", r"plan", r"baxis"), "course", "none", ""),
    ("bk_see", (r"dersli", r"siyahi", r"baxis"), "", "none", ""),
    ("set_see", (r"dest", r"siyahi", r"baxis"), "", "none", ""),
    ("hard_see", (r"dersli", r"cetinlik", r"xulase"), "", "none", ""),
    ("unr_see", (r"sagird", r"oxunmamis", r"bildiris"), "", "none", ""),
    ("chat_see", (r"sagird", r"sual", r"sohbet"), "", "none", ""),
    ("ess_see", (r"skan", r"esse", r"bal"), "", "none", ""),
    ("csov_see", (r"kurs", r"satis", r"icmal"), "", "none", ""),
    ("csl_see", (r"kurs", r"satis", r"siyahi"), "course", "none", ""),
    ("kas_see", (r"kassa", r"imtahan", r"baxis"), "course", "none", ""),
    ("atix_see", (r"admin", r"bilet", r"sifaris"), "", "none", ""),
    ("free_see", (r"pulsuz", r"bilet", r"icaze"), "", "none", ""),
    ("ctix_see", (r"kurs", r"bilet", r"baxis"), "course", "none", ""),
    ("bord_see", (r"bilet", r"sifaris", r"baxis"), "ticket", "none", ""),
    ("sess_see", (r"imtahan", r"sessiya", r"baxis"), "", "none", ""),
    ("cex_see", (r"kurs", r"imtahan", r"baxis"), "course", "none", ""),
    ("mcex_see", (r"marketpleys", r"imtahan", r"baxis"), "", "none", ""),
    ("onls_see", (r"sagird", r"onlayn", r"sessiya"), "", "none", ""),
    ("oacc_see", (r"onlayn", r"imtahan", r"giris"), "", "none", ""),
    ("cstu_see", (r"kurs", r"sagird", r"siyahi"), "course", "none", ""),
    ("opsl_see", (r"operator", r"satis", r"baxis"), "course", "none", ""),
    ("oact_see", (r"operator", r"fealiyyet", r"baxis"), "course", "none", ""),
    ("plat_see", (r"platforma", r"imtahan", r"baxis"), "course", "none", ""),
    ("bnote_see", (r"kitabca", r"qeyd", r"baxis"), "course", "none", ""),
    ("bsum_see", (r"kitabca", r"qeydiyyat", r"xulase"), "course", "none", ""),
    ("card_see", (r"kurs", r"kart", r"teyinat"), "course", "none", ""),
    ("usr_see", (r"istifadec", r"siyahi", r"baxis"), "", "none", ""),
    ("subj_see", (r"sual", r"baza", r"fen"), "", "none", ""),
    ("bankq_see", (r"bank", r"sual", r"baxis"), "bankq", "none", ""),
    ("mark_see", (r"marker", r"siyahi", r"baxis"), "", "none", ""),
    ("eop_see", (r"esse", r"operator", r"baxis"), "", "none", ""),
    ("task_see", (r"aciq", r"sual", r"tapsiriq"), "", "none", ""),
    ("aiov_see", (r"aciq", r"sual", r"ai", r"icmal"), "", "none", ""),
    ("appr_see", (r"merkezi", r"tesdiq", r"novbe"), "", "none", ""),
    ("oqf_see", (r"aciq", r"sual", r"maliyye"), "", "none", ""),
    ("pub_see", (r"netic", r"yayim", r"hazirli"), "", "none", ""),
    ("stk_see", (r"stok", r"cavab", r"kart"), "", "none", ""),
    ("ait_see", (r"ai", r"test", r"siyahi"), "", "none", ""),
    ("aitq_see", (r"ai", r"test", r"sual"), "test", "none", ""),
    ("samp_see", (r"ai", r"numune", r"siyahi"), "", "none", ""),
    ("src_see", (r"ai", r"menbe", r"siyahi"), "", "none", ""),
    ("aim_see", (r"ai", r"material", r"baxis"), "", "none", ""),
    ("aitp_see", (r"ai", r"movzu", r"baxis"), "", "none", ""),
    ("cpex_see", (r"sertifikat", r"proqram", r"imtahan", r"baxis"), "program", "none", ""),
    ("fmla_see", (r"bal", r"formul", r"baxis"), "", "none", ""),
    ("etyp_see", (r"imtahan", r"nov", r"baxis"), "", "none", ""),
    ("stor_see", (r"yaddas", r"tutum", r"baxis"), "", "none", ""),
    ("scanm_see", (r"skan", r"yaddas", r"baxis"), "", "none", ""),
    ("pushs_see", (r"push", r"status", r"baxis"), "", "none", ""),
    ("integ_see", (r"imtahan", r"inteqras", r"baxis"), "exam", "none", ""),
    ("asht_see", (r"imtahan", r"cavab", r"kart", r"sablon", r"baxis"), "exam", "none", ""),
    ("listn_see", (r"kurs", r"imtahan", r"listing", r"baxis"), "course", "none", ""),
    ("appl_see", (r"kurs", r"imtahan", r"muraciet", r"baxis"), "course", "none", ""),
    ("form_see", (r"ozunu", r"yoxlama", r"forma", r"baxis"), "", "none", ""),
    ("smap_see", (r"sagird", r"xerite", r"baxis"), "", "none", ""),
    ("cver_see", (r"sertifikat", r"yoxlama", r"baxis"), "cert", "none", ""),
    ("bres_see", (r"kitabca", r"netic", r"baxis"), "order", "none", ""),
    ("pric_see", (r"kurs", r"qiymet", r"xulase", r"baxis"), "", "none", ""),
    ("scou_see", (r"sessiya", r"kurs", r"baxis"), "session", "none", ""),
    ("nws_see", (r"xeber", r"siyahi", r"baxis"), "", "none", ""),
    ("akey_see", (r"cavab", r"acar", r"baxis"), "exam", "none", ""),
    ("wtxn_see", (r"kurs", r"balans", r"emeliyyat", r"baxis"), "course", "none", ""),
    ("bcat_see", (r"kitabca", r"satis", r"kataloq", r"baxis"), "", "none", ""),
    ("boff_see", (r"kitabca", r"satis", r"teklif", r"baxis"), "", "none", ""),
    ("bsts_see", (r"kitabca", r"satis", r"statistik", r"baxis"), "", "none", ""),
    ("b2cl_see", (r"b2c", r"listing", r"baxis"), "", "none", ""),
    ("b2ca_see", (r"b2c", r"muraciet", r"baxis"), "", "none", ""),
    ("atlg_see", (r"admin", r"bilet", r"kataloq", r"baxis"), "", "none", ""),
    ("acso_see", (r"admin", r"kurs", r"satis", r"icmal", r"baxis"), "", "none", ""),
    ("cab_see", (r"sagird", r"kabinet", r"baxis"), "", "none", ""),
    ("scns_see", (r"skan", r"sessiya", r"baxis"), "", "none", ""),
    ("crls_see", (r"kurslar", r"siyahi", r"baxis"), "", "none", ""),
    ("crdt_see", (r"kurs", r"melumat", r"baxis"), "course", "none", ""),
    ("exls_see", (r"imtahanlar", r"siyahi", r"baxis"), "", "none", ""),
    ("exdt_see", (r"imtahan", r"melumat", r"baxis"), "exam", "none", ""),
    ("ssdt_see", (r"imtahan", r"sessiya", r"detal", r"baxis"), "session", "none", ""),
    ("adst_see", (r"admin", r"sagird", r"siyahi", r"baxis"), "", "none", ""),
    ("adsx_see", (r"admin", r"sagird", r"xulase", r"baxis"), "", "none", ""),
    ("adsp_see", (r"admin", r"sagird", r"profil", r"baxis"), "student", "none", ""),
    ("cssx_see", (r"kurs", r"sagird", r"xulase", r"baxis"), "course", "none", ""),
    ("cssp_see", (r"kurs", r"sagird", r"profil", r"baxis"), "course,student", "none", ""),
    ("crst_see", (r"kurs", r"heyet", r"baxis"), "course", "none", ""),
    ("opsd_see", (r"operator", r"satis", r"sifaris", r"baxis"), "course", "none", ""),
    ("scdt_see", (r"skan", r"sessiya", r"detal", r"baxis"), "scan", "none", ""),
    ("srdt_see", (r"skan", r"netic", r"detal", r"baxis"), "", "none", ""),
    ("pubx_see", (r"admin", r"nesr", r"imtahan", r"baxis"), "", "none", ""),
    ("sctl_see", (r"sagird", r"imtahan", r"kataloquna", r"baxis"), "", "none", ""),
    ("sctd_see", (r"sagird", r"kataloq", r"imtahan", r"baxis"), "", "none", ""),
    ("brul_see", (r"bonus", r"qayda", r"baxis"), "", "none", ""),
    ("bawd_see", (r"bonus", r"mukafat", r"qeyd", r"baxis"), "", "none", ""),
    ("feed_see", (r"ana", r"lent", r"baxis"), "", "none", ""),
    ("fdst_see", (r"lent", r"yazi", r"baxis"), "post", "none", ""),
    ("nprf_see", (r"sagird", r"bildiris", r"ayar", r"baxis"), "", "none", ""),
    ("oprs_see", (r"operatorlar", r"siyahi", r"baxis"), "", "none", ""),
    ("grsm_see", (r"muellim", r"yoxlama", r"xulase", r"baxis"), "exam", "none", ""),
    ("grit_see", (r"muellim", r"yoxlama", r"suallar", r"baxis"), "exam", "none", ""),
    ("grdt_see", (r"muellim", r"yoxlama", r"sual", r"baxis"), "exam", "none", ""),
    ("baud_see", (r"imtahan", r"kitabca", r"yoxlama", r"baxis"), "exam", "none", ""),
    ("scrl_see", (r"bal", r"qayda", r"baxis"), "", "none", ""),
    ("cscp_see", (r"sertifikat", r"sahe", r"baxis"), "", "none", ""),
    ("regn_see", (r"region", r"baxis"), "", "none", ""),
    ("area_see", (r"erazi", r"baxis"), "region", "none", ""),
    ("venu_see", (r"mekan", r"baxis"), "area", "none", ""),
    ("sets_see", (r"sistem", r"ayar", r"baxis"), "", "none", ""),
    ("moff_see", (r"kurs", r"kitabca", r"satis", r"teklif", r"baxis"), "course", "none", ""),
    ("cfre_see", (r"kurs", r"pulsuz", r"bilet", r"icaze", r"baxis"), "course", "none", ""),
    ("expr_see", (r"imtahan", r"kurs", r"qiymet", r"baxis"), "exam", "none", ""),
    ("finl_see", (r"fin", r"sagird", r"axtaris", r"baxis"), "", "text", "FİN kodunu yazın."),
    ("oqcr_see", (r"aciq", r"sual", r"kurs", r"baxis"), "", "none", ""),
    ("oqex_see", (r"aciq", r"sual", r"kurs", r"imtahan", r"baxis"), "course", "none", ""),
    ("mtls_see", (r"marker", r"tapsiriq", r"siyahi", r"baxis"), "", "none", ""),
    ("mtdt_see", (r"marker", r"tapsiriq", r"detal", r"baxis"), "task", "none", ""),
    ("setd_see", (r"ai", r"dest", r"detal", r"baxis"), "set", "none", ""),
    ("setf_see", (r"ai", r"dest", r"format", r"baxis"), "", "none", ""),
    ("srcq_see", (r"ai", r"menbe", r"sual", r"baxis"), "source", "none", ""),
    ("smpc_see", (r"ai", r"numune", r"kart", r"baxis"), "sample", "none", ""),
    ("etyd_see", (r"imtahan", r"nov", r"detal", r"baxis"), "etype", "none", ""),
    ("shtd_see", (r"cavab", r"sablon", r"detal", r"baxis"), "preset", "none", ""),
    ("stkd_see", (r"stok", r"cavab", r"kart", r"detal", r"baxis"), "stock", "none", ""),
    ("cord_see", (r"kurs", r"koordinat", r"baxis"), "course", "none", ""),
    ("retn_see", (r"yaddas", r"saxlama", r"ayar", r"baxis"), "", "none", ""),
    ("rsum_see", (r"imtahan", r"hesabat", r"xulase", r"baxis"), "exam", "none", ""),
    ("hist_see", (r"sagird", r"tarixce", r"baxis"), "student", "none", ""),
    ("tchr_see", (r"muellimler", r"siyahi", r"baxis"), "", "none", ""),
    ("scpd_see", (r"hesabla", r"profil", r"detal", r"baxis"), "profile", "none", ""),
    ("fdet_see", (r"formul", r"detal", r"baxis"), "formula", "none", ""),
    ("ldet_see", (r"listing", r"detal", r"baxis"), "listing", "none", ""),
    ("lprc_see", (r"listing", r"qiymet", r"baxis"), "listing", "none", ""),
    ("mktd_see", (r"marketpleys", r"kurs", r"detal", r"baxis"), "", "none", ""),
    ("mkcp_see", (r"marketpleys", r"muqayise", r"baxis"), "listing", "none", ""),
    ("appd_see", (r"muraciet", r"detal", r"baxis"), "application", "none", ""),
    ("cgrn_see", (r"kurs", r"imtahan", r"qrant", r"baxis"), "course", "none", ""),
    ("egrn_see", (r"imtahan", r"kurs", r"qrant", r"baxis"), "exam", "none", ""),
    ("fmtp_see", (r"format", r"profil", r"baxis"), "", "none", ""),
    ("omrt_see", (r"omr", r"sablon", r"baxis"), "exam", "none", ""),
    ("shuu_see", (r"uuid", r"baxis"), "", "text", "Cavab vərəqi UUID-ni yazın."),
    ("fcom_see", (r"lent", r"serh", r"baxis"), "post", "none", ""),
    ("pthm_see", (r"poster", r"movzu", r"baxis"), "", "none", ""),
    ("dimm_see", (r"dim", r"model", r"baxis"), "", "none", ""),
    ("knws_see", (r"bilik", r"axtaris", r"baxis"), "", "text", "Axtarış sözünü yazın."),
    ("aavl_see", (r"movcud", r"sual", r"say", r"baxis"), "", "text", "Sektoru yazın: az və ya ru."),
    ("abnk_see", (r"bank", r"hedef", r"fen", r"baxis"), "", "none", ""),
    ("atsrc_see", (r"test", r"menbe", r"baxis"), "", "text", "Sektoru yazın: az və ya ru."),
    ("atop_see", (r"movzu", r"secim", r"baxis"), "", "text", "Sektor, fənn və sinfi yazın. Məsələn: az Riyaziyyat 6"),
    ("tixs_see", (r"sagird", r"bilet", r"baxis"), "", "none", ""),
    ("abut_see", (r"haqqinda", r"baxis"), "", "none", ""),
    ("elig_see", (r"kurs", r"satis", r"uygun", r"imtahan", r"baxis"), "course", "none", ""),
]


def _x(draft: RestDraft) -> dict:
    if not draft.extra:
        return {}
    try:
        data = json.loads(draft.extra)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _sx(draft: RestDraft, **kw) -> None:
    data = _x(draft)
    data.update(kw)
    draft.extra = json.dumps(data, ensure_ascii=False)


def _brain_item(q) -> dict:
    return {"qtype": q.qtype, "difficulty": q.difficulty or "medium", "stem": q.stem or "", "options": q.options, "subject_name": q.subject_name}


def _pick_brain(questions: list, phrase: str) -> list:
    nums = [int(n) for n in re.findall(r"\b\d{1,3}\b", phrase)] if re.search(r"yalniz|sec", phrase) else []
    if not nums:
        return questions
    return [questions[n - 1] for n in nums if 1 <= n <= len(questions)]


async def _last_brainq(db, user) -> dict | None:
    from app.services.system_brain import unpack_message_content

    rows = list((await db.scalars(select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(40))).all())
    for row in rows:
        if "assistant" not in (row.role or ""):
            continue
        for card in unpack_message_content(row.content)[1]:
            to = str(card.get("to") or "")
            if card.get("kind") == "pending" and to.startswith("brainq:"):
                try:
                    data = json.loads(to[7:])
                except json.JSONDecodeError:
                    return None
                return data if isinstance(data, dict) else None
    return None


def _cover_grade(text: str) -> int | None:
    hit = re.search(r"\b([1-9]|1[01])\s*(?:ci|cu|cı|cü)?\s*sinif", text) or re.search(r"sinif\s*([1-9]|1[01])\b", text)
    return int(hit.group(1)) if hit else None


def _cover_section(text: str) -> str | None:
    if re.search(r"azerbaycan|\baz\b", text):
        return "az"
    if re.search(r"\brus\b", text):
        return "rus"
    return None


_FORMAT_SLUGS = ("buraxilis_9", "buraxilis_11_format", "blok", "monitorinq_iv", "monitorinq_vi", "serbest_1", "serbest_2", "serbest_3", "serbest_4")


def _canon_format(raw: str) -> str | None:
    slug = (raw or "").strip().lower()
    if slug in {"buraxilis_10", "buraxilis_11_format"}:
        return "buraxilis_11_format"
    if slug in {"monitorinq_iv", "monitorinq_4"}:
        return "monitorinq_iv"
    if slug in {"monitorinq_vi", "monitorinq_6"}:
        return "monitorinq_vi"
    return slug if slug in _FORMAT_SLUGS else None


def _exam_format_slug(exam) -> str | None:
    gc = dict(getattr(exam, "grading_config", None) or {})
    stored = str(gc.get("score_rule") or "").strip().lower()
    if stored in {"buraxilis_10", "buraxilis_11_format"}:
        return "buraxilis_11_format"
    if stored in _FORMAT_SLUGS:
        return stored
    policy = dict(getattr(exam, "grading_policy", None) or {})
    mode = _canon_format(str(policy.get("session_scoring_mode") or policy.get("scoring_mode") or ""))
    if mode:
        return mode
    category = str(getattr(exam, "exam_category", None) or "").strip().lower()
    grade = getattr(exam, "grade_level", None)
    if category == "blok":
        return "blok"
    if category == "buraxilis" and grade == 9:
        return "buraxilis_9"
    if category == "buraxilis" and grade in (10, 11):
        return "buraxilis_11_format"
    return None


def _ready_card_name(exam) -> str:
    gc = dict(getattr(exam, "grading_config", None) or {})
    stored = str(gc.get("answer_card") or "").strip()
    if stored:
        return stored
    from app.services.exam_score_rules import get_rule

    rule = get_rule(_exam_format_slug(exam))
    return (rule.answer_card or "").strip() if rule else ""


def _sale_category(text: str) -> str | None:
    if re.search(r"monitorinq\s*4|4\s*monitorinq", text):
        return "monitorinq_4"
    if re.search(r"monitorinq\s*6|6\s*monitorinq", text):
        return "monitorinq_6"
    if "buraxilis" in text:
        return "buraxilis"
    if re.search(r"\bblok\b", text):
        return "blok"
    if re.search(r"1.?8|sinif_1_8", text):
        return "sinif_1_8"
    return None


def _doc_fields(text: str) -> dict | None:
    raw = (text or "").strip()
    if not raw:
        return None
    if re.search(r"standart|hamisi|butun", norm_az(raw)):
        return {"inst": "Təhsil müəssisəsi", "code": "", "dur": 0, "line1": "", "line2": ""}
    parts = [p.strip() for p in re.split(r"[,;]", raw)]
    if len(parts) < 3 or not parts[0]:
        return None
    hit = re.search(r"\d+", parts[2])
    return {
        "inst": parts[0][:400],
        "code": parts[1][:64],
        "dur": int(hit.group(0)) if hit else 0,
        "line1": parts[3][:400] if len(parts) > 3 else "",
        "line2": parts[4][:400] if len(parts) > 4 else "",
    }


def _poster_theme(text: str) -> str | None:
    from app.services.exam_topic_poster import POSTER_THEMES

    n = norm_az(text)
    for key, meta in POSTER_THEMES.items():
        if key in n or norm_az(str(meta.get("label") or "")) in n:
            return key
    if "yasil" in n or "qizil" in n:
        return "emerald_gold"
    if "mavi" in n:
        return "royal_blue"
    return None


def _csv_status(text: str):
    n = norm_az(text)
    if re.search(r"hamisi|butun", n):
        return ""
    if re.search(r"gozle|pending", n):
        return "pending"
    if re.search(r"tesdiq|confirmed", n):
        return "confirmed"
    if re.search(r"legv|cancel", n):
        return "cancelled"
    return None


async def _csv_filters(db, user, draft, text, pending, key: str):
    phrase = str(_x(draft).get("phrase") or "")
    answering = pending is not None and draft.stage == "value"
    n = norm_az(text)
    used = False
    if key == "adm_fcsv" and "course" not in _x(draft):
        can = answering and not used
        if can and re.search(r"hamisi|butun", n):
            _sx(draft, course=0)
            used = True
        elif can:
            ask = await _need_course(db, user, draft, text, _PREFIX, "Hansı kurs?")
            if draft.course_id:
                _sx(draft, course=int(draft.course_id))
                used = True
            elif ask and "Hamısı" not in str(getattr(ask, "answer", "")):
                return ask
        if "course" not in _x(draft):
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı kurs? Hamısı üçün hamısı yazın.", "Kurs?", ["Hamısı", "Ləğv et"])
    if "exam" not in _x(draft):
        can = answering and not used
        if can and re.search(r"hamisi|butun", n):
            _sx(draft, exam=0)
            used = True
        elif can:
            exam, ask = await _pick_exam(db, user, draft, text, _PREFIX, "Hansı imtahan?")
            if draft.exam_id:
                _sx(draft, exam=int(draft.exam_id))
                used = True
            elif ask:
                return ask
        if "exam" not in _x(draft):
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı imtahan? Hamısı üçün hamısı yazın.", "İmtahan?", ["Hamısı", "Ləğv et"])
    if "grade" not in _x(draft):
        can = answering and not used
        grade = _cover_grade(phrase) or (_cover_grade(n) if can else None) or (int(n) if can and re.fullmatch(r"([1-9]|1[01])", n) else None)
        if grade is None and can and re.search(r"hamisi|butun", n):
            grade = 0
        if grade is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı sinif? Hamısı üçün hamısı yazın.", "Sinif?", ["Hamısı", "Ləğv et"])
        if can:
            used = True
        _sx(draft, grade=grade or 0)
    if "section" not in _x(draft):
        can = answering and not used
        section = _cover_section(phrase) or (_cover_section(n) if can else None)
        if section is None and can and re.search(r"hamisi|butun", n):
            section = ""
        if section is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı bölmə? Azərbaycan, rus və ya hamısı.", "Bölmə?", ["Azərbaycan", "Rus", "Hamısı"])
        if can:
            used = True
        _sx(draft, section=section or "")
    if key == "adm_fcsv" and "status" not in _x(draft):
        can = answering and not used
        status = _csv_status(phrase) or (_csv_status(n) if can else None)
        if status is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı status? Hamısı, gözləyir, təsdiq və ya ləğv.", "Status?", ["Hamısı", "Təsdiq", "Gözləyir"])
        if can:
            used = True
        _sx(draft, status=status)
    if "search" not in _x(draft):
        can = answering and not used
        if can:
            _sx(draft, search="" if re.search(r"hamisi|butun", n) else text.strip()[:120])
            used = True
        else:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Axtarış sözünü yazın. Hamısı üçün hamısı yazın.", "Axtarış?", ["Hamısı"])
    if "dates" not in _x(draft) and re.search(r"tarix", phrase):
        can = answering and not used
        if can and re.search(r"hamisi|butun", n):
            _sx(draft, dates="")
        elif can:
            days = re.findall(r"\d{4}-\d{2}-\d{2}", text)
            if len(days) >= 1:
                _sx(draft, dates=",".join(days[:2]))
            else:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Tarixi 2026-01-01,2026-01-31 kimi yazın. Hamısı üçün hamısı yazın.", "Tarix?", ["Hamısı"])
        else:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Tarixi 2026-01-01,2026-01-31 kimi yazın. Hamısı üçün hamısı yazın.", "Tarix?", ["Hamısı"])
    elif "dates" not in _x(draft):
        _sx(draft, dates="")
    return None


def _sale_lang(text: str) -> str | None:
    if "ingilis" in text:
        return "ingilis"
    if "alman" in text:
        return "alman"
    if "fransiz" in text:
        return "fransiz"
    if re.search(r"(xarici|dil).*\brus\b|\brus\b.*(xarici|dil)", text):
        return "rus"
    return None


def _spec(key: str):
    return next(s for s in _SPECS if s[0] == key)


def _match(norm: str):
    hits = []
    for spec in _SPECS:
        if not all(re.search(p, norm) for p in spec[1]):
            continue
        if spec[0] == "se_price" and re.search(r"kurs", norm):
            continue
        if spec[0] == "pf_formula" and re.search(r"fenn", norm):
            continue
        if spec[0] == "dev_reg" and re.search(r"cixar|deaktiv|sil", norm):
            continue
        if spec[0] == "admin_covers" and re.search(r"satis", norm):
            continue
        if spec[0] == "free_counts" and re.search(r"serbest\s*[2-4]", norm):
            continue
        if spec[0] == "sold_pdf" and re.search(r"\btek\b|suzgec", norm):
            continue
        if spec[0] == "sold_xlsx" and re.search(r"suzgec", norm):
            continue
        if spec[0] == "bkl_pdf" and re.search(r"sutun|html|preview|sened|muessise", norm):
            continue
        if spec[0] == "booklet_docx" and re.search(r"sened|muessise", norm):
            continue
        if spec[0] == "bkl_doc" and re.search(r"2|iki", norm) and re.search(r"sutun", norm):
            continue
        if spec[0] == "bkl_cover" and re.search(r"sened|\bdim\b", norm):
            continue
        if spec[0] == "preset_pdf" and re.search(r"dizayner", norm):
            continue
        if spec[0] == "cert_pdf" and re.search(r"onizleme", norm):
            continue
        if spec[0] == "stock_pdf" and re.search(r"imtahan", norm):
            continue
        if spec[0] == "sheet_get" and re.search(r"kohne", norm):
            continue
        if spec[0] == "csv_key" and re.search(r"ixrac|saxlan", norm):
            continue
        if spec[0] == "set_pdf" and re.search(r"endir", norm):
            continue
        if spec[0] == "poster_png" and re.search(r"story", norm):
            continue
        if spec[0] == "poster_story" and not re.search(r"story", norm):
            continue
        if spec[0] == "sale_jpg" and not re.search(r"jpg", norm):
            continue
        if spec[0] == "set_ok" and re.search(r"pdf|word|excel|docx|xlsx|endir", norm):
            continue
        if spec[0] == "adm_csv" and re.search(r"suzgec", norm):
            continue
        if spec[0] == "crs_csv" and re.search(r"suzgec", norm):
            continue
        if spec[0] == "poster_png" and re.search(r"dizayn|qeyd|onizleme|html|brend", norm):
            continue
        if spec[0] == "bkl_2c" and re.search(r"sened|muessise", norm):
            continue
        if spec[0] == "bkl_html" and re.search(r"sened|muessise|sutun", norm):
            continue
        if spec[0] == "view_token" and re.search(r"qorunan|sual|elde|pdf|sifaris|qeyd|netic|katalog|satis|yoxlama", norm):
            continue
        if spec[0] == "bkv_page" and re.search(r"cap|satis", norm):
            continue
        if spec[0] == "book_print" and not re.search(r"qeyd", norm):
            continue
        if spec[0] == "bk_read" and re.search(r"siyahi", norm):
            continue
        if spec[0] == "qc_pdf" and re.search(r"cap", norm):
            continue
        if spec[0] == "onl_see" and re.search(r"siyahi", norm):
            continue
        if spec[0] == "acq_view" and re.search(r"siyahi", norm):
            continue
        if spec[0] == "ast_see" and re.search(r"sehife|cixar", norm):
            continue
        if spec[0] == "bk_see" and re.search(r"sehife", norm):
            continue
        if spec[0] == "note_see" and re.search(r"oxunmamis|say|ayar", norm):
            continue
        if spec[0] == "over_see" and re.search(r"satis", norm):
            continue
        if spec[0] == "mkt_see" and re.search(r"imtahan|detal", norm):
            continue
        if spec[0] == "q_chat" and re.search(r"baxis", norm):
            continue
        if spec[0] == "cov_view" and re.search(r"pulsuz|icaze", norm):
            continue
        if spec[0] == "cex_see" and re.search(r"marketpleys|listing|muraciet|satis", norm):
            continue
        if spec[0] == "csov_see" and re.search(r"admin", norm):
            continue
        if spec[0] == "cpg_see" and re.search(r"imtahan", norm):
            continue
        if spec[0] == "ctix_see" and re.search(r"pulsuz|icaze", norm):
            continue
        if spec[0] == "qst_see" and re.search(r"aciq", norm):
            continue
        if spec[0] == "wal_see" and re.search(r"emeliyyat", norm):
            continue
        if spec[0] == "sht_see" and re.search(r"kart|detal", norm):
            continue
        if spec[0] == "scn_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "scns_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "sess_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "stk_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "etyp_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "set_see" and re.search(r"detal|format", norm):
            continue
        if spec[0] == "rwd_see" and re.search(r"qeyd", norm):
            continue
        if spec[0] == "free_see" and re.search(r"kurs", norm):
            continue
        if spec[0] == "boff_see" and re.search(r"kurs", norm):
            continue
        if spec[0] == "prf_see" and re.search(r"admin|kurs", norm):
            continue
        if spec[0] == "src_see" and re.search(r"sual", norm):
            continue
        if spec[0] == "samp_see" and re.search(r"kart", norm):
            continue
        if spec[0] == "opsl_see" and re.search(r"sifaris", norm):
            continue
        if spec[0] in {"mrk_see", "mark_see"} and re.search(r"tapsiriq", norm):
            continue
        if spec[0] == "cex_see" and re.search(r"qiymet|aciq|qrant|uygun", norm):
            continue
        if spec[0] == "cgrn_see" and re.search(r"^imtahan", norm):
            continue
        if spec[0] == "cstu_see" and re.search(r"xulase|profil", norm):
            continue
        if spec[0] == "oqcr_see" and re.search(r"imtahan", norm):
            continue
        if spec[0] == "grdt_see" and re.search(r"suallar", norm):
            continue
        if spec[0] == "listn_see" and re.search(r"detal|qiymet", norm):
            continue
        if spec[0] == "b2cl_see" and re.search(r"detal|qiymet", norm):
            continue
        if spec[0] in {"appl_see", "b2ca_see", "apl_see"} and re.search(r"detal", norm):
            continue
        if spec[0] == "scr_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "fmla_see" and re.search(r"detal", norm):
            continue
        if spec[0] == "feed_see" and re.search(r"serh", norm):
            continue
        if spec[0] == "fdst_see" and re.search(r"serh", norm):
            continue
        if spec[0] == "cab_see" and re.search(r"bilet", norm):
            continue
        if spec[0] == "stor_see" and re.search(r"saxlama|ayar", norm):
            continue
        if spec[0] == "summ_see" and re.search(r"xulase", norm):
            continue
        if spec[0] == "aitp_see" and re.search(r"secim|test", norm):
            continue
        if spec[0] == "mcex_see" and re.search(r"muqayise", norm):
            continue
        if spec[0] == "usr_see" and re.search(r"muellim", norm):
            continue
        if spec[0] == "bnk_see" and re.search(r"fen", norm) and re.search(r"baxis", norm):
            continue
        if spec[0] == "bnote_see" and re.search(r"qeydiyyat|xulase", norm):
            continue
        if spec[0] in {"bnote_see", "bsum_see", "card_see", "usr_see", "subj_see", "bankq_see", "mark_see", "eop_see", "task_see", "aiov_see", "appr_see", "oqf_see", "pub_see", "stk_see", "ait_see", "aitq_see", "samp_see", "src_see", "aim_see", "aitp_see", "cpex_see", "fmla_see", "etyp_see", "stor_see", "scanm_see", "pushs_see", "integ_see", "asht_see", "listn_see", "appl_see", "form_see", "smap_see", "cver_see", "bres_see", "pric_see", "scou_see", "nws_see", "akey_see", "wtxn_see", "bcat_see", "boff_see", "bsts_see", "b2cl_see", "b2ca_see", "atlg_see", "acso_see", "cab_see", "scns_see", "crls_see", "crdt_see", "exls_see", "exdt_see", "ssdt_see", "adst_see", "adsx_see", "adsp_see", "cssx_see", "cssp_see", "crst_see", "opsd_see", "scdt_see", "srdt_see", "pubx_see", "sctl_see", "sctd_see", "brul_see", "bawd_see", "feed_see", "fdst_see", "nprf_see", "oprs_see", "grsm_see", "grit_see", "grdt_see", "baud_see", "scrl_see", "cscp_see", "regn_see", "area_see", "venu_see", "sets_see", "moff_see", "cfre_see", "expr_see", "finl_see", "oqcr_see", "oqex_see", "mtls_see", "mtdt_see", "setd_see", "setf_see", "srcq_see", "smpc_see", "etyd_see", "shtd_see", "stkd_see", "cord_see", "retn_see", "rsum_see", "hist_see", "tchr_see", "scpd_see", "fdet_see", "ldet_see", "lprc_see", "mktd_see", "mkcp_see", "appd_see", "cgrn_see", "egrn_see", "fmtp_see", "omrt_see", "shuu_see", "fcom_see", "pthm_see", "dimm_see", "knws_see", "aavl_see", "abnk_see", "atsrc_see", "atop_see", "tixs_see", "abut_see", "elig_see"} and not re.search(r"baxis", norm):
            continue
        if spec[0] == "ait_see" and re.search(r"sual", norm):
            continue
        if spec[0] == "sheet_prev" and re.search(r"png", norm):
            continue
        if spec[0] == "af_html" and re.search(r"png", norm):
            continue
        hits.append(spec)
    return hits[0] if hits else None


def _bool(text: str) -> bool | None:
    n = norm_az(text)
    if re.search(r"\b(beli|he|aktiv|ac|var|true|1)\b", n):
        return True
    if re.search(r"\b(xeyr|yox|deaktiv|bagla|false|0)\b", n):
        return False
    return None


def _opts(text: str) -> dict:
    out = {}
    for m in re.finditer(r"\b([A-Ea-e])\s*[=:]\s*([^,;]+)", text):
        out[m.group(1).upper()] = m.group(2).strip()
    return out


def _ids(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", text)]


async def _rows(db, model, order=None, limit=20):
    col = order if order is not None else model.id
    return list((await db.scalars(select(model).order_by(col.desc()).limit(limit))).all())


async def _need(db, user, draft, text, pending, need: str):
    raw = text.strip()
    if need == "exam" and draft.exam_id is None:
        if draft.role == "det_look":
            if user.role != UserRole.STUDENT or not user.linked_student_id:
                return BrainActionResult(answer="İmtahan detalına şagird baxa bilər.", spoken_text="İcazə yoxdur.")
            from app.routers.student_portal import my_student_profile

            profile = await my_student_profile(user, db)
            exams = list(getattr(profile, "exam_summaries", None) or [])
            pick = raw if pending is None or draft.stage == "exam" else ""
            hits = [ex for ex in exams if f"{ex.exam_title} №{ex.exam_id}" == pick] or [ex for ex in exams if norm_az(ex.exam_title) and norm_az(ex.exam_title) in norm_az(pick)]
            if len(hits) == 1:
                draft.exam_id = hits[0].exam_id
                draft.name = hits[0].exam_title
            elif len(exams) == 1:
                draft.exam_id = exams[0].exam_id
                draft.name = exams[0].exam_title
            if draft.exam_id is None:
                if not exams:
                    return BrainActionResult(answer="İmtahan nəticəsi yoxdur.", spoken_text="Nəticə yoxdur.")
                draft.stage = "exam"
                return _ask(_PREFIX, draft, "Hansı imtahan?", "İmtahan?", [f"{ex.exam_title} №{ex.exam_id}" for ex in exams[:6]])
            return None
        pick = "" if draft.role in {"course_card", "tix_card"} and pending is None else (raw if pending is None or draft.stage == "exam" else "")
        exam, ask = await _pick_exam(db, user, draft, pick, _PREFIX, "Hansı imtahan?")
        return ask
    if need == "course" and draft.course_id is None:
        return await _need_course(db, user, draft, raw if pending is None or draft.stage == "course" else "", _PREFIX, "Hansı kurs?")
    catalog = {
        "student": (Student, lambda r: r.full_name, "student_id", "Şagird"),
        "post": (ContentPost, lambda r: r.title, "order_id", "Xəbər"),
        "ticket": (ExamTicket, lambda r: r.title, "order_id", "Bilet"),
        "session": (ExamSession, lambda r: r.title, "order_id", "Sessiya"),
        "bankq": (BankQuestion, lambda r: (r.stem or "")[:40], "order_id", "Bank sualı"),
        "material": (AiBrainMaterial, lambda r: r.title, "order_id", "Material"),
        "topic": (AiBrainTopic, lambda r: r.topic_title, "order_id", "Mövzu"),
        "book": (AiBrainBook, lambda r: r.title, "order_id", "Dərslik"),
        "test": (AiBrainTest, lambda r: r.title, "order_id", "Test"),
        "sample": (AiBrainSample, lambda r: r.title, "order_id", "Nümunə"),
        "set": (AiBrainSet, lambda r: r.title, "order_id", "Dəst"),
        "reward": (BonusReward, lambda r: r.title, "order_id", "Bonus"),
        "rule": (BonusRule, lambda r: r.name, "order_id", "Qayda"),
        "etype": (ExamType, lambda r: r.label, "order_id", "İmtahan növü"),
        "formula": (ScoringFormulaPreset, lambda r: r.label, "order_id", "Formula"),
        "profile": (ExamScoringProfile, lambda r: r.name, "order_id", "Profil"),
        "subject": (BankSubject, lambda r: r.name, "order_id", "Fənn"),
        "stock": (AnswerSheetStock, lambda r: r.name, "order_id", "Stok"),
        "preset": (AnswerSheetLayoutPreset, lambda r: r.name, "order_id", "Şablon"),
        "program": (CertificateProgram, lambda r: r.name, "program_id", "Proqram"),
        "pack": (ExamTopicPack, lambda r: r.title, "order_id", "Paket"),
        "source": (AiBrainSource, lambda r: r.name, "order_id", "Mənbə"),
        "region": (Region, lambda r: r.name, "order_id", "Bölgə"),
        "area": (Area, lambda r: r.name, "order_id", "Ərazi"),
        "venue": (ExamVenue, lambda r: r.name, "order_id", "Məkan"),
        "scan": (ScanSession, lambda r: f"Skan {r.id}", "order_id", "Partiya"),
        "task": (EssayTaskAssignment, lambda r: f"Tapşırıq {r.id}", "order_id", "Tapşırıq"),
        "award": (StudentBonusAward, lambda r: f"Bonus {r.id}", "order_id", "Bonus"),
        "listing": (CourseExamListing, lambda r: f"Siyahı {r.id}", "order_id", "Siyahı"),
        "offer": (BookletCourseOffer, lambda r: f"Təklif {r.id}", "order_id", "Təklif"),
        "catalog": (BookletCatalogItem, lambda r: r.title, "order_id", "Kataloq"),
        "entitlement": (BookletCourseEntitlement, lambda r: f"Hüquq {r.id}", "order_id", "Hüquq"),
        "border": (BookletOrder, lambda r: f"Sifariş {r.id}", "order_id", "Sifariş"),
        "attempt": (ExamAttempt, lambda r: f"Cəhd {r.id}", "order_id", "Cəhd"),
        "comment": (ContentPostComment, lambda r: (r.body or "")[:40], "order_id", "Şərh"),
        "payment": (PaymentIntent, lambda r: r.public_id, "order_id", "Ödəniş"),
        "application": (ExamSaleApplication, lambda r: f"Müraciət {r.id}", "order_id", "Müraciət"),
        "marker": (MarkerProfile, lambda r: f"Marker {r.id}", "user_id", "Marker"),
        "essayop": (EssayOperatorPermission, lambda r: f"Operator {r.id}", "user_id", "Operator"),
        "staff": (User, lambda r: r.full_name, "user_id", "İşçi"),
        "cert": (Certificate, lambda r: r.code, "order_id", "Sertifikat"),
    }
    if need == "qnum" and draft.from_q is None:
        num = re.search(r"\b(\d{1,3})\b", text)
        if pending is not None and draft.stage == "qnum" and num:
            draft.from_q = int(num.group(1))
        else:
            draft.stage = "qnum"
            return _ask(_PREFIX, draft, "Sual nömrəsini yazın.", "Sual?", ["Ləğv et"])
        return None
    if need == "testq" and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == int(draft.order_id)).order_by(AiBrainTestQuestion.order_no))).all())
        num = re.search(r"\b(\d{1,3})\b", text)
        hit = next((r for r in items if num and (r.order_no == int(num.group(1)) or r.id == int(num.group(1)))), None) if pending is not None and draft.stage == "item" else None
        if hit:
            draft.student_id = hit.id
        elif len(items) == 1:
            draft.student_id = items[0].id
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Testdə sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "item"
            return _ask(_PREFIX, draft, "Hansı test sualı?", "Sual?", [f"Sual №{r.order_no}" for r in items[:6]])
        return None
    if need == "setitem" and draft.student_id is None:
        items = list((await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == int(draft.order_id)).order_by(AiBrainSetItem.number))).all())
        num = re.search(r"\b(\d{1,3})\b", text)
        hit = next((r for r in items if num and (r.number == int(num.group(1)) or r.id == int(num.group(1)))), None) if pending is not None and draft.stage == "item" else None
        if hit:
            draft.student_id = hit.id
        elif len(items) == 1:
            draft.student_id = items[0].id
        if draft.student_id is None:
            if not items:
                return BrainActionResult(answer="Dəstdə sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "item"
            return _ask(_PREFIX, draft, "Hansı dəst sualı?", "Sual?", [f"Sual №{r.number}" for r in items[:6]])
        return None
    if need == "note" and draft.order_id is None:
        rows = list((await db.scalars(select(StudentNotification).where(StudentNotification.user_id == user.id, StudentNotification.is_read.is_(False)).order_by(StudentNotification.id.desc()).limit(20))).all())
        hits = _pick_hits(rows, raw if pending is None or draft.stage == "note" else "", lambda r: r.title)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Oxunmamış bildiriş yoxdur.", spoken_text="Bildiriş yoxdur.")
            draft.stage = "note"
            return _ask(_PREFIX, draft, "Hansı bildiriş oxunsun?", "Bildiriş?", [f"{r.title} №{r.id}" for r in rows[:6]])
        return None
    if need == "order" and draft.order_id is None:
        q = select(TicketOrder).where(TicketOrder.status == TicketOrderStatus.CONFIRMED)
        if draft.course_id:
            q = q.join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id).where(ExamTicket.course_id == int(draft.course_id))
        elif user.role == UserRole.STUDENT:
            q = q.where((TicketOrder.student_id == user.linked_student_id) | (TicketOrder.buyer_email == user.email))
        elif user.role != UserRole.ADMIN:
            ids = [c.id for c in await _courses(db, user)]
            q = q.join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id).where(ExamTicket.course_id.in_(ids or [-1]))
        rows = list((await db.scalars(q.order_by(TicketOrder.id.desc()).limit(20))).all())
        hits = _pick_hits(rows, raw if pending is None or draft.stage == "order" else "", lambda r: r.buyer_name)
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].buyer_name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].buyer_name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Satılmış bilet yoxdur.", spoken_text="Bilet yoxdur.")
            draft.stage = "order"
            return _ask(_PREFIX, draft, "Hansı bilet?", "Bilet?", [f"{r.buyer_name} №{r.id}" for r in rows[:6]])
        return None
    if need not in catalog:
        return None
    model, label, field, title = catalog[need]
    if getattr(draft, field) is not None:
        return None
    rows = await _rows(db, model)
    if need == "staff":
        rows = [r for r in rows if r.role in (UserRole.MANAGER, UserRole.OPERATOR, UserRole.ADMIN) and r.deleted_at is None]
    if need == "cert" and user.role == UserRole.STUDENT:
        rows = [r for r in rows if r.student_id == user.linked_student_id]
    if need == "attempt" and user.role == UserRole.STUDENT:
        rows = [r for r in rows if r.user_id == user.id]
    if need == "marker":
        if len(rows) == 1:
            draft.user_id = rows[0].id
            return None
    hits = _pick_hits(rows, raw if pending is None or draft.stage == need else "", label)
    if len(hits) == 1:
        setattr(draft, field, hits[0].id)
        draft.name = label(hits[0])
    elif len(rows) == 1:
        setattr(draft, field, rows[0].id)
        draft.name = label(rows[0])
    if getattr(draft, field) is None:
        if not rows:
            return BrainActionResult(answer=f"{title} yoxdur.", spoken_text=f"{title} yoxdur.")
        draft.stage = need
        return _ask(_PREFIX, draft, f"Hansı {title.lower()}?", f"{title}?", [f"{label(r)} №{r.id}" for r in rows[:6]])
    return None


def _take_value(draft: RestDraft, text: str, pending, kind: str):
    if kind == "none":
        return True
    if kind == "secret" and draft.password:
        return True
    if kind != "secret" and draft.body is not None:
        return True
    if pending is None or draft.stage != "value":
        return False
    raw = text.strip()
    if not raw:
        return False
    if kind == "secret":
        draft.password = raw[:128]
        return True
    if kind == "bool":
        flag = _bool(raw)
        if flag is None:
            return False
        draft.body = "1" if flag else "0"
        return True
    if kind == "int":
        hit = re.search(r"-?\d+", raw)
        if not hit:
            return False
        draft.body = hit.group(0)
        return True
    if kind == "float":
        hit = re.search(r"-?\d+(?:[.,]\d+)?", raw.replace(",", "."))
        if not hit:
            return False
        draft.body = hit.group(0)
        return True
    if kind == "time":
        dt = _parse_baku(raw)
        if dt is None:
            return False
        draft.body = dt.isoformat()
        return True
    draft.body = raw[:4000]
    return True


async def try_gap_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user, _PREFIX)
    norm = norm_az(text)
    spec = _spec(pending.role) if pending is not None and pending.role else _match(norm)
    if pending is None and spec is None:
        return None
    if spec is None:
        return None
    if spec[0] in {"note_see", "seas_see", "cert_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] == "onl_see" and user.role not in (UserRole.STUDENT, UserRole.ADMIN):
        return BrainActionResult(answer="Onlayn cəhdə şagird və ya administrator baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] == "bk_top" and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Dərslik mövzularına administrator baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"mkt_see", "chk_see", "apl_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"ast_see", "att_see", "fin_see", "map_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] == "home_see" and user.role in (UserRole.STUDENT, UserRole.TEACHER):
        return BrainActionResult(answer="İdarə panelinə işçi baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"bon_see", "mov_see", "prf_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"b2c_see", "psh_see", "act_see", "bk_see", "set_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] == "rwd_see" and user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonus mükafatlarına administrator və ya menecer baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] == "tpk_see" and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Mövzu paketlərinə işçi baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"unr_see", "chat_see", "mcex_see", "onls_see", "oacc_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"hard_see", "csov_see", "atix_see", "free_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"opsl_see", "oact_see"} and user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operator məlumatına administrator və ya menecer baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"csl_see", "kas_see", "ctix_see", "bord_see", "sess_see", "cex_see", "cstu_see", "plat_see", "ess_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"usr_see", "eop_see", "ait_see", "aitq_see", "samp_see", "src_see", "aim_see", "aitp_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"bnote_see", "bsum_see", "card_see", "subj_see", "bankq_see", "mark_see", "task_see", "aiov_see", "appr_see", "oqf_see", "pub_see", "stk_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"stor_see", "scanm_see", "pushs_see", "nws_see", "pric_see", "scou_see", "bcat_see", "boff_see", "b2cl_see", "b2ca_see", "atlg_see", "acso_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] == "cab_see" and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"bsts_see", "scns_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"form_see", "smap_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"cpex_see", "fmla_see", "etyp_see", "integ_see", "asht_see", "listn_see", "appl_see", "cver_see", "bres_see", "akey_see", "wtxn_see", "elig_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"pubx_see", "expr_see", "sets_see", "setd_see", "setf_see", "srcq_see", "smpc_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"sctl_see", "sctd_see", "nprf_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"brul_see", "bawd_see", "oprs_see", "opsd_see", "crst_see", "moff_see"} and user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bu baxış administrator və ya menecer üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"crls_see", "crdt_see", "exls_see", "exdt_see", "ssdt_see", "adst_see", "adsx_see", "adsp_see", "cssx_see", "cssp_see", "scdt_see", "srdt_see", "grsm_see", "grit_see", "grdt_see", "baud_see", "scrl_see", "cscp_see", "regn_see", "area_see", "venu_see", "cfre_see", "finl_see", "oqcr_see", "oqex_see", "mtls_see", "mtdt_see", "etyd_see", "shtd_see", "stkd_see", "cord_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"retn_see", "dimm_see", "knws_see", "aavl_see", "abnk_see", "atsrc_see", "atop_see", "egrn_see"} and user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Bu baxış administrator üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] == "tchr_see" and user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Müəllim siyahısına administrator və ya menecer baxa bilər.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"mktd_see", "mkcp_see", "tixs_see"} and user.role != UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış şagird üçündür.", spoken_text="İcazə yoxdur.")
    if spec[0] in {"rsum_see", "hist_see", "scpd_see", "fdet_see", "ldet_see", "lprc_see", "appd_see", "cgrn_see", "fmtp_see", "omrt_see", "shuu_see", "pthm_see"} and user.role == UserRole.STUDENT:
        return BrainActionResult(answer="Bu baxış işçi üçündür.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Yazı dayandırıldı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "beli deyis", "beli et", "yaz", "deyis", "et"):
        return await _write(db, user, pending)
    draft = pending or RestDraft(role=spec[0], stage="value")
    draft.role = spec[0]
    if pending is None:
        _sx(draft, phrase=norm)
    for need in [n for n in spec[2].split(",") if n]:
        ask = await _need(db, user, draft, text, pending, need)
        if ask:
            return ask
        picked = {
            "exam": draft.exam_id,
            "course": draft.course_id,
            "student": draft.student_id,
            "program": draft.program_id,
            "pack": draft.order_id,
            "session": draft.order_id,
            "ticket": draft.order_id,
            "qnum": draft.from_q,
        }.get(need)
        if picked is not None:
            _sx(draft, **{need: picked})
        if need == "exam" and spec[0] == "course_card" and draft.exam_id and draft.course_id is None:
            exam_row = await db.get(Exam, int(draft.exam_id))
            if exam_row is not None and exam_row.course_id:
                draft.course_id = int(exam_row.course_id)
        if need == "pack" and "session" in spec[2]:
            draft.order_id = None
    if spec[0] in {"poster_png", "poster_story"} and user.role not in (UserRole.ADMIN, UserRole.STUDENT) and draft.course_id is None:
        ask = await _need_course(db, user, draft, text if pending is None or draft.stage == "course" else "", _PREFIX, "Hansı kurs?")
        if ask:
            return ask
    if spec[0] in {"bkl_pdf", "bkl_2c", "bkl_2cd", "bkl_cover", "booklet_docx", "bkl_html", "html_doc", "bkl_doc", "bkl_dim"} and draft.exam_id and not draft.body:
        from app.services.booklet_layout_spec import resolve_booklet_config

        exam_row = await db.get(Exam, int(draft.exam_id))
        variants = list(resolve_booklet_config(dict(exam_row.grading_config or {}) if exam_row else {}).get("variants") or ["A"])
        hit = re.search(r"\bvariant\s*([a-d])\b", norm_az(text))
        if hit and hit.group(1).upper() in variants:
            draft.body = hit.group(1).upper()
        elif pending is not None and draft.stage == "value":
            letter = text.strip().upper()[:1]
            if letter in variants:
                draft.body = letter
        elif len(variants) == 1:
            draft.body = variants[0]
        if not draft.body:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı variant?", "Variant?", variants[:6])
    if spec[0] == "bkl_doc" and draft.exam_id and draft.body and not _x(draft).get("fmt"):
        phrase = str(_x(draft).get("phrase") or "")
        answering = pending is not None and draft.stage == "value"
        n = norm_az(text)
        if "pdf" in phrase and re.search(r"word|docx", phrase):
            if answering and re.search(r"word|docx", n):
                _sx(draft, fmt="word")
            elif answering and "pdf" in n:
                _sx(draft, fmt="pdf")
            else:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "PDF və ya Word?", "Növ?", ["PDF", "Word"])
        else:
            _sx(draft, fmt="word" if re.search(r"word|docx", phrase) else "pdf")
    if spec[0] in {"bkl_doc", "bkl_dim", "bkl_2cd", "html_doc"} and draft.exam_id and draft.body and "inst" not in _x(draft):
        answering = pending is not None and draft.stage == "value"
        parsed = _doc_fields(text) if answering else None
        if parsed is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Müəssisə, imtahan kodu, müddət, qeyd 1, qeyd 2 yazın. Standart üçün standart yazın.", "Parametr?", ["Standart"])
        _sx(draft, **parsed)
    if spec[0] == "sheet_old" and draft.exam_id and not draft.body:
        rows = list((await db.scalars(select(AnswerSheetTemplate).where(AnswerSheetTemplate.exam_id == int(draft.exam_id), AnswerSheetTemplate.is_draft.is_(False), AnswerSheetTemplate.pdf_path.is_not(None)).order_by(AnswerSheetTemplate.id.desc()).limit(12))).all())
        raw = text.strip()
        num = re.search(r"\b(\d+)\b", raw)
        hit = next((r for r in rows if (num and r.id == int(num.group(1))) or raw == (r.sheet_uuid or "") or ((r.sheet_uuid or "").startswith(raw) and len(raw) >= 6)), None) if pending is not None and draft.stage == "value" else None
        if hit:
            draft.body = hit.sheet_uuid
        elif len(rows) == 1:
            draft.body = rows[0].sheet_uuid
        if not draft.body:
            if not rows:
                return BrainActionResult(answer="Köhnə cavab kartı yoxdur.", spoken_text="Kart yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı köhnə kart?", "Kart?", [f"Kart №{r.id}" for r in rows[:6]])
    if spec[0] == "bound_pdf" and draft.exam_id:
        exam_row = await db.get(Exam, int(draft.exam_id))
        if exam_row is None or not exam_row.stock_sheet_id:
            return BrainActionResult(answer="Bu imtahana bağlı stok kartı yoxdur.", spoken_text="Stok yoxdur.")
    if spec[0] in {"brain_pdf", "brain_docx"}:
        if user.role != UserRole.ADMIN:
            return BrainActionResult(answer="AI Beyni kitabçasını administrator hazırlaya bilər.", spoken_text="İcazə yoxdur.")
        if not _x(draft).get("questions"):
            stored = await _last_brainq(db, user)
            questions = list((stored or {}).get("questions") or [])
            picked = _pick_brain(questions, str(_x(draft).get("phrase") or ""))
            if not picked:
                return BrainActionResult(answer="Əvvəl AI Beyni sualları yaradın.", spoken_text="Sual yoxdur.")
            _sx(draft, questions=picked, exam_kind=str((stored or {}).get("kind") or "buraxilis_9"))
    if spec[0] == "crs_covers" and draft.course_id and re.search(r"sinif|bolme|suzgec", str(_x(draft).get("phrase") or "")):
        phrase = str(_x(draft).get("phrase") or "")
        answering = pending is not None and draft.stage == "value"
        n = norm_az(text)
        if "grade" not in _x(draft):
            grade = _cover_grade(phrase) or (_cover_grade(n) if answering else None) or (int(n) if answering and re.fullmatch(r"([1-9]|1[01])", n) else None)
            if grade is None and answering and re.search(r"hamisi|butun", n):
                grade = 0
            if grade is None and re.search(r"sinif|suzgec", phrase):
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı sinif? Hamısı üçün hamısı yazın.", "Sinif?", ["Hamısı", "Ləğv et"])
            _sx(draft, grade=grade or 0)
        if "section" not in _x(draft):
            section = _cover_section(phrase) or (_cover_section(n) if answering else None)
            if section is None and answering and re.search(r"hamisi|butun", n):
                section = ""
            if section is None and re.search(r"bolme|suzgec", phrase):
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı bölmə? Azərbaycan, rus və ya hamısı.", "Bölmə?", ["Azərbaycan", "Rus", "Hamısı"])
            _sx(draft, section=section or "")
    if spec[0] in {"sold_pdf", "sold_xlsx", "sold_f"} and user.role != UserRole.ADMIN and draft.course_id is None:
        ask = await _need_course(db, user, draft, text if pending is None or draft.stage == "course" else "", _PREFIX, "Hansı kurs?")
        if ask:
            return ask
    if spec[0] == "sold_f":
        phrase = str(_x(draft).get("phrase") or "")
        answering = pending is not None and draft.stage == "value"
        n = norm_az(text)
        if not _x(draft).get("fmt"):
            if "pdf" in phrase and "excel" in phrase:
                if answering and "excel" in n:
                    _sx(draft, fmt="excel")
                elif answering and "pdf" in n:
                    _sx(draft, fmt="pdf")
                else:
                    draft.stage = "value"
                    return _ask(_PREFIX, draft, "PDF və ya Excel?", "Növ?", ["PDF", "Excel"])
            else:
                _sx(draft, fmt="excel" if "excel" in phrase else "pdf")
        if "grade" not in _x(draft):
            grade = _cover_grade(phrase) or (_cover_grade(n) if answering else None) or (int(n) if answering and re.fullmatch(r"([1-9]|1[01])", n) else None)
            if grade is None and answering and re.search(r"hamisi|butun", n):
                grade = 0
            if grade is None:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı sinif? Hamısı üçün hamısı yazın.", "Sinif?", ["Hamısı", "Ləğv et"])
            _sx(draft, grade=grade or 0)
        if "section" not in _x(draft):
            section = _cover_section(phrase) or (_cover_section(n) if answering else None)
            if section is None and answering and re.search(r"hamisi|butun", n):
                section = ""
            if section is None:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı bölmə? Azərbaycan, rus və ya hamısı.", "Bölmə?", ["Azərbaycan", "Rus", "Hamısı"])
            _sx(draft, section=section or "")
        if "category" not in _x(draft) and re.search(r"kateqoriya|buraxilis|blok|monitorinq", phrase):
            category = _sale_category(phrase) or (_sale_category(n) if answering else None)
            if category is None and answering and re.search(r"hamisi|butun", n):
                category = ""
            if category is None:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı kateqoriya? Hamısı üçün hamısı yazın.", "Kateqoriya?", ["Hamısı", "Buraxılış", "Blok"])
            _sx(draft, category=category or "")
        if "language" not in _x(draft) and re.search(r"xarici|\bdil\b|ingilis|alman|fransiz", phrase):
            language = _sale_lang(phrase) or (_sale_lang(n) if answering else None)
            if language is None and answering and re.search(r"hamisi|butun", n):
                language = ""
            if language is None:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı xarici dil? Hamısı üçün hamısı yazın.", "Dil?", ["Hamısı", "İngilis", "Alman"])
            _sx(draft, language=language or "")
        if "search" not in _x(draft) and re.search(r"axtar", phrase):
            if answering and text.strip():
                _sx(draft, search="" if re.search(r"hamisi|butun", n) else text.strip()[:120])
            else:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Axtarış sözünü yazın. Hamısı üçün hamısı yazın.", "Axtarış?", ["Hamısı"])
    if spec[0] in {"qc_pdf", "qc_prt"} and draft.exam_id:
        exam_row = await db.get(Exam, int(draft.exam_id))
        if exam_row is None or not _ready_card_name(exam_row):
            return BrainActionResult(answer="Bu imtahanın hazır kartı yoxdur.", spoken_text="Kart yoxdur.")
        if re.search(r"sessiya", str(_x(draft).get("phrase") or "")) and "session" not in _x(draft):
            rows = list((await db.scalars(select(ExamSession).order_by(ExamSession.id.desc()).limit(12))).all())
            answering = pending is not None and draft.stage == "value"
            n = norm_az(text)
            num = re.search(r"\b(\d+)\b", text)
            hit = next((r for r in rows if (num and r.id == int(num.group(1))) or n in norm_az(r.title)), None) if answering else None
            if hit:
                _sx(draft, session=hit.id)
            elif answering and re.search(r"hamisi|butun|yox", n):
                _sx(draft, session=0)
            elif len(rows) == 1:
                _sx(draft, session=rows[0].id)
            if "session" not in _x(draft):
                if not rows:
                    _sx(draft, session=0)
                else:
                    draft.stage = "value"
                    return _ask(_PREFIX, draft, "Hansı sessiya? Hamısı üçün hamısı yazın.", "Sessiya?", [f"{r.title} №{r.id}" for r in rows[:6]] + ["Hamısı"])
    if spec[0] in {"adm_fcsv", "crs_fcsv"}:
        ask = await _csv_filters(db, user, draft, text, pending, spec[0])
        if ask:
            return ask
    if spec[0] in {"af_html", "af_look", "af_brand"} and draft.order_id and "theme" not in _x(draft) and spec[0] != "af_brand":
        answering = pending is not None and draft.stage == "value"
        theme = _poster_theme(text) if answering or pending is None else None
        if theme is None and answering and re.search(r"standart|hamisi", norm_az(text)):
            theme = ""
        if theme is None and spec[0] == "af_html" and not re.search(r"dizayn|tema", str(_x(draft).get("phrase") or "")):
            theme = ""
        if theme is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı dizayn? Standart üçün standart yazın.", "Dizayn?", ["Standart", "Yaşıl və Qızılı", "Klassik Mavi"])
        _sx(draft, theme=theme)
        if spec[0] == "af_look" or "qeyd" in str(_x(draft).get("phrase") or ""):
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Qeydi yazın. Boş üçün boş yazın.", "Qeyd?", ["Boş"])
    if spec[0] in {"af_html", "af_look"} and draft.order_id and "theme" in _x(draft) and "note" not in _x(draft):
        answering = pending is not None and draft.stage == "value"
        if answering:
            _sx(draft, note="" if re.search(r"bos|standart|yox", norm_az(text)) else text.strip()[:300])
        elif spec[0] == "af_html" and "qeyd" not in str(_x(draft).get("phrase") or ""):
            _sx(draft, note="")
        else:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Qeydi yazın. Boş üçün boş yazın.", "Qeyd?", ["Boş"])
    if spec[0] == "html_doc" and draft.exam_id and draft.body and "inst" in _x(draft) and "cols" not in _x(draft):
        answering = pending is not None and draft.stage == "value"
        n = norm_az(text)
        cols = 2 if answering and re.search(r"\b2\b|iki", n) else 1 if answering and re.search(r"\b1\b|bir", n) else None
        if cols is None and re.search(r"\b2\b|iki", str(_x(draft).get("phrase") or "")):
            cols = 2
        if cols is None and not re.search(r"sutun", str(_x(draft).get("phrase") or "")):
            cols = 1
        if cols is None:
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Neçə sütun? 1 və ya 2.", "Sütun?", ["1", "2"])
        _sx(draft, cols=cols)
    if spec[0] == "as_img" and draft.order_id is None:
        rows = list((await db.scalars(select(AiBrainAsset).where(AiBrainAsset.kind == "image").order_by(AiBrainAsset.id.desc()).limit(20))).all())
        num = re.search(r"\b(\d+)\b", text)
        hit = next((r for r in rows if num and r.id == int(num.group(1))), None) if pending is not None and draft.stage == "asset" else None
        if hit:
            draft.order_id = hit.id
            draft.name = hit.title or f"Şəkil {hit.id}"
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title or f"Şəkil {rows[0].id}"
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Çıxarılmış şəkil yoxdur.", spoken_text="Şəkil yoxdur.")
            draft.stage = "asset"
            return _ask(_PREFIX, draft, "Hansı çıxarılmış şəkil?", "Şəkil?", [f"{r.title or 'Şəkil'} №{r.id}" for r in rows[:6]])
    if spec[0] == "png_exam" and draft.exam_id and draft.order_id is None:
        exam_row = await db.get(Exam, int(draft.exam_id))
        if exam_row is not None and exam_row.answer_sheet_preset_id:
            draft.order_id = int(exam_row.answer_sheet_preset_id)
        elif exam_row is not None:
            rows = list((await db.scalars(select(AnswerSheetLayoutPreset).order_by(AnswerSheetLayoutPreset.id.desc()).limit(12))).all())
            num = re.search(r"\b(\d+)\b", text)
            hit = next((r for r in rows if (num and r.id == int(num.group(1))) or norm_az(text) in norm_az(r.name)), None) if pending is not None and draft.stage == "value" else None
            if hit:
                draft.order_id = hit.id
            elif len(rows) == 1:
                draft.order_id = rows[0].id
            if draft.order_id is None:
                if not rows:
                    return BrainActionResult(answer="Cavab kartı şablonu yoxdur.", spoken_text="Şablon yoxdur.")
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı şablon?", "Şablon?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if spec[0] in {"skn_img", "rev_scan", "rd_see", "ess_see", "srdt_see"} and not draft.body:
        q = select(ScanResult).order_by(ScanResult.id.desc()).limit(20)
        if spec[0] == "rev_scan" and draft.exam_id:
            q = select(ScanResult).join(ScanSession, ScanResult.session_id == ScanSession.id).where(ScanSession.exam_id == int(draft.exam_id)).order_by(ScanResult.id.desc()).limit(20)
        if user.role == UserRole.STUDENT and user.linked_student_id:
            q = q.where(ScanResult.student_id == int(user.linked_student_id))
        rows = list((await db.scalars(q)).all())
        num = re.search(r"\b(\d+)\b", text)
        hit = next((r for r in rows if num and r.id == int(num.group(1))), None) if pending is not None and draft.stage == "value" else None
        if hit:
            draft.body = str(hit.id)
        elif len(rows) == 1:
            draft.body = str(rows[0].id)
        if not draft.body:
            if not rows:
                return BrainActionResult(answer="Skan nəticəsi yoxdur.", spoken_text="Nəticə yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı skan nəticəsi?", "Nəticə?", [f"Nəticə №{r.id}" for r in rows[:6]])
    if spec[0] == "chat_see" and not draft.body:
        rows = list((await db.scalars(select(Question).order_by(Question.id.desc()).limit(20))).all())
        num = re.search(r"\b(\d+)\b", text)
        hit = next((r for r in rows if num and r.id == int(num.group(1))), None) if pending is not None and draft.stage == "value" else None
        if hit:
            draft.body = str(hit.id)
            draft.name = (hit.stem or "")[:40]
        elif len(rows) == 1:
            draft.body = str(rows[0].id)
            draft.name = (rows[0].stem or "")[:40]
        if not draft.body:
            if not rows:
                return BrainActionResult(answer="Sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı sual?", "Sual?", [f"Sual №{r.id}" for r in rows[:6]])
    if spec[0] == "mcex_see" and draft.course_id is None:
        from app.routers.course_exam_sales import marketplace_courses

        rows = await marketplace_courses(None, None, None, db, user)
        pick = text.strip() if pending is None or draft.stage == "value" else ""
        hits = [r for r in rows if f"{r.course_name} №{r.course_id}" == pick] or [r for r in rows if pick and norm_az(r.course_name) in norm_az(pick)]
        if len(hits) == 1:
            draft.course_id = int(hits[0].course_id)
            draft.name = str(hits[0].course_name)
        elif len(rows) == 1:
            draft.course_id = int(rows[0].course_id)
            draft.name = str(rows[0].course_name)
        if draft.course_id is None:
            if not rows:
                draft.course_id = 0
            else:
                draft.stage = "value"
                return _ask(_PREFIX, draft, "Hansı kurs?", "Kurs?", [f"{r.course_name} №{r.course_id}" for r in rows[:6]])
    if spec[0] == "form_see" and draft.exam_id is None:
        from app.routers.student_self_check import list_self_check_exams

        data = await list_self_check_exams(user, db)
        rows = list((data or {}).get("exams") or [])
        pick = text.strip() if pending is None or draft.stage == "value" else ""
        hits = [r for r in rows if f"{r.get('title')} №{r.get('exam_id')}" == pick] or [r for r in rows if pick and norm_az(str(r.get("title") or "")) in norm_az(pick)]
        if len(hits) == 1:
            draft.exam_id = int(hits[0]["exam_id"])
            draft.name = str(hits[0].get("title") or "")
        elif len(rows) == 1:
            draft.exam_id = int(rows[0]["exam_id"])
            draft.name = str(rows[0].get("title") or "")
        if draft.exam_id is None:
            if not rows:
                return BrainActionResult(answer="Özünü yoxlama imtahanı yoxdur.", spoken_text="İmtahan yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı imtahan?", "İmtahan?", [f"{r.get('title')} №{r.get('exam_id')}" for r in rows[:6]])
    if spec[0] == "oacc_see" and draft.exam_id is None:
        rows = list((await db.scalars(select(Exam).where(Exam.is_active.is_(True), Exam.delivery_mode.in_(("online", "hybrid"))).order_by(Exam.id.desc()).limit(20))).all())
        pick = text.strip() if pending is None or draft.stage == "value" else ""
        hits = [r for r in rows if f"{r.title} №{r.id}" == pick] or [r for r in rows if pick and norm_az(r.title) in norm_az(pick)]
        if len(hits) == 1:
            draft.exam_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.exam_id = rows[0].id
            draft.name = rows[0].title
        if draft.exam_id is None:
            if not rows:
                return BrainActionResult(answer="Onlayn imtahan yoxdur.", spoken_text="İmtahan yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı imtahan?", "İmtahan?", [f"{r.title} №{r.id}" for r in rows[:6]])
    if spec[0] == "oact_see" and draft.course_id and draft.user_id is None:
        op_ids = list((await db.scalars(select(CourseOperator.operator_user_id).where(CourseOperator.course_id == int(draft.course_id)))).all())
        rows = list((await db.scalars(select(User).where(User.id.in_(op_ids or [-1]), User.deleted_at.is_(None)).order_by(User.id))).all())
        pick = text.strip() if pending is not None and draft.stage == "value" else ""
        hits = [r for r in rows if f"{r.full_name} №{r.id}" == pick] or [r for r in rows if pick and norm_az(r.full_name or "") in norm_az(pick)]
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.name = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Operator yoxdur.", spoken_text="Operator yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı operator?", "Operator?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    if spec[0] == "opsd_see" and draft.course_id and draft.user_id is None:
        op_ids = list((await db.scalars(select(CourseOperator.operator_user_id).where(CourseOperator.course_id == int(draft.course_id)))).all())
        rows = list((await db.scalars(select(User).where(User.id.in_(op_ids or [-1]), User.deleted_at.is_(None)).order_by(User.id))).all())
        pick = text.strip() if pending is not None and draft.stage == "value" else ""
        hits = [r for r in rows if f"{r.full_name} №{r.id}" == pick] or [r for r in rows if pick and norm_az(r.full_name or "") in norm_az(pick)]
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.name = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Operator yoxdur.", spoken_text="Operator yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı operator?", "Operator?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    if spec[0] == "sctd_see" and draft.exam_id is None:
        from app.routers.student_marketplace import list_student_exams

        rows = list(await list_student_exams(None, None, None, None, None, None, None, db, user) or [])
        pick = text.strip() if pending is None or draft.stage == "value" else ""
        hits = [r for r in rows if f"{getattr(r, 'title', '')} №{getattr(r, 'id', '')}" == pick] or [r for r in rows if pick and norm_az(str(getattr(r, "title", "") or "")) in norm_az(pick)]
        if len(hits) == 1:
            draft.exam_id = int(hits[0].id)
            draft.name = str(hits[0].title or "")
        elif len(rows) == 1:
            draft.exam_id = int(rows[0].id)
            draft.name = str(rows[0].title or "")
        if draft.exam_id is None:
            if not rows:
                return BrainActionResult(answer="Kataloq imtahanı yoxdur.", spoken_text="İmtahan yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı imtahan?", "İmtahan?", [f"{r.title} №{r.id}" for r in rows[:6]])
    if spec[0] == "grdt_see" and draft.exam_id and not draft.body:
        from app.routers.essay_grading import list_items

        data = await list_items(int(draft.exam_id), None, False, False, db, user)
        rows = list(getattr(data, "items", None) or [])
        pick = text.strip() if pending is not None and draft.stage == "value" else ""
        hits = [r for r in rows if f"{getattr(r, 'item_id', '')}" == pick or f"Sual {getattr(r, 'question_number', '')} №{getattr(r, 'item_id', '')}" == pick] or [r for r in rows if pick and pick in str(getattr(r, "item_id", ""))]
        if len(hits) == 1:
            draft.body = str(hits[0].item_id)
            draft.name = str(hits[0].item_id)
        elif len(rows) == 1:
            draft.body = str(rows[0].item_id)
            draft.name = str(rows[0].item_id)
        if not draft.body:
            if not rows:
                return BrainActionResult(answer="Yoxlama sualı yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı sual?", "Sual?", [f"Sual {getattr(r, 'question_number', '')} №{getattr(r, 'item_id', '')}" for r in rows[:6]])
    if spec[0] == "mktd_see" and draft.course_id is None:
        from app.routers.course_exam_sales import marketplace_courses

        rows = list(await marketplace_courses(None, None, None, db, user) or [])
        pick = text.strip() if pending is None or draft.stage == "value" else ""
        hits = [r for r in rows if f"{getattr(r, 'course_name', '')} №{getattr(r, 'course_id', '')}" == pick] or [r for r in rows if pick and norm_az(str(getattr(r, "course_name", "") or "")) in norm_az(pick)]
        if len(hits) == 1:
            draft.course_id = int(hits[0].course_id)
            draft.name = str(hits[0].course_name or "")
        elif len(rows) == 1:
            draft.course_id = int(rows[0].course_id)
            draft.name = str(rows[0].course_name or "")
        if draft.course_id is None:
            if not rows:
                return BrainActionResult(answer="Marketpleys kursu yoxdur.", spoken_text="Kurs yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı kurs?", "Kurs?", [f"{r.course_name} №{r.course_id}" for r in rows[:6]])
    if spec[0] == "dev_unreg" and not draft.body:
        devices = list((await db.scalars(select(StudentDevice).where(StudentDevice.user_id == user.id, StudentDevice.is_active.is_(True)).order_by(StudentDevice.id.desc()))).all())
        if pending is not None and draft.stage == "value":
            hit = next((d for d in devices if text.strip() == str(d.id) or text.strip() == d.push_token), None)
            if hit:
                draft.body = hit.push_token
        elif len(devices) == 1:
            draft.body = devices[0].push_token
        if not draft.body:
            if not devices:
                return BrainActionResult(answer="Aktiv cihaz yoxdur.", spoken_text="Cihaz yoxdur.")
            draft.stage = "value"
            return _ask(_PREFIX, draft, "Hansı cihaz çıxsın?", "Cihaz?", [f"Cihaz №{d.id}" for d in devices[:6]])
    if not _take_value(draft, text, pending, spec[3]):
        draft.stage = "value"
        return _ask(_PREFIX, draft, spec[4] or "Dəyəri yazın.", "Dəyər?", ["Ləğv et"])
    draft.stage = "confirm"
    shown = "gizli" if spec[3] == "secret" or spec[0] == "dev_unreg" else ((f"{ {'bk_read': 'dərslik səhifə mətni', 'fmt_page': 'nümunə imtahan səhifəsi'}.get(spec[0])} {draft.body}" if spec[0] in {"bk_read", "fmt_page"} and draft.body else None) or draft.body or draft.name or {
        "sold_f": "süzgəcli satılmış bilet",
        "sold_pdf": "satılmış bilet PDF",
        "sold_xlsx": "bilet alanlar Excel",
        "tpl_xlsx": "cavab açarı şablonu",
        "sess_xlsx": "sessiya cavab açarı",
        "booklet_docx": "sual kitabçası Word",
        "course_card": "kurs cavab kartı",
        "cert_pdf": "sertifikat PDF",
        "bkl_html": "sual kitabçası HTML preview",
        "bkl_doc": "sənəd kitabçası",
        "bkl_dim": "DİM üz qapağı PDF",
        "dz_pdf": "dizayner cavab kartı PDF",
        "bkl_2c": "2 sütunlu sual kitabçası PDF",
        "bkl_pdf": "sual kitabçası PDF",
        "qc_pdf": "imtahan quruluşu hazır kart PDF",
        "bkl_cover": "kitabça üz qapağı PDF",
        "crs_covers": "kurs kitabça üz qapaqları PDF",
        "brain_pdf": "seçilmiş sualların PDF kitabçası",
        "brain_docx": "seçilmiş sualların Word kitabçası",
        "sale_one": "tək satılmış bilet PDF",
        "admit_pdf": "şagird giriş bileti PDF",
        "cert_prev": "sertifikat önizləmə PDF",
        "bound_pdf": "imtahan stok kartı PDF",
        "sheet_get": "hazır cavab kartı PDF",
        "scan_csv": "skan nəticə CSV",
        "scan_json": "skan oxuma JSON",
        "ext_book": "xarici kitabça PDF",
        "acar_csv": "cavab açarı CSV",
        "poster_png": "mövzu afişası PNG",
        "sheet_old": "köhnə cavab kartı PDF",
        "tix_card": "şagird adına cavab kartı",
        "poster_story": "afişa Story PNG",
        "sale_jpg": "tək bilet üz qapağı JPG",
        "adm_csv": "admin bilet satışları CSV",
        "crs_csv": "kurs satışları CSV",
        "set_file": "dəst PDF faylı",
        "admit_jpg": "giriş bileti JPG",
        "set_ok": "dəst yalnız təsdiqlənənlər",
        "adm_fcsv": "süzgəcli admin bilet satışları CSV",
        "crs_fcsv": "süzgəcli kurs satışları CSV",
        "af_html": "mövzu afişası HTML önizləmə",
        "af_look": "seçilmiş dizaynlı mövzu afişası PNG",
        "af_brand": "kurs brendli mövzu afişası",
        "bkl_2cd": "sənəd 2 sütunlu sual kitabçası PDF",
        "html_doc": "sənəd HTML preview",
        "bkv_page": "kurs sual kitabçası qorunan baxış",
        "cov_view": "satılmış bilet üz qapağı baxış",
        "png_exam": "imtahan cavab kartı PNG önizləmə",
        "png_dz": "dizayner canlı PNG önizləmə",
        "skn_img": "skan kart şəkli",
        "pg_img": "dərslik səhifə şəkli",
        "as_img": "dərslikdən çıxarılmış şəkil",
        "ds_img": "dəst sual şəkli",
        "crp_img": "açıq sual kəsim şəkli",
        "rev_scan": "şagird skan cəhdi cavabları",
        "cnt_prev": "məzmun yazısı önbaxış",
        "acq_view": "əldə edilmiş PDF kitabça baxış",
        "ext_look": "xarici kitabça önizləmə",
        "bkl_prt": "kurs sual kitabçası çap",
        "room_prt": "oturacaq siyahısı çap",
        "bk_read": "dərslik səhifə mətni",
        "fmt_page": "nümunə imtahan səhifəsi",
        "bon_open": "bonus material",
        "own_look": "şagirdin öz nəticələri",
        "det_look": "şagird imtahan detalı",
        "crs_res": "kurs şagird nəticələri",
        "nq_look": "nümunə imtahan sualları",
        "pg_list": "dərslik səhifə siyahısı",
        "qc_prt": "imtahan quruluşu hazır kart çap",
        "note_see": "şagird bildirişləri",
        "seas_see": "şagird mövsüm reytinqi",
        "cert_see": "şagirdin öz sertifikatları",
        "rdy_see": "imtahan hazırlığı",
        "dash_see": "imtahan dashboardu",
        "item_see": "imtahan hesabatı sual analizi",
        "rank_see": "imtahan hesabatı reytinqi",
        "onl_see": "onlayn imtahan cəhdi",
        "bk_top": "dərslik mövzuları",
        "over_see": "kurs icmalı",
        "rate_see": "kurs reytinqi",
        "home_see": "idarə paneli",
        "rep_see": "nəticələr icmalı",
        "summ_see": "imtahan hesabatı ümumi",
        "fin_look": "FİN ilə nəticə",
        "ast_see": "dərslik şəkilləri",
        "att_see": "onlayn cəhd siyahısı",
        "scn_see": "skan nəticələri",
        "qst_see": "imtahan sualları",
        "bnk_see": "sual bazası",
        "oq_see": "açıq sual paneli",
        "que_see": "müəllim yoxlama növbəsi",
        "mrk_see": "marker kabineti",
        "fin_see": "maliyyə icmalı",
        "ent_see": "əldə edilmiş kitabça siyahısı",
        "prt_see": "kurs iştirakçı siyahısı",
        "mkt_see": "marketpleys kursları",
        "chk_see": "özünü yoxlama imtahanları",
        "apl_see": "şagird müraciətləri",
        "iss_see": "verilmiş sertifikatlar",
        "map_see": "istifadəçi xəritəsi",
        "bon_see": "şagird bonusları",
        "mov_see": "şagird imtahan mövzuları",
        "tpk_see": "imtahan mövzu paketləri",
        "wal_see": "kurs balansı",
        "opr_see": "kurs operatorları",
        "scr_see": "hesablama profilləri",
        "sht_see": "cavab vərəqi şablonları",
        "sal_see": "bilet satış icmalı",
        "b2c_see": "B2C imtahan satışları",
        "ord_see": "kitabça satış sifarişləri",
        "psh_see": "push bildiriş kampaniyaları",
        "rwd_see": "bonus mükafatları",
        "prf_see": "şagird profili",
        "act_see": "istifadəçi fəaliyyəti",
        "cpg_see": "sertifikat proqramları",
        "cand_see": "sertifikat namizədləri",
        "rd_see": "skan oxunuşu",
        "seat_see": "oturacaq planı",
        "bk_see": "AI beyin dərslik siyahısı",
        "set_see": "AI beyin dəst siyahısı",
        "hard_see": "dərslik çətinlik xülasəsi",
        "unr_see": "şagird oxunmamış bildiriş sayı",
        "chat_see": "şagird sual AI söhbəti",
        "ess_see": "skan esse balları",
        "csov_see": "kurs satış icmalı",
        "csl_see": "kurs satış siyahısı",
        "kas_see": "kassa imtahanları",
        "atix_see": "admin bilet sifarişləri",
        "free_see": "pulsuz bilet icazələri",
        "ctix_see": "kurs biletləri",
        "bord_see": "bilet sifarişləri",
        "sess_see": "imtahan sessiyaları",
        "cex_see": "kurs imtahanları",
        "mcex_see": "marketpleys kurs imtahanları",
        "onls_see": "şagird onlayn sessiyaları",
        "oacc_see": "onlayn imtahan girişi",
        "cstu_see": "kurs şagird siyahısı",
        "opsl_see": "operator satışları",
        "oact_see": "operator fəaliyyəti",
        "plat_see": "platforma imtahanları",
        "bnote_see": "kitabça qeydləri",
        "bsum_see": "kitabça qeydiyyat xülasəsi",
        "card_see": "kurs kart təyinatları",
        "usr_see": "istifadəçilər siyahısı",
        "subj_see": "sual bazası fənləri",
        "bankq_see": "bank sualı",
        "mark_see": "marker siyahısı",
        "eop_see": "esse operatorları",
        "task_see": "açıq sual tapşırıqları",
        "aiov_see": "açıq sual AI icmalı",
        "appr_see": "mərkəzi təsdiq növbəsi",
        "oqf_see": "açıq sual maliyyəsi",
        "pub_see": "nəticə yayım hazırlığı",
        "stk_see": "stok cavab kartları",
        "ait_see": "AI test siyahısı",
        "aitq_see": "AI test sualları",
        "samp_see": "AI nümunə siyahısı",
        "src_see": "AI mənbə siyahısı",
        "aim_see": "AI materialları",
        "aitp_see": "AI mövzuları",
        "cpex_see": "sertifikat proqram imtahanları",
        "fmla_see": "bal formulaları",
        "etyp_see": "imtahan növləri",
        "stor_see": "yaddaş tutumu",
        "scanm_see": "skan yaddaş statistikası",
        "pushs_see": "push statusu",
        "integ_see": "imtahan inteqrasiyaları",
        "asht_see": "imtahan cavab kartı şablonları",
        "listn_see": "kurs imtahan satış listingləri",
        "appl_see": "kurs imtahan müraciətləri",
        "form_see": "özünü yoxlama forması",
        "smap_see": "şagird xəritəsi",
        "cver_see": "sertifikat yoxlaması",
        "bres_see": "kitabça nəticəsi",
        "pric_see": "kurs qiymət xülasəsi",
        "scou_see": "sessiya kursları",
        "nws_see": "xəbərlər siyahısı",
        "akey_see": "cavab açarı",
        "wtxn_see": "kurs balans əməliyyatları",
        "bcat_see": "kitabça satış kataloqu",
        "boff_see": "kitabça satış təklifləri",
        "bsts_see": "kitabça satış statistikası",
        "b2cl_see": "B2C listinglər",
        "b2ca_see": "B2C müraciətlər",
        "atlg_see": "admin bilet kataloqu",
        "acso_see": "admin kurs satış icmalı",
        "cab_see": "şagird kabineti",
        "scns_see": "skan sessiyaları",
        "crls_see": "kurslar siyahısı",
        "crdt_see": "kurs məlumatı",
        "exls_see": "imtahanlar siyahısı",
        "exdt_see": "imtahan məlumatı",
        "ssdt_see": "imtahan sessiyası detalı",
        "adst_see": "admin şagird siyahısı",
        "adsx_see": "admin şagird xülasəsi",
        "adsp_see": "admin şagird profili",
        "cssx_see": "kurs şagird xülasəsi",
        "cssp_see": "kurs şagird profili",
        "crst_see": "kurs heyəti",
        "opsd_see": "operator satış sifarişləri",
        "scdt_see": "skan sessiyası detalı",
        "srdt_see": "skan nəticəsi detalı",
        "pubx_see": "admin nəşr imtahanları",
        "sctl_see": "şagird imtahan kataloqu",
        "sctd_see": "şagird kataloq imtahanı",
        "brul_see": "bonus qaydaları",
        "bawd_see": "bonus mükafat qeydləri",
        "feed_see": "ana lent",
        "fdst_see": "lent yazısı",
        "nprf_see": "şagird bildiriş ayarları",
        "oprs_see": "operatorlar siyahısı",
        "grsm_see": "müəllim yoxlama xülasəsi",
        "grit_see": "müəllim yoxlama sualları",
        "grdt_see": "müəllim yoxlama sualı",
        "baud_see": "imtahan kitabça yoxlaması",
        "scrl_see": "bal qaydaları",
        "cscp_see": "sertifikat sahələri",
        "regn_see": "regionlar",
        "area_see": "ərazilər",
        "venu_see": "məkanlar",
        "sets_see": "sistem ayarları",
        "moff_see": "kurs kitabça satış təklifləri",
        "cfre_see": "kurs pulsuz bilet icazəsi",
        "expr_see": "imtahan kurs qiymətləri",
        "finl_see": "FİN şagird axtarışı",
        "oqcr_see": "açıq sual kursları",
        "oqex_see": "açıq sual kurs imtahanları",
        "mtls_see": "marker tapşırıq siyahısı",
        "mtdt_see": "marker tapşırıq detalı",
        "setd_see": "AI dəst detalı",
        "setf_see": "AI dəst formatları",
        "srcq_see": "AI mənbə sualları",
        "smpc_see": "AI nümunə kartları",
        "etyd_see": "imtahan növü detalı",
        "shtd_see": "cavab vərəqi şablonu detalı",
        "stkd_see": "stok cavab kartı detalı",
        "cord_see": "kurs koordinatları",
        "retn_see": "yaddaş saxlama ayarları",
        "rsum_see": "imtahan hesabat xülasəsi",
        "hist_see": "şagird tarixçəsi",
        "tchr_see": "müəllimlər siyahısı",
        "scpd_see": "hesablama profili detalı",
        "fdet_see": "bal formula detalı",
        "ldet_see": "listing detalı",
        "lprc_see": "listing qiyməti",
        "mktd_see": "marketpleys kurs detalı",
        "mkcp_see": "marketpleys listing müqayisəsi",
        "appd_see": "müraciət detalı",
        "cgrn_see": "kurs imtahan qrantları",
        "egrn_see": "imtahan kurs qrantları",
        "fmtp_see": "cavab vərəqi format profilləri",
        "omrt_see": "imtahan OMR şablonu",
        "shuu_see": "cavab vərəqi UUID məlumatı",
        "fcom_see": "lent şərhləri",
        "pthm_see": "poster mövzuları",
        "dimm_see": "DIM modelləri",
        "knws_see": "AI bilik axtarışı",
        "aavl_see": "AI mövcud sual sayı",
        "abnk_see": "AI bank hədəf fənləri",
        "atsrc_see": "AI test mənbələri",
        "atop_see": "AI test mövzu seçimləri",
        "tixs_see": "şagird biletləri",
        "abut_see": "haqqında məlumatı",
        "elig_see": "kursun satışa uyğun imtahanları",
    }.get(spec[0], spec[0]))
    return _ask(_PREFIX, draft, f"Yazılsın: {shown}?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


def _dt(draft: RestDraft):
    if not draft.body:
        return None
    try:
        return as_utc_naive(datetime.fromisoformat(draft.body))
    except ValueError:
        parsed = _parse_baku(draft.body)
        return as_utc_naive(parsed) if parsed else None


def _diff(text: str) -> str:
    n = norm_az(text)
    if "asan" in n or "easy" in n:
        return "easy"
    if "cetin" in n or "hard" in n:
        return "hard"
    return "medium"


async def _subject_id(db, name: str) -> int | None:
    rows = list((await db.scalars(select(BankSubject).where(BankSubject.name.ilike(f"%{name.strip()}%")).limit(4))).all())
    return rows[0].id if len(rows) == 1 else None


async def _write(db, user, draft: RestDraft):
    key = draft.role or ""
    val = draft.body or ""
    flag = val == "1"
    try:
        return await _apply(db, user, draft, key, val, flag)
    except HTTPException as exc:
        return _detail(exc, "Yazı alınmadı.")
    except Exception:
        return BrainActionResult(answer="Yazı alınmadı.", spoken_text="Yazı alınmadı.")


async def _apply(db, user, draft: RestDraft, key: str, val: str, flag: bool):
    if key.startswith("me_"):
        from app.routers.auth import delete_my_account, update_me
        from app.schemas.auth import ProfileUpdateRequest
        from app.security import revoke_all_user_refresh_tokens

        if key == "me_delete":
            await delete_my_account(_req(), user, db)
            return _done("Hesab silindi.", "/", "Hesab")
        await update_me(
            ProfileUpdateRequest(
                full_name=val if key == "me_name" else user.full_name,
                email=val if key == "me_email" else user.email,
                phone=val if key == "me_phone" else user.phone,
            ),
            user,
            db,
        )
        return _done("Öz məlumatınız dəyişdi.", "/profile", "Profil")
    if key.startswith("news_"):
        from app.routers.content import admin_update_content
        from app.schemas.content import ContentPostUpdate

        payload = {
            "news_body": lambda: ContentPostUpdate(body=val),
            "news_summary": lambda: ContentPostUpdate(summary=val),
            "news_kind": lambda: ContentPostUpdate(kind="announcement" if "elan" in norm_az(val) or "announcement" in val else "promo" if "reklam" in norm_az(val) or "promo" in val else "blog"),
            "news_badge": lambda: ContentPostUpdate(badge=val),
            "news_sort": lambda: ContentPostUpdate(sort_order=int(val or 0)),
            "news_pin": lambda: ContentPostUpdate(is_pinned=flag),
            "news_cta": lambda: ContentPostUpdate(cta_label=val),
            "news_link": lambda: ContentPostUpdate(cta_url=val),
            "news_unpub": lambda: ContentPostUpdate(is_published=False),
            "news_push": lambda: ContentPostUpdate(is_published=True, send_push=flag),
        }[key]()
        await admin_update_content(int(draft.order_id), payload, user, db)
        return _done("Xəbər dəyişdi.", "/admin/content", "Xəbərlər")
    if key.startswith("eq_"):
        from app.models.entities import QuestionDifficulty, QuestionType
        from app.routers.questions import update_question
        from app.schemas.questions import QuestionUpdate

        q = await db.scalar(select(Question).where(Question.exam_id == int(draft.exam_id), Question.order_index == int(draft.from_q)))
        if q is None:
            return BrainActionResult(answer="Sual tapılmadı.", spoken_text="Sual yoxdur.")
        meta = dict(q.metadata_json or {})
        payload = QuestionUpdate()
        if key == "eq_answer":
            meta["correct_answer"] = val
            payload = QuestionUpdate(metadata=meta)
        elif key == "eq_options":
            payload = QuestionUpdate(options=_opts(val) or None)
        elif key == "eq_points":
            payload = QuestionUpdate(points=float(val))
        elif key == "eq_subject":
            sid = await _subject_id(db, val)
            payload = QuestionUpdate(subject_id=sid)
        elif key == "eq_diff":
            payload = QuestionUpdate(difficulty=QuestionDifficulty(_diff(val)))
        elif key == "eq_expl":
            payload = QuestionUpdate(explanation_text=val)
        elif key == "eq_type":
            payload = QuestionUpdate(qtype=QuestionType(val.strip().lower()))
        elif key == "eq_order":
            payload = QuestionUpdate(order_index=int(val))
        await update_question(int(draft.exam_id), q.id, payload, db, user)
        return _done("İmtahan sualı dəyişdi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key.startswith("bq_"):
        from app.models.entities import QuestionDifficulty, QuestionType
        from app.routers.question_bank import update_bank_question
        from app.schemas.question_bank import BankQuestionUpdate

        row = await db.get(BankQuestion, int(draft.order_id))
        meta = dict((row.metadata_json if row else {}) or {})
        payload = BankQuestionUpdate()
        if key == "bq_answer":
            meta["correct_answer"] = val
            payload = BankQuestionUpdate(metadata=meta)
        elif key == "bq_options":
            payload = BankQuestionUpdate(options=_opts(val) or None)
        elif key == "bq_points":
            payload = BankQuestionUpdate(points=float(val))
        elif key == "bq_subject":
            payload = BankQuestionUpdate(subject_id=await _subject_id(db, val))
        elif key == "bq_diff":
            payload = BankQuestionUpdate(difficulty=QuestionDifficulty(_diff(val)))
        elif key == "bq_expl":
            payload = BankQuestionUpdate(explanation_text=val)
        elif key == "bq_type":
            payload = BankQuestionUpdate(qtype=QuestionType(val.strip().lower()))
        await update_bank_question(int(draft.order_id), payload, db, user, None)
        return _done("Bank sualı dəyişdi.", "/question-bank", "Bank")
    if key.startswith("tq_"):
        from app.routers.ai_brain_tests import update_question
        from app.schemas.ai_brain import AiBrainTestQuestionUpdate

        payload = {
            "tq_answer": lambda: AiBrainTestQuestionUpdate(correct_key=val),
            "tq_expl": lambda: AiBrainTestQuestionUpdate(explanation=val),
            "tq_status": lambda: AiBrainTestQuestionUpdate(status=val if val in {"draft", "approved", "rejected"} else "draft"),
            "tq_topic": lambda: AiBrainTestQuestionUpdate(topic_id=int(val)),
        }[key]()
        await update_question(int(draft.student_id), payload, db, user)
        return _done("Test sualı dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("si_"):
        from app.routers.ai_brain_sets import update_item
        from app.schemas.ai_brain import AiBrainSetItemUpdate

        choices = [{"key": k, "text": v} for k, v in _opts(val).items()] if key == "si_choices" else None
        payload = {
            "si_answer": lambda: AiBrainSetItemUpdate(correct_key=val),
            "si_expl": lambda: AiBrainSetItemUpdate(explanation=val),
            "si_status": lambda: AiBrainSetItemUpdate(status=val if val in {"draft", "approved", "rejected"} else "draft"),
            "si_choices": lambda: AiBrainSetItemUpdate(choices=choices),
            "si_passage": lambda: AiBrainSetItemUpdate(passage=val),
        }[key]()
        await update_item(int(draft.student_id), payload, db, user)
        return _done("Dəst sualı dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("mat_"):
        from app.routers.ai_brain import update_material
        from app.schemas.ai_brain import AiBrainMaterialUpdate

        payload = {
            "mat_grade": lambda: AiBrainMaterialUpdate(grade_level=int(val)),
            "mat_subject": lambda: AiBrainMaterialUpdate(subject_name=val),
            "mat_date": lambda: AiBrainMaterialUpdate(material_date=val),
            "mat_notes": lambda: AiBrainMaterialUpdate(notes=val),
        }[key]()
        await update_material(int(draft.order_id), payload, db, user)
        return _done("Material dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("top_"):
        from app.routers.ai_brain import update_topic
        from app.schemas.ai_brain import AiBrainTopicUpdate

        payload = {
            "top_grade": lambda: AiBrainTopicUpdate(grade_level=int(val)),
            "top_subject": lambda: AiBrainTopicUpdate(subject_name=val),
            "top_sub": lambda: AiBrainTopicUpdate(subtopic_title=val),
            "top_sort": lambda: AiBrainTopicUpdate(sort_order=int(val)),
        }[key]()
        await update_topic(int(draft.order_id), payload, db, user)
        return _done("Mövzu dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("book_"):
        from app.routers.ai_brain_books import update_book
        from app.schemas.ai_brain import AiBrainBookUpdate

        payload = {
            "book_sector": lambda: AiBrainBookUpdate(sector="ru" if "ru" in norm_az(val) else "az"),
            "book_subject": lambda: AiBrainBookUpdate(subject=val),
            "book_grade": lambda: AiBrainBookUpdate(grade_level=int(val)),
        }[key]()
        await update_book(int(draft.order_id), payload, db, user)
        return _done("Dərslik dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("test_"):
        from app.routers.ai_brain_tests import update_test
        from app.schemas.ai_brain import AiBrainTestUpdate

        payload = AiBrainTestUpdate(format=val) if key == "test_fmt" else AiBrainTestUpdate(subjects=[p.strip() for p in val.split(",") if p.strip()])
        await update_test(int(draft.order_id), payload, db, user)
        return _done("Test dəyişdi.", "/ai-brain", "AI Beyni")
    if key.startswith("smp_"):
        from app.routers.ai_brain_samples import update_sample
        from app.schemas.ai_brain import AiBrainSampleUpdate

        payload = {
            "smp_fmt": lambda: AiBrainSampleUpdate(format=val),
            "smp_sector": lambda: AiBrainSampleUpdate(sector="ru" if "ru" in norm_az(val) else "az"),
            "smp_grade": lambda: AiBrainSampleUpdate(grade_level=int(val)),
            "smp_subjects": lambda: AiBrainSampleUpdate(subjects=[p.strip() for p in val.split(",") if p.strip()]),
        }[key]()
        await update_sample(int(draft.order_id), payload, db, user)
        return _done("Nümunə dəyişdi.", "/ai-brain", "AI Beyni")
    if key == "set_pdf":
        from app.routers.ai_brain_sets import start_pdf

        kind = "teacher" if "muellim" in norm_az(val) or "teacher" in val else "key" if "key" in val or "acar" in norm_az(val) else "student"
        await start_pdf(int(draft.order_id), kind, "tesdiq" in norm_az(val) or "tesdiq" in str(_x(draft).get("phrase") or ""), db, user)
        return _done("Dəst PDF hazırlığı başladı.", "/ai-brain", "AI Beyni")
    if key in {"brain_pdf", "brain_docx"}:
        from app.routers.ai_brain import download_brain_booklet_docx, download_brain_booklet_pdf
        from app.schemas.ai_brain import BrainBookletRequest, BrainGeneratedItem

        bag = _x(draft)
        questions = [BrainGeneratedItem(**q) for q in list(bag.get("questions") or []) if isinstance(q, dict) and q.get("stem")]
        if not questions:
            return BrainActionResult(answer="Əvvəl AI Beyni sualları yaradın.", spoken_text="Sual yoxdur.")
        kind = str(bag.get("exam_kind") or "buraxilis_9")
        body = BrainBookletRequest(exam_kind=kind, title=f"AI Beyni · {kind}", questions=questions)
        if key == "brain_pdf":
            await download_brain_booklet_pdf(body, user)
        else:
            await download_brain_booklet_docx(body, user)
        return _done("Seçilmiş sualların kitabçası hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "online_essay":
        from app.routers.online_exams import grade_essay
        from app.schemas.online_exams import GradeEssayIn

        qid = int(draft.from_q or 0) or int((await db.scalar(select(Question.id).where(Question.exam_id == (await db.get(ExamAttempt, int(draft.order_id))).exam_id).limit(1))) or 0)
        await grade_essay(int(draft.order_id), GradeEssayIn(question_id=qid, awarded_points=float(val)), db, user)
        return _done("Onlayn esse balı yazıldı.", "/online", "Onlayn")
    if key in {"csv_grade", "csv_key"}:
        from app.routers.answer_sheets import grade_mcq_csv
        from app.schemas.answer_sheets import GradeMcqCsvRequest

        key_map = {}
        for m in re.finditer(r"(\d+)\s*[=:]\s*([A-Ea-e0-9./-]+)", val):
            key_map[m.group(1)] = m.group(2).upper()
        csv_text = val if key == "csv_grade" else "1\n"
        await grade_mcq_csv(GradeMcqCsvRequest(exam_id=int(draft.exam_id), csv_text=csv_text, answer_key=key_map or {"1": "A"}), db, user)
        return _done("CSV qiymətləndirildi.", f"/scan?exam={draft.exam_id}", "Skan")
    if key == "tix_order":
        from app.routers.tickets import create_order
        from app.schemas.tickets import TicketOrderCreate

        parts = [p.strip() for p in val.split(",") if p.strip()]
        email = next((p for p in parts if "@" in p), "buyer@local.az")
        name = next((p for p in parts if "@" not in p), "Alıcı")
        await create_order(int(draft.order_id), TicketOrderCreate(buyer_name=name, buyer_email=email), db, user)
        return _done("Bilet sifarişi yazıldı.", "/students", "Biletlər")
    if key == "tix_person":
        from app.routers.tickets import create_in_person_sale
        from app.schemas.tickets import InPersonTicketSaleCreate

        fin = re.search(r"[A-Za-z0-9]{7}", val)
        await create_in_person_sale(int(draft.order_id), InPersonTicketSaleCreate(fin_code=(fin.group(0) if fin else val)[:7]), db, user)
        return _done("Yerində sifariş yazıldı.", "/students", "Biletlər")
    if key == "marker_read":
        from app.routers.open_questions import post_mark_marker_notifications_read
        from app.schemas.open_questions import MarkNotificationsReadIn

        await post_mark_marker_notifications_read(MarkNotificationsReadIn(), db, user)
        return _done("Marker bildirişləri oxundu.", "/open-questions", "Açıq sual")
    if key == "bonus_claim":
        from app.routers.bonuses import claim_bonus

        await claim_bonus(int(draft.order_id), db, user)
        return _done("Bonus tələb olundu.", "/bonuses", "Bonuslar")
    if key == "feed_like":
        from app.routers.content import toggle_feed_like

        await toggle_feed_like(int(draft.order_id), user, db)
        return _done("Bəyənmə dəyişdi.", "/feed", "Lent")
    if key == "feed_comment":
        from app.routers.content import create_feed_comment
        from app.schemas.content import ContentCommentCreate

        await create_feed_comment(int(draft.order_id), ContentCommentCreate(body=val), user, db)
        return _done("Şərh yazıldı.", "/feed", "Lent")
    if key == "feed_cdel":
        from app.routers.content import delete_feed_comment

        await delete_feed_comment(int(draft.order_id), user, db)
        return _done("Şərh silindi.", "/feed", "Lent")
    if key == "stu_profile":
        from app.routers.student_portal import update_my_student_profile
        from app.schemas.student_portal import StudentProfileUpdate

        n = norm_az(val)
        payload = StudentProfileUpdate()
        if "telefon" in n:
            payload = StudentProfileUpdate(phone=val.split()[-1])
        elif "mekteb" in n:
            payload = StudentProfileUpdate(school_name=val)
        elif "sinif" in n:
            hit = re.search(r"\d+", val)
            payload = StudentProfileUpdate(grade_level=int(hit.group(0)) if hit else None)
        elif "bio" in n:
            payload = StudentProfileUpdate(bio=val)
        else:
            payload = StudentProfileUpdate(full_name=val)
        await update_my_student_profile(payload, user, db)
        return _done("Kabinet profili dəyişdi.", "/me", "Kabinet")
    if key == "stu_prefs":
        from app.routers.student_portal import update_notification_prefs
        from app.schemas.notifications import NotificationPrefsUpdate

        name = next((k for k in ("results", "news", "promos", "broadcast", "tickets") if k in norm_az(val)), "news")
        await update_notification_prefs(NotificationPrefsUpdate(**{name: _bool(val) is not False}), user, db)
        return _done("Bildiriş ayarı dəyişdi.", "/me", "Kabinet")
    if key == "stu_nread":
        from app.routers.student_portal import mark_all_notifications_read

        await mark_all_notifications_read(user, db)
        return _done("Bildirişlər oxundu.", "/me", "Kabinet")
    if key == "stu_nread1":
        from app.routers.student_portal import mark_notification_read

        await mark_notification_read(int(draft.order_id), user, db)
        return _done("Bildiriş oxundu.", "/me", "Kabinet")
    if key == "q_chat":
        from app.routers.student_portal import post_question_ai_chat
        from app.schemas.question_ai import QuestionAIChatRequest

        q = await db.scalar(select(Question).where(Question.exam_id == int(draft.exam_id), Question.order_index == int(draft.from_q)))
        if q is None:
            return BrainActionResult(answer="Sual tapılmadı.", spoken_text="Sual yoxdur.")
        out = await post_question_ai_chat(q.id, QuestionAIChatRequest(message=val), user, db)
        return _done(getattr(out, "reply", "Cavab alındı."), "/me", "Kabinet")
    if key == "self_check":
        from app.routers.student_self_check import SelfCheckIn, run_self_check

        answers = {m.group(1): m.group(2).upper() for m in re.finditer(r"(\d+)\s*([A-Ea-e])", val)}
        variant = "A"
        hit = re.search(r"\b([A-D])\b", val)
        if hit:
            variant = hit.group(1)
        await run_self_check(int(draft.exam_id), SelfCheckIn(variant=variant, answers=answers), user, db)
        return _done("Özünü yoxlama yazıldı.", "/self-check", "Yoxlama")
    if key == "online_enroll":
        from app.routers.online_exams import online_exam_enroll

        await online_exam_enroll(int(draft.exam_id), _req(), db, user)
        return _done("Onlayn imtahana yazıldınız.", "/online", "Onlayn")
    if key == "online_start":
        from app.routers.online_exams import start_online_exam

        await start_online_exam(int(draft.exam_id), db, user)
        return _done("Onlayn imtahan başladı.", "/online", "Onlayn")
    if key == "online_save":
        from app.routers.online_exams import save_answers
        from app.schemas.online_exams import SaveAnswersIn

        answers = {m.group(1): m.group(2).upper() for m in re.finditer(r"(\d+)\s*([A-Ea-e0-9./-]+)", val)}
        await save_answers(int(draft.order_id), SaveAnswersIn(answers=answers), db, user)
        return _done("Onlayn cavablar yazıldı.", "/online", "Onlayn")
    if key == "online_submit":
        from app.routers.online_exams import submit_attempt

        await submit_attempt(int(draft.order_id), db, user)
        return _done("Onlayn imtahan təslim edildi.", "/online", "Onlayn")
    if key == "online_beat":
        from app.routers.online_exams import heartbeat
        from app.schemas.online_exams import HeartbeatIn, ProctorEventIn

        await heartbeat(int(draft.order_id), HeartbeatIn(events=[ProctorEventIn(event=val or "heartbeat")]), db, user)
        return _done("Nəzarət hadisəsi yazıldı.", "/online", "Onlayn")
    if key == "stu_create_x":
        from app.routers.students_admin import admin_create_student
        from app.schemas.courses import AdminStudentCreate

        fin = re.search(r"\b[A-Za-z0-9]{7}\b", val)
        email = re.search(r"\S+@\S+", val)
        await admin_create_student(AdminStudentCreate(full_name=val.split(",")[0][:255], fin_code=fin.group(0) if fin else None, email=email.group(0) if email else None, password=draft.password), db, user)
        return _done("Şagird yaradıldı. Şifrə burada göstərilmir.", "/students", "Şagirdlər")
    if key.startswith("stu_"):
        from app.routers.students_admin import admin_update_student
        from app.schemas.courses import AdminStudentUpdate

        payload = {
            "stu_number": lambda: AdminStudentUpdate(student_number=val),
            "stu_fin": lambda: AdminStudentUpdate(fin_code=val[:7]),
            "stu_phone": lambda: AdminStudentUpdate(phone=val),
            "stu_email": lambda: AdminStudentUpdate(email=val),
            "stu_school": lambda: AdminStudentUpdate(school_name=val),
            "stu_grade": lambda: AdminStudentUpdate(grade_level=int(val)),
            "stu_lang": lambda: AdminStudentUpdate(language_section="rus" if "rus" in norm_az(val) else "az"),
            "stu_foreign": lambda: AdminStudentUpdate(foreign_language=next((x for x in ("ingilis", "alman", "fransiz", "rus") if x in norm_az(val)), "ingilis")),
            "stu_bio": lambda: AdminStudentUpdate(bio=val),
            "stu_region": lambda: AdminStudentUpdate(preferred_region_id=int(val)),
            "stu_area": lambda: AdminStudentUpdate(preferred_area_id=int(val)),
            "stu_move": lambda: AdminStudentUpdate(course_id=int(draft.course_id)),
        }[key]()
        await admin_update_student(int(draft.student_id), payload, db, user)
        return _done("Şagird məlumatı dəyişdi.", "/students", "Şagirdlər")
    if key.startswith("ex_"):
        from app.routers.exams import create_exam, update_exam
        from app.schemas.exams import ExamCreate, ExamUpdate
        if key == "ex_create_x":
            created = await create_exam(
                ExamCreate(
                    title=val.split(",")[0][:255] or "İmtahan",
                    description=val if "tesvir" in norm_az(val) else None,
                    question_count=20,
                    options_per_question=4,
                    columns_count=1,
                    content_mode="answer_key_only",
                    delivery_mode="in_person",
                    list_price_amount=float(re.search(r"\d+(?:[.,]\d+)?", val).group(0)) if re.search(r"\d+", val) and "qiymet" in norm_az(val) else 0,
                    use_dim_preset="dim" in norm_az(val),
                    venue=val if "mekan" in norm_az(val) else None,
                ),
                db,
                user,
            )
            exam_id = getattr(created, "id", None) or (created.get("id") if isinstance(created, dict) else None)
            if exam_id and ("rus" in norm_az(val) or "dil" in norm_az(val)):
                row = await db.get(Exam, int(exam_id))
                if row is not None:
                    row.language_section = "rus" if "rus" in norm_az(val) else "az"
                    await db.commit()
            return _done("İmtahan yaradıldı.", "/exams", "İmtahanlar")
        payload = ExamUpdate()
        if key == "ex_neg":
            payload = ExamUpdate(negative_marking=flag, negative_ratio=0.25 if flag else 0)
        elif key == "ex_start":
            payload = ExamUpdate(scheduled_at=_dt(draft))
        elif key == "ex_end":
            payload = ExamUpdate(ends_at=_dt(draft))
        elif key == "ex_delivery":
            payload = ExamUpdate(delivery_mode=val.strip())
        elif key == "ex_content":
            payload = ExamUpdate(content_mode="answer_key_only" if "acar" in norm_az(val) or "answer" in val else "questions")
        elif key == "ex_shufopt":
            payload = ExamUpdate(shuffle_options=flag)
        elif key == "ex_nav":
            payload = ExamUpdate(navigation_mode="no_back" if "geri" in norm_az(val) or "no_back" in val else "free")
        elif key == "ex_results":
            payload = ExamUpdate(results_policy=val.strip())
        elif key == "ex_pool":
            payload = ExamUpdate(question_pool_size=int(val))
        elif key == "ex_timing":
            payload = ExamUpdate(timing_mode="flexible" if "flex" in val or "cevik" in norm_az(val) else "sync")
        elif key == "ex_cat":
            payload = ExamUpdate(exam_category=val.strip())
        elif key == "ex_preset":
            payload = ExamUpdate(answer_sheet_preset_id=int(val))
        elif key == "ex_stock":
            payload = ExamUpdate(stock_sheet_id=int(val))
        elif key == "ex_capacity":
            payload = ExamUpdate(capacity_matrix={"raw": val})
        elif key == "ex_pubat":
            payload = ExamUpdate(results_published_at=_dt(draft))
        elif key == "ex_region":
            payload = ExamUpdate(region_id=int(val))
        elif key == "ex_area":
            payload = ExamUpdate(area_id=int(val))
        elif key == "ex_venueid":
            payload = ExamUpdate(venue_id=int(val))
        elif key == "ex_price":
            payload = ExamUpdate(list_price_amount=float(val))
        elif key == "ex_currency":
            payload = ExamUpdate(list_price_currency=val.strip()[:8])
        elif key == "ex_policy":
            try:
                payload = ExamUpdate(grading_policy=json.loads(val))
            except json.JSONDecodeError:
                payload = ExamUpdate(grading_policy={"note": val})
        elif key == "ex_subjord":
            exam = await db.get(Exam, int(draft.exam_id))
            if exam is not None:
                cfg = dict(exam.grading_config or {})
                cfg["subject_order"] = [p.strip() for p in val.split(",") if p.strip()]
                payload = ExamUpdate(grading_config=cfg)
        elif key == "ex_kinds":
            exam = await db.get(Exam, int(draft.exam_id))
            if exam is not None:
                cfg = dict(exam.grading_config or {})
                try:
                    cfg["kind_runs"] = json.loads(val)
                except json.JSONDecodeError:
                    cfg["kind_runs"] = [{"kind": "mcq", "from": 1, "to": exam.question_count}]
                payload = ExamUpdate(grading_config=cfg)
        await update_exam(int(draft.exam_id), payload, db, user)
        return _done("İmtahan dəyişdi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key.startswith("se_"):
        from app.routers.exam_sessions import SessionCoursePatchIn, create_session, patch_session_course, update_session
        from app.schemas.exam_sessions import ExamSessionCreate, ExamSessionUpdate, SessionGradeSpec

        if key == "se_create_x":
            await create_session(
                ExamSessionCreate(
                    title=val.split(",")[0][:255] or "Sessiya",
                    grades=[SessionGradeSpec(grade_level=9, language_section="rus" if "rus" in norm_az(val) else "az")],
                    list_price_amount=float(re.search(r"\d+(?:[.,]\d+)?", val).group(0)) if re.search(r"\d+", val) else 0,
                    use_dim_preset="dim" in norm_az(val),
                    venue=val if "mekan" in norm_az(val) else None,
                ),
                db,
                user,
            )
            return _done("Sessiya yaradıldı.", "/exams", "Sessiyalar")
        if key == "se_scan":
            await patch_session_course(int(draft.order_id), int(draft.course_id), SessionCoursePatchIn(per_scan_amount=float(val)), db, user)
            return _done("Sessiya skan qiyməti dəyişdi.", "/sales-tools", "Satış")
        payload = ExamSessionUpdate()
        if key == "se_end":
            payload = ExamSessionUpdate(ends_at=_dt(draft))
        elif key == "se_region":
            payload = ExamSessionUpdate(region_id=int(val))
        elif key == "se_area":
            payload = ExamSessionUpdate(area_id=int(val))
        elif key == "se_venue":
            payload = ExamSessionUpdate(venue_id=int(val))
        elif key == "se_cat":
            payload = ExamSessionUpdate(exam_category=val)
        elif key == "se_mode":
            payload = ExamSessionUpdate(delivery_mode=val)
        elif key == "se_price":
            payload = ExamSessionUpdate(list_price_amount=float(val))
        elif key == "se_cap":
            payload = ExamSessionUpdate(capacity_matrix={"raw": val})
        elif key == "se_prop":
            payload = ExamSessionUpdate(propagate_schedule=True)
        await update_session(int(draft.order_id), payload, db, user)
        return _done("Sessiya dəyişdi.", "/exams", "Sessiyalar")
    if key.startswith("co_"):
        from app.routers.courses import update_course
        from app.schemas.courses import CourseUpdate

        payload = {
            "co_own": lambda: CourseUpdate(can_create_own_exams=flag),
            "co_check": lambda: CourseUpdate(can_check_answers=flag),
            "co_design": lambda: CourseUpdate(can_design_sheets=flag),
            "co_scan": lambda: CourseUpdate(scan_price_cents=int(val)),
        }[key]()
        await update_course(int(draft.course_id), payload, db, user)
        return _done("Kurs dəyişdi.", f"/courses/{draft.course_id}", "Kurs")
    if key.startswith("bo_"):
        from app.models.entities import BonusRewardType
        from app.routers.bonuses import create_reward, update_reward
        from app.schemas.bonuses import BonusRewardCreate, BonusRewardUpdate

        if key == "bo_create_x":
            await create_reward(BonusRewardCreate(title=val.split(",")[0][:255], description=val, reward_type=BonusRewardType.OTHER), db, user)
            return _done("Bonus yaradıldı.", "/admin/bonuses", "Bonuslar")
        payload = {
            "bo_desc": lambda: BonusRewardUpdate(description=val),
            "bo_type": lambda: BonusRewardUpdate(reward_type=BonusRewardType(val) if val in {e.value for e in BonusRewardType} else BonusRewardType.OTHER),
            "bo_stock": lambda: BonusRewardUpdate(stock_limit=int(val)),
            "bo_course": lambda: BonusRewardUpdate(course_id=int(draft.course_id) if draft.course_id else None),
        }[key]()
        await update_reward(int(draft.order_id), payload, db, user)
        return _done("Bonus dəyişdi.", "/admin/bonuses", "Bonuslar")
    if key.startswith("br_"):
        from app.routers.bonuses import update_rule
        from app.schemas.bonuses import BonusRuleUpdate

        payload = {
            "br_cond": lambda: BonusRuleUpdate(conditions=json.loads(val) if val.startswith("{") else {"note": val}),
            "br_reward": lambda: BonusRuleUpdate(reward_id=int(val)),
            "br_active": lambda: BonusRuleUpdate(is_active=flag),
            "br_course": lambda: BonusRuleUpdate(course_id=int(draft.course_id) if draft.course_id else None),
        }[key]()
        await update_rule(int(draft.order_id), payload, db, user)
        return _done("Bonus qaydası dəyişdi.", "/admin/bonuses", "Bonuslar")
    if key.startswith("cp_"):
        from app.routers.certificates import ProgramIn, update_program

        row = await db.get(CertificateProgram, int(draft.program_id))
        if row is None:
            return BrainActionResult(answer="Proqram tapılmadı.", spoken_text="Proqram yoxdur.")
        payload = ProgramIn(
            course_id=int(draft.course_id) if key == "cp_course" and draft.course_id else row.course_id,
            name=row.name,
            is_active=flag if key == "cp_active" else row.is_active,
            rule_type=val if key == "cp_rule" else row.rule_type,
            rule_value=row.rule_value,
            title=val if key == "cp_title" else row.title,
            subtitle=val if key == "cp_sub" else row.subtitle,
            body_text=val if key == "cp_body" else row.body_text,
            signer_name=val if key == "cp_sign" else row.signer_name,
            signer_title=row.signer_title,
            fields=[p.strip() for p in val.split(",") if p.strip()] if key == "cp_fields" else list(row.fields or []),
        )
        await update_program(row.id, payload, user, db)
        return _done("Sertifikat proqramı dəyişdi.", "/certificates", "Sertifikatlar")
    if key.startswith("pk_"):
        from app.routers.exam_topics import AdminPackUpdateIn, ManagerPackPatchIn, StudentProgressIn, admin_update_pack, manager_update_pack, student_save_progress

        if key == "pk_progress":
            await student_save_progress(int(draft.order_id), StudentProgressIn(checked_keys=[p.strip() for p in val.split(",") if p.strip()]), db, user)
            return _done("Mövzu irəliləyişi yazıldı.", "/topics", "Mövzular")
        if key == "pk_poster":
            await manager_update_pack(int(draft.order_id), ManagerPackPatchIn(poster_theme=val), draft.course_id, db, user)
            return _done("Afişa dizaynı dəyişdi.", "/topics", "Mövzular")
        payload = AdminPackUpdateIn()
        if key == "pk_text":
            payload = AdminPackUpdateIn(raw_text=val)
        elif key == "pk_sub":
            payload = AdminPackUpdateIn(subtitle=val)
        elif key == "pk_grade":
            payload = AdminPackUpdateIn(grade_level=int(val))
        elif key == "pk_date":
            payload = AdminPackUpdateIn(exam_date_label=val)
        elif key == "pk_session":
            payload = AdminPackUpdateIn(session_id=int(_x(draft).get("session") or draft.order_id))
        elif key == "pk_theme":
            payload = AdminPackUpdateIn(default_theme=val)
        elif key == "pk_targets":
            payload = AdminPackUpdateIn(target_all_courses=False, course_ids=_ids(val))
        elif key == "pk_pub":
            payload = AdminPackUpdateIn(is_published_to_courses=flag)
        pack_id = int(_x(draft).get("pack") or draft.order_id)
        await admin_update_pack(pack_id, payload, db, user)
        return _done("Mövzu paketi dəyişdi.", "/topics", "Mövzular")
    if key.startswith("ty_"):
        from app.routers.exam_types import create_exam_type, update_exam_type
        from app.schemas.exam_types import ExamTypeCreate, ExamTypeUpdate

        if key == "ty_create_x":
            slug = re.sub(r"[^a-z0-9]+", "_", norm_az(val.split(",")[0]))[:32] or "nov"
            await create_exam_type(ExamTypeCreate(slug=slug, label=val.split(",")[0][:128], description=val), db, user)
            return _done("İmtahan növü yaradıldı.", "/admin/exam-types", "Növlər")
        payload = {
            "ty_desc": lambda: ExamTypeUpdate(description=val),
            "ty_code": lambda: ExamTypeUpdate(slug=val),
            "ty_sort": lambda: ExamTypeUpdate(sort_order=int(val)),
            "ty_profile": lambda: ExamTypeUpdate(default_scoring_profile_id=int(val)),
        }[key]()
        await update_exam_type(int(draft.order_id), payload, db, user)
        return _done("İmtahan növü dəyişdi.", "/admin/exam-types", "Növlər")
    if key == "view_token":
        from app.routers.booklet_sales import issue_entitlement_view_token

        await issue_entitlement_view_token(int(draft.order_id), _req(), db, user)
        return _done("Kitabça baxış açarı hazırlandı. Açarı burada göstərmirəm.", "/sales-tools", "Satış")
    if key in {"sheet_audit", "sheet_prev", "sheet_ppdf", "sheet_tpl", "sheet_struct"}:
        from app.routers.answer_sheets import audit_answer_sheet, generate_answer_sheet, preview_answer_sheet, preview_answer_sheet_pdf, save_answer_sheet_draft
        from app.schemas.answer_sheets import AnswerSheetDraftRequest, AnswerSheetGenerateRequest, AnswerSheetPreviewRequest

        preset = int(val) if val.isdigit() else None
        page = int(val) if key == "sheet_prev" and val.isdigit() else 0
        req = AnswerSheetPreviewRequest(exam_id=int(draft.exam_id), layout_preset_id=preset, page_index=page)
        if key == "sheet_audit":
            await audit_answer_sheet(req, db, user)
        elif key == "sheet_prev":
            await preview_answer_sheet(req, db, user)
        elif key == "sheet_ppdf":
            await preview_answer_sheet_pdf(req, db, user)
        elif key == "sheet_tpl":
            await save_answer_sheet_draft(AnswerSheetDraftRequest(exam_id=int(draft.exam_id), layout_preset_id=int(val)), db, user)
        else:
            await generate_answer_sheet(AnswerSheetGenerateRequest(exam_id=int(draft.exam_id), from_structure=True, layout_preset_id=preset), db, user)
        return _done("Cavab kartı hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key in {"stock_pdf", "stock_kind"}:
        from app.routers.answer_sheet_stocks import answer_sheet_stock_for_kinds, catalog_card_pdf
        from app.schemas.answer_sheet_stocks import CatalogCardPdfBody, StockKindsBody

        if key == "stock_kind":
            await answer_sheet_stock_for_kinds(int(draft.order_id), StockKindsBody(question_count=int(re.search(r"\d+", val).group(0)) if re.search(r"\d+", val) else 0), "pdf", db, user)
        else:
            row = await db.get(AnswerSheetStock, int(draft.order_id))
            await catalog_card_pdf(CatalogCardPdfBody(card_name=(row.name if row else "Kart"), question_count=int(row.max_question_count if row else 0)), "pdf", db, user)
        return _done("Stok kartı hazırlandı.", "/answer-sheets", "Kartlar")
    if key == "sale_covers":
        from app.routers.tickets import course_sales_booklet_covers
        from app.schemas.tickets import TicketOrderCoversRequest

        await course_sales_booklet_covers(int(draft.course_id), TicketOrderCoversRequest(order_ids=_ids(val) or [1]), db, user)
        return _done("Satış kitabça üzlükləri hazırlandı.", f"/courses/{draft.course_id}?tab=sales", "Satış")
    if key == "admin_covers":
        if user.role != UserRole.ADMIN:
            return BrainActionResult(answer="Bilet üz qapağını administrator hazırlaya bilər.", spoken_text="İcazə yoxdur.")
        from app.routers.admin_ticket_orders import admin_ticket_order_booklet_covers
        from app.schemas.tickets import TicketOrderCoversRequest

        await admin_ticket_order_booklet_covers(TicketOrderCoversRequest(order_ids=_ids(val) or [1]), db, user)
        return _done("Bilet kitabça üz qapaqları hazırlandı.", "/admin/ticket-sales", "Satış")
    if key == "book_print":
        from app.routers.course_booklets import record_course_booklet_print

        await record_course_booklet_print(int(draft.exam_id), _req(), int(draft.course_id), db, user)
        return _done("Kitabça çapı qeyd olundu.", "/question-booklets", "Kitabça")
    if key == "dev_unreg":
        from app.routers.student_portal import unregister_device
        from app.schemas.notifications import DeviceUnregister

        await unregister_device(DeviceUnregister(push_token=val), user, db)
        return _done("Cihaz çıxarıldı.", "/me", "Kabinet")
    if key in {"dev_reg", "dev_ver"}:
        from app.routers.student_portal import register_device
        from app.schemas.student_portal import StudentDeviceRegister

        parts = val.split()
        platform = next((p for p in parts if p in {"ios", "android", "web", "windows"}), "web")
        token = next((p for p in parts if len(p) >= 8 and p != platform), "brain-device")
        await register_device(StudentDeviceRegister(platform=platform, push_token=token, app_version=val if key == "dev_ver" else None), user, db)
        return _done("Cihaz qeydə alındı.", "/me", "Kabinet")
    if key == "logout":
        from app.security import revoke_all_user_refresh_tokens

        await revoke_all_user_refresh_tokens(db, user.id)
        await db.commit()
        return _done("Sessiyalar bağlandı.", "/login", "Giriş")
    if key == "register":
        from app.routers.auth import register_student
        from app.schemas.auth import StudentRegisterRequest

        fin = re.search(r"\b[A-Za-z0-9]{7}\b", val)
        email = re.search(r"\S+@\S+", val)
        await register_student(_req(), StudentRegisterRequest(full_name=val.split(",")[0][:255], fin_code=fin.group(0) if fin else None, email=email.group(0) if email else None), db)
        return _done("Şagird qeydiyyatı yazıldı. Şifrə burada göstərilmir.", "/login", "Giriş")
    if key == "app_create":
        from app.routers.course_exam_sales import create_application
        from app.schemas.exam_sale_applications import ExamSaleApplicationCreate

        await create_application(ExamSaleApplicationCreate(listing_id=int(draft.order_id)), db, user)
        return _done("Satış müraciəti yaradıldı.", "/sales", "Satış")
    if key in {"staff_pass", "staff_edit"}:
        from app.routers.courses import reset_course_staff_password, update_course_staff
        from app.schemas.courses import CourseStaffPasswordReset, CourseStaffUpdate

        if key == "staff_pass":
            await reset_course_staff_password(int(draft.course_id), int(draft.user_id), CourseStaffPasswordReset(password=draft.password or "local12"), db, user)
            return _done("İşçi şifrəsi sıfırlandı.", f"/courses/{draft.course_id}", "Kurs")
        payload = CourseStaffUpdate(full_name=val) if "ad" in key or "@" not in val else CourseStaffUpdate(email=val)
        if "@" in val:
            payload = CourseStaffUpdate(email=val)
        elif re.search(r"\d{7,}", val):
            payload = CourseStaffUpdate(phone=val)
        await update_course_staff(int(draft.course_id), int(draft.user_id), payload, db, user)
        return _done("İşçi məlumatı dəyişdi.", f"/courses/{draft.course_id}", "Kurs")
    if key.startswith("tk_"):
        from app.routers.tickets import create_ticket, update_ticket
        from app.schemas.tickets import ExamTicketCreate, ExamTicketUpdate

        if key == "tk_create_x":
            await create_ticket(int(draft.course_id), ExamTicketCreate(title=val.split(",")[0][:255], description=val, quota=int(re.search(r"\d+", val).group(0)) if "kvota" in norm_az(val) and re.search(r"\d+", val) else None), db, user)
            return _done("Bilet yaradıldı.", "/students", "Biletlər")
        payload = ExamTicketUpdate()
        if key == "tk_title":
            payload = ExamTicketUpdate(title=val)
        elif key == "tk_desc":
            payload = ExamTicketUpdate(description=val)
        elif key == "tk_quota":
            payload = ExamTicketUpdate(quota=int(val))
        elif key == "tk_cur":
            payload = ExamTicketUpdate(currency=val[:8])
        elif key == "tk_sale":
            payload = ExamTicketUpdate(starts_at=_dt(draft))
        elif key == "tk_event":
            payload = ExamTicketUpdate(event_starts_at=_dt(draft))
        elif key == "tk_venue":
            payload = ExamTicketUpdate(event_venue=val)
        elif key == "tk_city":
            payload = ExamTicketUpdate(event_city=val)
        elif key == "tk_active":
            payload = ExamTicketUpdate(is_active=flag)
        elif key == "tk_exam":
            payload = ExamTicketUpdate(exam_id=int(draft.exam_id))
        await update_ticket(int(draft.order_id), payload, db, user)
        return _done("Bilet dəyişdi.", "/students", "Biletlər")
    if key.startswith("mk_"):
        from app.routers.open_questions import patch_update_marker, post_create_marker, post_grade_my_marker_task
        from app.schemas.open_questions import MarkerGradeTaskIn, MarkerProfileCreateIn, MarkerProfileUpdateIn

        if key == "mk_create_x":
            email = re.search(r"\S+@\S+", val)
            await post_create_marker(MarkerProfileCreateIn(full_name=val.split(",")[0][:255], email=email.group(0) if email else "marker@local.az", password=draft.password or "local12", phone=val if "telefon" in norm_az(val) else None), db, user)
            return _done("Marker yaradıldı. Şifrə burada göstərilmir.", "/yoxlama", "Yoxlama")
        if key == "mk_note":
            nums = re.findall(r"\d+(?:[.,]\d+)?", val.replace(",", "."))
            await post_grade_my_marker_task(int(draft.order_id), MarkerGradeTaskIn(awarded_points=float(nums[0]) if nums else 0, notes=val), db, user)
            return _done("Marker balı və qeydi yazıldı.", "/open-questions", "Açıq sual")
        payload = MarkerProfileUpdateIn()
        if key == "mk_phone":
            payload = MarkerProfileUpdateIn(phone=val)
        elif key == "mk_pass":
            payload = MarkerProfileUpdateIn(password=draft.password)
        elif key == "mk_subj":
            payload = MarkerProfileUpdateIn(subjects=[p.strip() for p in val.split(",") if p.strip()])
        elif key == "mk_grade":
            payload = MarkerProfileUpdateIn(grades=_ids(val))
        elif key == "mk_rate":
            name, _, amount = val.partition("=")
            payload = MarkerProfileUpdateIn(subject_rates={name.strip(): float(amount or 0)})
        elif key == "mk_limit":
            payload = MarkerProfileUpdateIn(daily_limit=int(val))
        elif key == "mk_notes":
            payload = MarkerProfileUpdateIn(notes=val)
        await patch_update_marker(int(draft.user_id), payload, db, user)
        return _done("Marker dəyişdi. Şifrə burada göstərilmir.", "/yoxlama", "Yoxlama")
    if key.startswith("op_"):
        from app.routers.open_questions import patch_update_essay_operator, post_create_essay_operator
        from app.schemas.open_questions import EssayOperatorCreateIn, EssayOperatorUpdateIn

        if key == "op_create_x":
            email = re.search(r"\S+@\S+", val)
            await post_create_essay_operator(EssayOperatorCreateIn(full_name=val.split(",")[0][:255], email=email.group(0) if email else "operator@local.az", password=draft.password or "local12"), db, user)
            return _done("Esse operatoru yaradıldı. Şifrə burada göstərilmir.", "/yoxlama", "Yoxlama")
        payload = EssayOperatorUpdateIn()
        if key == "op_phone":
            payload = EssayOperatorUpdateIn(phone=val)
        elif key == "op_pass":
            payload = EssayOperatorUpdateIn(password=draft.password)
        elif key == "op_course":
            payload = EssayOperatorUpdateIn(course_ids=_ids(val))
        elif key == "op_subj":
            payload = EssayOperatorUpdateIn(subjects=[p.strip() for p in val.split(",") if p.strip()])
        elif key == "op_perm":
            payload = EssayOperatorUpdateIn(can_approve_results=_bool(val) is not False)
        await patch_update_essay_operator(int(draft.user_id), payload, db, user)
        return _done("Esse operatoru dəyişdi.", "/yoxlama", "Yoxlama")
    if key.startswith("st_"):
        from app.routers.answer_sheet_stocks import update_answer_sheet_stock
        from app.schemas.answer_sheet_stocks import AnswerSheetStockUpdate

        payload = AnswerSheetStockUpdate(description=val) if key == "st_desc" else AnswerSheetStockUpdate(is_active=flag)
        await update_answer_sheet_stock(int(draft.order_id), payload, db, user)
        return _done("Stok dəyişdi.", "/answer-sheets", "Kartlar")
    if key.startswith("pr_"):
        from app.routers.answer_sheet_presets import update_answer_sheet_preset
        from app.schemas.sheet_presets import AnswerSheetPresetUpdate

        payload = AnswerSheetPresetUpdate(description=val) if key == "pr_desc" else AnswerSheetPresetUpdate(is_active=flag)
        await update_answer_sheet_preset(int(draft.order_id), payload, db, user)
        return _done("Şablon dəyişdi.", "/answer-sheets", "Kartlar")
    if key.startswith("fm_"):
        from app.routers.scoring_formula_presets import create_formula_preset, update_formula_preset
        from app.schemas.scoring_formula_presets import ScoringFormulaPresetCreate, ScoringFormulaPresetUpdate

        if key == "fm_create_x":
            slug = re.sub(r"[^a-z0-9]+", "_", norm_az(val.split(",")[0]))[:48] or "formul"
            await create_formula_preset(ScoringFormulaPresetCreate(slug=slug, label=val.split(",")[0][:128], description=val, engine="weighted_linear" if "weighted" in val else "raw_sum"), db, user)
            return _done("Formula yaradıldı.", "/admin/scoring", "Formula")
        payload = {
            "fm_code": lambda: ScoringFormulaPresetUpdate(slug=val),
            "fm_desc": lambda: ScoringFormulaPresetUpdate(description=val),
            "fm_sort": lambda: ScoringFormulaPresetUpdate(sort_order=int(val)),
        }[key]()
        await update_formula_preset(int(draft.order_id), payload, db, user)
        return _done("Formula dəyişdi.", "/admin/scoring", "Formula")
    if key.startswith("pf_"):
        from app.routers.exam_scoring_profiles import update_scoring_profile
        from app.schemas.exam_scoring_profiles import ExamScoringProfileUpdate

        payload = ExamScoringProfileUpdate(description=val) if key == "pf_desc" else ExamScoringProfileUpdate(category=val) if key == "pf_bind" else ExamScoringProfileUpdate(formula_config=json.loads(val) if val.startswith("{") else {"note": val})
        await update_scoring_profile(int(draft.order_id), payload, None, db, user)
        return _done("Profil dəyişdi.", "/admin/scoring", "Profil")
    if key.startswith("sb_"):
        from app.routers.question_bank import update_bank_subject
        from app.schemas.bank_subjects import BankSubjectUpdate

        payload = {
            "sb_code": lambda: BankSubjectUpdate(short_code=val),
            "sb_desc": lambda: BankSubjectUpdate(description=val),
            "sb_sort": lambda: BankSubjectUpdate(sort_order=int(val)),
            "sb_active": lambda: BankSubjectUpdate(is_active=flag),
        }[key]()
        await update_bank_subject(int(draft.order_id), payload, db, user, None)
        return _done("Bank fənni dəyişdi.", "/question-bank", "Bank")
    if key == "of_cur":
        from app.routers.booklet_sales import patch_offer
        from app.schemas.booklet_sales import BookletCourseOfferPatch

        await patch_offer(int(draft.order_id), BookletCourseOfferPatch(currency=val[:8]), db, user)
        return _done("Kitabça valyutası dəyişdi.", "/sales-tools", "Satış")
    if key == "ls_cur":
        from app.routers.course_exam_sales import patch_listing
        from app.schemas.course_exam_sales import CourseExamListingPatch

        await patch_listing(int(draft.order_id), CourseExamListingPatch(currency=val[:8]), db, user)
        return _done("Satış siyahısı valyutası dəyişdi.", "/courses/1?tab=exam-sales", "Satış")
    if key.startswith("key_"):
        from app.routers.exams import save_answer_key
        from app.schemas.exams import AnswerKeyItem

        exam = await db.get(Exam, int(draft.exam_id))
        rows = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == int(draft.exam_id), AnswerKey.variant == "A"))).all())
        by_n = {int(r.question_number): r for r in rows}
        payload = []
        count = int(exam.question_count or 0) if exam else 0
        for n in range(1, count + 1):
            row = by_n.get(n)
            item = AnswerKeyItem(
                question_number=n,
                correct_answer=(row.correct_answer if row else ""),
                points=float(val) if key == "key_points" and n == int(draft.from_q) else float(row.points if row else 1),
                accepted_answers=[p.strip() for p in val.split(",") if p.strip()] if key == "key_extra" and n == int(draft.from_q) else (row.accepted_answers if row else None),
                tolerance=float(val) if key == "key_tol" and n == int(draft.from_q) else (row.tolerance if row else None),
            )
            payload.append(item)
        await save_answer_key(int(draft.exam_id), payload, "A", "", db, user)
        return _done("Cavab açarı dəyişdi.", f"/exams/yarat?exam={draft.exam_id}&wizardStep=2", "Cavab açarı")
    if key.startswith("rv_") or key == "task_status":
        from app.routers.open_questions import patch_reassign_task, post_approval_task_decision, post_bulk_approve_tasks
        from app.schemas.open_questions import BulkApproveTasksIn, ReassignTaskIn, ReviewTaskActionIn

        if key == "rv_bulk":
            ids = list((await db.scalars(select(EssayTaskAssignment.id).limit(20))).all())
            await post_bulk_approve_tasks(BulkApproveTasksIn(task_ids=ids or [1], review_notes=val), db, user)
            return _done("Toplu təsdiq qeydi yazıldı.", "/yoxlama", "Yoxlama")
        if key == "task_status":
            await patch_reassign_task(int(draft.order_id), ReassignTaskIn(status=val if val in {"pending", "assigned", "revision_requested"} else "revision_requested"), db, user)
            return _done("Tapşırıq statusu dəyişdi.", "/yoxlama", "Yoxlama")
        action = {"rv_reject": "reject", "rv_return": "return_revision", "rv_edit": "edit_approve", "rv_note": "approve", "rv_reopen": "return_revision"}[key]
        await post_approval_task_decision(
            int(draft.order_id),
            ReviewTaskActionIn(action=action, approved_points=float(val) if key == "rv_edit" else None, review_notes=None if key == "rv_edit" else val),
            db,
            user,
        )
        return _done("Yoxlama qərarı yazıldı.", "/yoxlama", "Yoxlama")
    if key == "cert_reason":
        from app.routers.certificates import RevokeIn, revoke

        cert = await db.scalar(select(Certificate).where(Certificate.student_id == int(draft.student_id)).order_by(Certificate.id.desc()))
        if cert is None:
            return BrainActionResult(answer="Sertifikat tapılmadı.", spoken_text="Sertifikat yoxdur.")
        await revoke(cert.id, RevokeIn(reason=val), user, db)
        return _done("Sertifikat ləğv olundu.", "/certificates", "Sertifikatlar")
    if key == "pay_note":
        from app.routers.open_questions import post_create_marker_payout
        from app.schemas.open_questions import CreateMarkerPayoutIn

        amount = re.search(r"\d+(?:[.,]\d+)?", val.replace(",", "."))
        marker = await db.get(MarkerProfile, int(draft.user_id))
        await post_create_marker_payout(CreateMarkerPayoutIn(marker_user_id=int(marker.user_id if marker else draft.user_id), amount_azn=float(amount.group(0)) if amount else 1, note=val), db, user)
        return _done("Yoxlayan ödənişi yazıldı.", "/yoxlama", "Yoxlama")
    if key == "award_note":
        from app.routers.bonuses import manual_award
        from app.schemas.bonuses import ManualAwardCreate

        await manual_award(ManualAwardCreate(student_id=int(draft.student_id), reward_id=int(draft.order_id), note=val, exam_id=draft.exam_id), db, user)
        return _done("Bonus qeydlə verildi.", "/admin/bonuses", "Bonuslar")
    if key == "wallet_note":
        from app.routers.courses import adjust_course_wallet
        from app.schemas.courses import CourseWalletAdjustRequest

        amount = re.search(r"-?\d+(?:[.,]\d+)?", val.replace(",", "."))
        await adjust_course_wallet(int(draft.course_id), CourseWalletAdjustRequest(amount=float(amount.group(0)) if amount else 1, note=val), db, user)
        return _done("Balans qeydlə düzəldi.", f"/courses/{draft.course_id}", "Kurs")
    if key in {"nt_kind", "nt_data"}:
        from app.routers.admin_notifications import create_broadcast
        from app.schemas.notifications import PushCampaignCreate

        data = None
        if key == "nt_data":
            try:
                data = json.loads(val)
            except json.JSONDecodeError:
                data = {"note": val}
        await create_broadcast(PushCampaignCreate(title="Bildiriş", body=val, kind=val[:32] if key == "nt_kind" else "broadcast", data=data), user, db)
        return _done("Bildiriş göndərildi.", "/admin/notifications", "Bildiriş")
    if key == "src_name":
        denied = _admin_only(user)
        if denied:
            return denied
        row = await db.get(AiBrainSource, int(draft.order_id))
        if row is None:
            return BrainActionResult(answer="Mənbə tapılmadı.", spoken_text="Mənbə yoxdur.")
        row.name = val[:255]
        await db.commit()
        return _done("Mənbə adı dəyişdi.", "/ai-brain", "AI Beyni")
    if key in {"plat_scan", "plat_close"}:
        from app.routers.tickets import set_exam_course_price
        from app.schemas.tickets import ExamCoursePriceSet

        exam = await db.get(Exam, int(draft.exam_id))
        await set_exam_course_price(
            int(draft.exam_id),
            ExamCoursePriceSet(course_id=int(draft.course_id), price_amount=float(exam.list_price_amount or 0) if exam else 0, is_active=False if key == "plat_close" else True, grant_scan_price_cents=int(val) if key == "plat_scan" else None),
            db,
            user,
        )
        return _done("Platform imtahan qiyməti dəyişdi.", "/admin/ticket-sales", "Satış")
    if key == "as_exam":
        from app.routers.courses import create_course_sheet_assignment
        from app.schemas.courses import CourseSheetAssignmentCreate

        await create_course_sheet_assignment(int(draft.course_id), CourseSheetAssignmentCreate(preset_id=int(val), exam_id=int(draft.exam_id), note="Beyin"), db, user)
        return _done("Kart təyin olundu.", f"/courses/{draft.course_id}", "Kurs")
    if key == "bk_pay":
        from app.routers.booklet_sales import confirm_order
        from app.schemas.booklet_sales import BookletOrderConfirm

        await confirm_order(int(draft.order_id), _req(), BookletOrderConfirm(payment_method=val.strip()), db, user)
        return _done("Kitabça sifarişi təsdiqləndi.", "/sales-tools", "Satış")
    if key == "ai_run":
        from app.routers.open_questions import post_configure_exam_grading
        from app.schemas.open_questions import ConfigureExamGradingIn

        await post_configure_exam_grading(int(draft.exam_id), ConfigureExamGradingIn(mode="ai", run_ai_now=True), db, user)
        return _done("Yoxlama quruldu və AI işə salındı.", "/yoxlama", "Yoxlama")
    if key == "book_claude":
        from app.routers.ai_brain_books import reread_page

        await reread_page(int(draft.order_id), int(val), True, db, user)
        return _done("Dərslik səhifəsi Claude ilə oxundu.", "/ai-brain", "AI Beyni")
    if key == "open_note":
        from app.routers.scans import save_essay_grade
        from app.schemas.scans import EssayGradeRequest

        nums = re.findall(r"\d+(?:[.,]\d+)?", val.replace(",", "."))
        result = await db.scalar(select(ScanResult).join(ScanSession, ScanResult.session_id == ScanSession.id).where(ScanSession.exam_id == int(draft.exam_id)).order_by(ScanResult.id.desc()))
        if result is None:
            return BrainActionResult(answer="Skan nəticəsi yoxdur.", spoken_text="Nəticə yoxdur.")
        await save_essay_grade(result.id, EssayGradeRequest(question_number=int(float(nums[0])) if nums else 1, awarded_points=float(nums[1]) if len(nums) > 1 else 1, notes=val), db, user)
        return _done("Açıq sual balı və qeydi yazıldı.", f"/yoxlama/{draft.exam_id}", "Yoxlama")
    if key == "bulk_now":
        from app.routers.tickets import create_bulk_orders
        from app.schemas.tickets import TicketBulkOrderCreate

        await create_bulk_orders(int(draft.order_id), TicketBulkOrderCreate(student_ids=_ids(val) or [1], auto_confirm=True, notes=val), db, user)
        return _done("Toplu sifariş dərhal təsdiqləndi.", "/students", "Biletlər")
    if key == "app_reason":
        from app.routers.course_exam_sales import cancel_application, reject_application
        from app.schemas.exam_sale_applications import ExamSaleApplicationCancel, ExamSaleApplicationReject

        if "legv" in (draft.role or "") or True:
            try:
                await reject_application(int(draft.order_id), ExamSaleApplicationReject(reason=val), db, user)
            except HTTPException:
                await cancel_application(int(draft.order_id), ExamSaleApplicationCancel(reason=val), db, user)
        return _done("Müraciət səbəblə bağlandı.", "/sales-tools?tab=applications", "Satış")
    if key == "room_name":
        from app.routers.course_rooms import RoomIn, add_room

        nums = _ids(val)
        await add_room(int(draft.course_id), RoomIn(name=(val.split()[0] if val else "Otaq")[:32], capacity=nums[-1] if nums else 20), db, user)
        return _done("Otaq yaradıldı.", f"/courses/{draft.course_id}?tab=exam-sales", "Oturacaq")
    if key == "topic_ai":
        from app.routers.exam_topics import AiStructureIn, ai_structure_topics

        grade = re.search(r"\b([1-9]|1[01])\b", val)
        await ai_structure_topics(AiStructureIn(raw_text=val, title=val.split(",")[0][:255], grade_level=int(grade.group(1)) if grade else None), db, user)
        return _done("Mövzu strukturu alındı.", "/topics", "Mövzular")
    if key in {"rg_slug", "ar_slug", "vn_addr"}:
        from app.routers.regions import AreaCreate, RegionCreate, VenueCreate, admin_create_area, admin_create_region, admin_create_venue

        parts = [p.strip() for p in val.split(",") if p.strip()]
        name = parts[0] if parts else "Yer"
        slug = re.sub(r"[^a-z0-9]+", "-", norm_az(parts[1] if len(parts) > 1 else name))[:64] or "yer"
        sort = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        if key == "rg_slug":
            await admin_create_region(RegionCreate(name=name, slug=slug, sort_order=sort), db, user)
        elif key == "ar_slug":
            await admin_create_area(int(draft.order_id), AreaCreate(name=name, slug=slug, sort_order=sort), db, user)
        else:
            await admin_create_venue(int(draft.order_id), VenueCreate(name=name, address=parts[1] if len(parts) > 1 else val), db, user)
        return _done("Yer yaradıldı.", "/admin/regions", "Yerlər")
    if key == "sale_courses":
        from app.routers.admin_course_exam_sales import admin_publish_exam
        from app.schemas.course_exam_sales import AdminSalePublishPatch

        await admin_publish_exam(int(draft.exam_id), AdminSalePublishPatch(published=True, all_courses=False, course_ids=_ids(val)), db, user)
        return _done("Satış seçilmiş kurslara açıldı.", "/admin/exam-sales", "Satış")
    if key == "ai_design":
        from app.routers.answer_sheets import AnswerSheetAiDesignIn, ai_design_answer_sheet

        await ai_design_answer_sheet(AnswerSheetAiDesignIn(prompt=val, exam_hint=val[:500]), db, user)
        return _done("Kart dizaynı hazırlandı.", "/answer-sheets", "Kartlar")
    if key == "pay_sync":
        from app.routers.payments import sync_payment_intent

        row = await db.get(PaymentIntent, int(draft.order_id))
        if row is None:
            return BrainActionResult(answer="Ödəniş tapılmadı.", spoken_text="Ödəniş yoxdur.")
        out = await sync_payment_intent(row.public_id, db)
        return _done(f"Ödəniş vəziyyəti: {getattr(out, 'status', 'yoxlandı')}.", "/payments", "Ödəniş")
    if key == "tix_pay":
        from app.routers.payments import student_ticket_checkout
        from app.schemas.payments import StudentTicketCheckoutCreate

        out = await student_ticket_checkout(int(draft.order_id), _req(), StudentTicketCheckoutCreate(), db, user, None)
        url = getattr(out, "checkout_url", "") or ""
        return _done(f"Bilet ödənişi başladıldı. {url}".strip(), "/payments", "Ödəniş")
    if key == "wallet_top":
        from app.routers.payments import wallet_topup
        from app.schemas.payments import WalletTopupCreate

        out = await wallet_topup(WalletTopupCreate(course_id=int(draft.course_id), amount=float(val)), _req(), db, user)
        url = getattr(out, "checkout_url", "") or ""
        return _done(f"Balans artırma başladıldı. {url}".strip(), "/payments", "Ödəniş")
    if key == "set_create_x":
        from app.routers.ai_brain_sets import create_set
        from app.schemas.ai_brain import AiBrainSetCreate, AiBrainSetSubjectIn

        await create_set(AiBrainSetCreate(title=val.split(",")[0][:255], format="buraxilis_9", sector="az", grade_level=9, subjects=[AiBrainSetSubjectIn(code="riyaziyyat", subject="riyaziyyat", count=10)], order="topic" if "movzu" in norm_az(val) else "difficulty", sample_id=int(re.search(r"\d+", val).group(0)) if "numune" in norm_az(val) and re.search(r"\d+", val) else None), db, user)
        return _done("Dəst yaradıldı.", "/ai-brain", "AI Beyni")
    if key == "top_create_x":
        from app.routers.ai_brain import create_topic
        from app.schemas.ai_brain import AiBrainTopicCreate

        await create_topic(AiBrainTopicCreate(exam_kind="buraxilis_9", subject_name="Riyaziyyat", topic_title=val.split(",")[0][:512], subtopic_title=val if "alt" in norm_az(val) else None, sort_order=int(re.search(r"\d+", val).group(0)) if re.search(r"\d+", val) else 0), db, user)
        return _done("Mövzu yaradıldı.", "/ai-brain", "AI Beyni")
    if key == "bookent_x":
        from app.routers.courses import create_booklet_entry
        from app.schemas.courses import CourseBookletEntryCreate

        await create_booklet_entry(int(draft.course_id), CourseBookletEntryCreate(mode="anonymous" if "adsiz" in norm_az(val) or "anon" in norm_az(val) else "named", grade_level=9, language_section="az", exam_type_slug="sinif", block_code=val if "blok" in norm_az(val) else None, display_name=val[:255]), db, user)
        return _done("Kitabça qeydiyyatı yazıldı.", f"/courses/{draft.course_id}", "Kurs")
    if key == "dist_x":
        from app.routers.open_questions import post_distribute_tasks
        from app.schemas.open_questions import DistributeTasksIn

        mode = "manual" if "manual" in val or "el" in norm_az(val) else "mixed" if "qaris" in norm_az(val) else "auto"
        await post_distribute_tasks(DistributeTasksIn(exam_id=int(draft.exam_id), distribution_mode=mode, subject_name=val, quantity=int(re.search(r"\d+", val).group(0)) if re.search(r"\d+", val) else None), db, user)
        return _done("Açıq suallar paylandı.", "/yoxlama", "Yoxlama")
    if key == "scan_tgt":
        from app.routers.scans import set_session_courses
        from app.schemas.scans import ScanSessionCoursesUpdate

        await set_session_courses(int(draft.order_id), ScanSessionCoursesUpdate(course_ids=[int(draft.course_id)]), db, user)
        return _done("Skan partiyasının hədəf kursu yazıldı.", "/scan", "Skan")
    if key == "commit_set":
        from app.routers.ai_brain_sets import commit_set
        from app.schemas.ai_brain import AiBrainSetCommit

        await commit_set(int(draft.order_id), AiBrainSetCommit(course_id=draft.course_id, exam_id=draft.exam_id, only_approved="tesdiq" in norm_az(val)), db, user)
        return _done("Dəst banka yazıldı.", "/ai-brain", "AI Beyni")
    if key == "commit_test":
        from app.routers.ai_brain_tests import commit_questions
        from app.schemas.ai_brain import AiBrainTestCommit

        ids = _ids(val)
        if not ids:
            ids = list((await db.scalars(select(AiBrainTestQuestion.id).where(AiBrainTestQuestion.test_id == int(draft.order_id)))).all())
        await commit_questions(int(draft.order_id), AiBrainTestCommit(question_ids=ids), db, user)
        return _done("Seçilmiş test sualları banka yazıldı.", "/ai-brain", "AI Beyni")
    if key == "import_tgt":
        from app.models.entities import AiBrainSourceItem
        from app.routers.ai_brain_sources import import_items
        from app.schemas.ai_brain import AiBrainImportItem, AiBrainImportRequest

        item = await db.scalar(select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == int(draft.order_id)).limit(1))
        if item is None:
            return BrainActionResult(answer="Mənbədə kitab yoxdur.", spoken_text="Kitab yoxdur.")
        target = "test" if "test" in norm_az(val) else "sample" if "numune" in norm_az(val) else "book"
        await import_items(int(draft.order_id), AiBrainImportRequest(items=[AiBrainImportItem(id=item.id, sector=item.sector or "az", subject=item.subject or "riyaziyyat", grade_level=item.grade_level or 9, title=item.title)], target=target, format="buraxilis_9" if target != "book" else None), db, user)
        return _done("Mənbə idxalı başladı.", "/ai-brain", "AI Beyni")
    if key in {"ai_gen_x", "compose_x", "brain_gen_x", "free_counts", "commit_ai"}:
        if key == "ai_gen_x":
            from app.routers.question_bank import ai_generate_questions

            await ai_generate_questions(db, user, "prompt", val, None, 5, "essay" if "esse" in norm_az(val) or "essay" in val else "mcq", "hard" if "cetin" in norm_az(val) else "medium", await _subject_id(db, val), "dim" if "dim" in norm_az(val) else None, None, None, None)
        elif key == "compose_x":
            from app.routers.exams import compose_from_materials

            await compose_from_materials(val, "", int(re.search(r"\d+", val).group(0)) if re.search(r"\d+", val) else 10, "essay" if "esse" in norm_az(val) else "mcq", "hard" if "cetin" in norm_az(val) else "medium", "prompt", val if "fenn" in norm_az(val) else "", None, db, user)
        elif key == "brain_gen_x":
            from app.routers.ai_brain import generate_brain_questions
            from app.schemas.ai_brain import BrainGenerateRequest, BrainGenerateSubjectSpec

            out = await generate_brain_questions(BrainGenerateRequest(exam_kind="buraxilis_9", subjects=[BrainGenerateSubjectSpec(subject_name=val.split(",")[0][:128] or "Riyaziyyat", count=5, difficulty="hard" if "cetin" in norm_az(val) else "medium")], qtype="essay" if "esse" in norm_az(val) else "mcq"), db, user)
            items = [_brain_item(q) for q in out.questions]
            done = _done(f"{len(items)} sual hazırlandı." if items else "Sual yaranmadı.", "/ai-brain", "AI Beyni")
            payload = json.dumps({"kind": "buraxilis_9", "questions": items}, ensure_ascii=False)
            if items and len(payload) <= 7900:
                done.cards = list(done.cards or []) + [{"kind": "pending", "title": "", "to": "brainq:" + payload}]
            return done
        elif key == "commit_ai":
            from app.routers.question_bank import ai_commit_questions
            from app.schemas.ai_question_generate import AiCommitItem, AiCommitRequest

            await ai_commit_questions(AiCommitRequest(questions=[AiCommitItem(stem=val or "Sual")], subject_id=await _subject_id(db, val), exam_id=draft.exam_id, start_order_index=int(re.search(r"\d+", val).group(0)) if re.search(r"\d+", val) else None), db, user)
        elif key == "free_counts":
            from app.routers.course_exams import NewExamIn, SubjectIn, create_course_exam

            subjects = []
            title_bits = []
            for part in [p.strip() for p in val.split(",") if p.strip()]:
                hit = re.search(r"^(.*\S)\s+(\d{1,3})$", part)
                if hit:
                    subjects.append(SubjectIn(title=hit.group(1)[:80], count=int(hit.group(2))))
                else:
                    title_bits.append(part)
            if not subjects:
                return BrainActionResult(answer="Fənn və sual sayını yazın. Məsələn: Riyaziyyat 20.", spoken_text="Fənn sayı yoxdur.")
            out = await create_course_exam(
                NewExamIn(course_id=int(draft.course_id), title=(" ".join(title_bits) or "Sərbəst imtahan")[:200], format="serbest_1", subjects=subjects),
                db,
                user,
            )
            return _done(f"Sərbəst imtahan yaradıldı: №{out['exam_id']}.", f"/exams/yarat?exam={out['exam_id']}&wizardStep=2", "İmtahan")
        return _done("AI yazısı tamamlandı.", "/ai-brain", "AI")
    if key == "child_x":
        from app.routers.exam_sessions import add_children
        from app.schemas.exam_sessions import ExamSessionChildrenAdd, SessionGradeSpec

        grade = int(re.search(r"\b([1-9]|1[01])\b", val).group(1)) if re.search(r"\b([1-9]|1[01])\b", val) else 9
        await add_children(int(draft.order_id), ExamSessionChildrenAdd(grades=[SessionGradeSpec(grade_level=grade, language_section="az", question_count=int(re.search(r"\d+", val).group(0)) if "sual" in norm_az(val) and re.search(r"\d+", val) else None, label=val[:64])], use_dim_preset="dim" in norm_az(val)), db, user)
        return _done("Sessiyaya sinif əlavə olundu.", "/exams", "Sessiyalar")
    if key == "kassa_price":
        from app.routers.tickets import ensure_course_kassa_ticket
        from app.schemas.tickets import KassaEnsureIn

        await ensure_course_kassa_ticket(int(draft.course_id), KassaEnsureIn(exam_id=int(draft.exam_id), price_amount=float(val)), db, user)
        return _done("Kassa bileti qiymətlə hazırlandı.", f"/courses/{draft.course_id}", "Kassa")
    if key in {"sold_pdf", "sold_f", "report_x", "sold_xlsx", "sess_xlsx", "tpl_xlsx", "set_office", "preset_pdf", "cert_pdf", "booklet_docx", "course_card", "bkl_pdf", "bkl_2c", "bkl_2cd", "bkl_html", "html_doc", "bkl_doc", "bkl_dim", "dz_pdf", "bkl_cover", "crs_covers", "sale_one", "admit_pdf", "cert_prev", "bound_pdf", "qc_pdf", "sheet_get", "scan_csv", "scan_json", "fin_csv", "ext_book", "acar_csv", "poster_png", "sheet_old", "tix_card", "poster_story", "sale_jpg", "adm_csv", "crs_csv", "adm_fcsv", "crs_fcsv", "set_file", "admit_jpg", "set_ok", "af_html", "af_look", "af_brand", "bkv_page", "cov_view", "png_exam", "png_dz", "skn_img", "pg_img", "as_img", "ds_img", "crp_img", "rev_scan", "cnt_prev", "acq_view", "ext_look", "bkl_prt", "room_prt", "bk_read", "fmt_page", "bon_open", "own_look", "det_look", "crs_res", "nq_look", "pg_list", "qc_prt", "note_see", "seas_see", "cert_see", "rdy_see", "dash_see", "item_see", "rank_see", "onl_see", "bk_top", "over_see", "rate_see", "home_see", "rep_see", "summ_see", "fin_look", "ast_see", "att_see", "scn_see", "qst_see", "bnk_see", "oq_see", "que_see", "mrk_see", "fin_see", "ent_see", "prt_see", "mkt_see", "chk_see", "apl_see", "iss_see", "map_see", "bon_see", "mov_see", "tpk_see", "wal_see", "opr_see", "scr_see", "sht_see", "sal_see", "b2c_see", "ord_see", "psh_see", "rwd_see", "prf_see", "act_see", "cpg_see", "cand_see", "rd_see", "seat_see", "bk_see", "set_see", "hard_see", "unr_see", "chat_see", "ess_see", "csov_see", "csl_see", "kas_see", "atix_see", "free_see", "ctix_see", "bord_see", "sess_see", "cex_see", "mcex_see", "onls_see", "oacc_see", "cstu_see", "opsl_see", "oact_see", "plat_see", "bnote_see", "bsum_see", "card_see", "usr_see", "subj_see", "bankq_see", "mark_see", "eop_see", "task_see", "aiov_see", "appr_see", "oqf_see", "pub_see", "stk_see", "ait_see", "aitq_see", "samp_see", "src_see", "aim_see", "aitp_see", "cpex_see", "fmla_see", "etyp_see", "stor_see", "scanm_see", "pushs_see", "integ_see", "asht_see", "listn_see", "appl_see", "form_see", "smap_see", "cver_see", "bres_see", "pric_see", "scou_see", "nws_see", "akey_see", "wtxn_see", "bcat_see", "boff_see", "bsts_see", "b2cl_see", "b2ca_see", "atlg_see", "acso_see", "cab_see", "scns_see", "crls_see", "crdt_see", "exls_see", "exdt_see", "ssdt_see", "adst_see", "adsx_see", "adsp_see", "cssx_see", "cssp_see", "crst_see", "opsd_see", "scdt_see", "srdt_see", "pubx_see", "sctl_see", "sctd_see", "brul_see", "bawd_see", "feed_see", "fdst_see", "nprf_see", "oprs_see", "grsm_see", "grit_see", "grdt_see", "baud_see", "scrl_see", "cscp_see", "regn_see", "area_see", "venu_see", "sets_see", "moff_see", "cfre_see", "expr_see", "finl_see", "oqcr_see", "oqex_see", "mtls_see", "mtdt_see", "setd_see", "setf_see", "srcq_see", "smpc_see", "etyd_see", "shtd_see", "stkd_see", "cord_see", "retn_see", "rsum_see", "hist_see", "tchr_see", "scpd_see", "fdet_see", "ldet_see", "lprc_see", "mktd_see", "mkcp_see", "appd_see", "cgrn_see", "egrn_see", "fmtp_see", "omrt_see", "shuu_see", "fcom_see", "pthm_see", "dimm_see", "knws_see", "aavl_see", "abnk_see", "atsrc_see", "atop_see", "tixs_see", "abut_see", "elig_see"}:
        return await _export(db, user, draft, key, val)
    if key == "se_create_x":
        pass
    return BrainActionResult(answer="Bu yazı hələ bağlanmayıb.", spoken_text="Yazı yoxdur.")


def _sale_params(draft: RestDraft | None = None):
    from app.models.entities import TicketOrderStatus

    extra = _x(draft) if draft is not None else {}
    grade = extra.get("grade") or None
    section = extra.get("section") or None
    category = extra.get("category") or None
    language = extra.get("language") or None
    search = extra.get("search") or None
    return {
        "date_from": None,
        "date_to": None,
        "exam_id": None,
        "grade_level": int(grade) if grade else None,
        "language_section": section if section in {"az", "rus"} else None,
        "exam_category": str(category) if category else None,
        "foreign_language": language if language in {"ingilis", "alman", "fransiz", "rus"} else None,
        "search": str(search) if search else None,
        "status": TicketOrderStatus.CONFIRMED,
    }


async def _export(db, user, draft: RestDraft, key: str, val: str):
    n = norm_az(val)
    if key in {"sold_pdf", "sold_f"} and not (key == "sold_f" and _x(draft).get("fmt") == "excel"):
        parts = "both"
        if re.search(r"kart", n) and not re.search(r"\buz", n):
            parts = "sheet"
        elif re.search(r"\buz", n) and not re.search(r"kart", n):
            parts = "cover"
        params = _sale_params(draft if key == "sold_f" else None)
        if user.role == UserRole.ADMIN and draft.course_id is None:
            from app.models.entities import TicketOrderStatus
            from app.routers.admin_ticket_orders import admin_sales_covers

            await admin_sales_covers(None, None, TicketOrderStatus.CONFIRMED, None, None, params["grade_level"], params["language_section"], params["exam_category"], params["foreign_language"], params["search"], parts, db, user)
        else:
            from app.routers.tickets import course_sales_covers

            await course_sales_covers(int(draft.course_id), db, user, params, parts)
        return _done("Satılmış bilet PDF-i hazırlandı.", "/students" if key == "sold_f" else "/admin/ticket-sales", "Satış")
    if key == "sold_xlsx" or (key == "sold_f" and _x(draft).get("fmt") == "excel"):
        params = _sale_params(draft if key == "sold_f" else None)
        if user.role == UserRole.ADMIN and draft.course_id is None:
            from app.models.entities import TicketOrderStatus
            from app.routers.admin_ticket_orders import admin_sales_excel

            await admin_sales_excel(None, None, TicketOrderStatus.CONFIRMED, None, None, params["grade_level"], params["language_section"], params["exam_category"], params["foreign_language"], params["search"], db, user)
        else:
            from app.routers.tickets import course_sales_excel

            await course_sales_excel(int(draft.course_id), db, user, params)
        return _done("Bilet alanlar Excel-i hazırlandı.", "/students" if key == "sold_f" else "/admin/ticket-sales", "Satış")
    if key == "report_x":
        from app.routers.reports import export_excel, export_pdf

        if "excel" in n:
            await export_excel(int(draft.exam_id), db, user)
            return _done("Nəticə hesabatı Excel hazırlandı.", f"/reports?exam={draft.exam_id}", "Nəticələr")
        await export_pdf(int(draft.exam_id), db, user)
        return _done("Nəticə hesabatı PDF hazırlandı.", f"/reports?exam={draft.exam_id}", "Nəticələr")
    if key == "tpl_xlsx":
        from app.routers.exams import download_answer_key_template

        await download_answer_key_template(int(draft.exam_id), db, user)
        return _done("Cavab açarı şablonu hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "sess_xlsx":
        from app.routers.exam_sessions import download_session_answer_key_template

        await download_session_answer_key_template(int(draft.order_id), db, user)
        return _done("Sessiya cavab açarı şablonu hazırlandı.", "/exams", "Sessiyalar")
    if key == "set_office":
        from app.routers.ai_brain_sets import export_docx, export_xlsx

        phrase = str(_x(draft).get("phrase") or "")
        approved = "tesdiq" in phrase or "tesdiq" in n
        if "excel" in n or "xlsx" in n or "excel" in phrase or "xlsx" in phrase:
            await export_xlsx(int(draft.order_id), db, user)
            return _done("Dəst Excel hazırlandı.", "/ai-brain", "AI Beyni")
        teacher = "muellim" in phrase or "teacher" in phrase or "muellim" in n or "teacher" in n
        await export_docx(int(draft.order_id), teacher, approved, db, user)
        return _done("Dəst müəllim Word hazırlandı." if teacher else "Dəst Word hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "preset_pdf":
        from app.routers.answer_sheet_presets import preview_answer_sheet_preset_pdf

        await preview_answer_sheet_preset_pdf(int(draft.order_id), db, user)
        return _done("Şablon PDF hazırlandı.", "/designer", "Şablon")
    if key == "cert_pdf":
        from app.routers.certificates import my_certificate_pdf, staff_pdf

        if user.role == UserRole.STUDENT:
            await my_certificate_pdf(int(draft.order_id), _req(), user, db)
        else:
            await staff_pdf(int(draft.order_id), _req(), user, db)
        return _done("Sertifikat PDF hazırlandı.", "/certificates", "Sertifikatlar")
    if key == "booklet_docx":
        from app.routers.exams import download_question_booklet_docx

        variant = (val or "A").strip().upper()[:1] or "A"
        await download_question_booklet_docx(int(draft.exam_id), db, user, "", "", "", "", "", variant, None)
        return _done("İmtahan sual kitabçası Word hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key in {"course_card", "tix_card"}:
        from app.routers.course_exams import course_exam_card
        from app.routers.tickets import course_sales_covers
        from app.services.course_sale_access import sale_access

        course_id = draft.course_id
        exam_row = await db.get(Exam, int(draft.exam_id))
        if course_id is None:
            course_id = exam_row.course_id if exam_row is not None else None
        acc = await sale_access(db, exam_row, int(course_id)) if exam_row is not None and course_id else None
        if key == "tix_card" or (acc is not None and acc.ticket_required):
            params = _sale_params()
            params["exam_id"] = int(draft.exam_id)
            await course_sales_covers(int(course_id), db, user, params, "sheet")
            return _done("Şagird adına cavab kartı hazırlandı.", f"/courses/{course_id}", "Kurs")
        await course_exam_card(int(draft.exam_id), int(course_id), "", "", db, user)
        return _done("Kurs imtahanı cavab kartı hazırlandı.", f"/courses/{draft.course_id}", "Kurs")
    if key in {"bkl_pdf", "bkl_2c"}:
        from app.routers.exams import download_question_booklet_full

        variant = (val or "A").strip().upper()[:1] or "A"
        columns = 2 if key == "bkl_2c" else 1
        await download_question_booklet_full(int(draft.exam_id), db, user, "", "", "", "", "", variant, None, columns, True, True, "auto")
        return _done("2 sütunlu sual kitabçası PDF hazırlandı." if key == "bkl_2c" else "İmtahan sual kitabçası PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bkl_html":
        from app.routers.exams import preview_question_booklet_html

        variant = (val or "A").strip().upper()[:1] or "A"
        exam_row = await db.get(Exam, int(draft.exam_id))
        await preview_question_booklet_html(int(draft.exam_id), db, user, str(exam_row.description or "") if exam_row else "", "", "", "Təhsil müəssisəsi", "", variant, None, 1, True, True)
        return _done("Sual kitabçası HTML preview hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bkl_doc":
        exam_row = await db.get(Exam, int(draft.exam_id))
        extra = _x(draft)
        variant = (val or "A").strip().upper()[:1] or "A"
        subtitle = str(exam_row.description or "") if exam_row else ""
        duration = int(extra.get("dur") or 0) or None
        if extra.get("fmt") == "word":
            from app.routers.exams import download_question_booklet_docx

            await download_question_booklet_docx(int(draft.exam_id), db, user, subtitle, str(extra.get("line1") or ""), str(extra.get("line2") or ""), str(extra.get("inst") or ""), str(extra.get("code") or ""), variant, duration)
            return _done("Sənəd səhifəsi sual kitabçası Word hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
        from app.routers.exams import download_question_booklet_full

        await download_question_booklet_full(int(draft.exam_id), db, user, subtitle, str(extra.get("line1") or ""), str(extra.get("line2") or ""), str(extra.get("inst") or ""), str(extra.get("code") or ""), variant, duration, 1, True, True, "auto")
        return _done("Sənəd səhifəsi sual kitabçası PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bkl_dim":
        from app.routers.exams import download_question_booklet_cover

        exam_row = await db.get(Exam, int(draft.exam_id))
        extra = _x(draft)
        variant = (val or "A").strip().upper()[:1] or "A"
        duration = int(extra.get("dur") or 0) or None
        await download_question_booklet_cover(int(draft.exam_id), db, user, str(exam_row.description or "") if exam_row else "", str(extra.get("line1") or ""), str(extra.get("line2") or ""), str(extra.get("inst") or ""), str(extra.get("code") or ""), variant, duration, int(exam_row.course_id) if exam_row and exam_row.course_id else None)
        return _done("DİM üz qapağı PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "dz_pdf":
        from app.routers.answer_sheets import preview_answer_sheet_pdf
        from app.schemas.answer_sheets import AnswerSheetPreviewRequest

        await preview_answer_sheet_pdf(AnswerSheetPreviewRequest(exam_id=0, layout_preset_id=int(draft.order_id), page_index=0), db, user)
        return _done("Dizayner cavab kartı PDF hazırlandı.", "/designer", "Dizayner")
    if key == "bkl_cover":
        from app.routers.exams import download_question_booklet_cover

        variant = (val or "A").strip().upper()[:1] or "A"
        await download_question_booklet_cover(int(draft.exam_id), db, user, "", "", "", "", "", variant, None, None)
        return _done("İmtahan kitabça üz qapağı PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "crs_covers":
        from app.routers.courses import download_booklet_covers_pdf

        grade = _x(draft).get("grade") or None
        section = _x(draft).get("section") or None
        await download_booklet_covers_pdf(int(draft.course_id), db, user, int(grade) if grade else None, section if section in {"az", "rus"} else None)
        return _done("Kurs kitabça üz qapaqları PDF hazırlandı.", f"/courses/{draft.course_id}", "Kurs")
    if key == "sale_one":
        from app.routers.tickets import course_sale_cover_pdf

        phrase = str(_x(draft).get("phrase") or "")
        parts = "both"
        if "yalniz" in phrase and re.search(r"\buz", phrase) and "kart" not in phrase:
            parts = "cover"
        elif "yalniz" in phrase and "kart" in phrase:
            parts = "sheet"
        await course_sale_cover_pdf(int(draft.course_id), int(draft.order_id), db, user, parts)
        return _done("Tək satılmış bilet PDF hazırlandı.", f"/courses/{draft.course_id}", "Satış")
    if key == "admit_pdf":
        if user.role == UserRole.STUDENT:
            from app.routers.student_portal import download_admit_pdf

            await download_admit_pdf(int(draft.order_id), "pdf", user, db)
        else:
            from app.deps import ensure_course_access
            from app.routers.tickets import public_admit_pdf
            from app.services.admit_card import admit_token

            order = await db.get(TicketOrder, int(draft.order_id))
            ticket = await db.get(ExamTicket, order.ticket_id) if order is not None else None
            if ticket is None:
                raise HTTPException(status_code=404, detail="Bilet tapılmadı")
            await ensure_course_access(int(ticket.course_id), user, db)
            await public_admit_pdf(admit_token(int(draft.order_id)), db)
        return _done("Şagird giriş bileti PDF hazırlandı.", "/tickets", "Bilet")
    if key == "admit_jpg":
        if user.role == UserRole.STUDENT:
            from app.routers.student_portal import download_admit_pdf

            await download_admit_pdf(int(draft.order_id), "jpg", user, db)
        else:
            from app.deps import ensure_course_access
            from app.routers.tickets import public_admit_jpeg
            from app.services.admit_card import admit_token

            order = await db.get(TicketOrder, int(draft.order_id))
            ticket = await db.get(ExamTicket, order.ticket_id) if order is not None else None
            if ticket is None:
                raise HTTPException(status_code=404, detail="Bilet tapılmadı")
            await ensure_course_access(int(ticket.course_id), user, db)
            await public_admit_jpeg(admit_token(int(draft.order_id)), db)
        return _done("Giriş bileti JPG hazırlandı.", "/tickets", "Bilet")
    if key == "cert_prev":
        from app.routers.certificates import preview_pdf

        await preview_pdf(int(draft.program_id), _req(), user, db)
        return _done("Sertifikat proqramı önizləmə PDF hazırlandı.", "/certificates", "Sertifikatlar")
    if key in {"qc_pdf", "qc_prt"}:
        from app.routers.answer_sheet_stocks import catalog_card_pdf
        from app.schemas.answer_sheet_stocks import CatalogCardPdfBody

        exam_row = await db.get(Exam, int(draft.exam_id))
        gc = dict(exam_row.grading_config or {}) if exam_row is not None else {}
        runs = gc.get("kind_runs") if isinstance(gc.get("kind_runs"), list) and gc.get("kind_runs") else gc.get("booklet_sections")
        kind_runs = [row for row in (runs or []) if isinstance(row, dict)]
        title = str(gc.get("answer_card_title") or "").strip() or None
        subtitle = str(gc.get("answer_card_subtitle") or "").strip() or None
        session_id = int(_x(draft).get("session") or 0) or None
        await catalog_card_pdf(
            CatalogCardPdfBody(
                card_name=_ready_card_name(exam_row),
                kind_runs=kind_runs,
                question_count=int(exam_row.question_count or 0) if exam_row is not None else 0,
                session_id=session_id,
                header_title=title,
                header_subtitle=subtitle,
            ),
            "pdf",
            db,
            user,
        )
        return _done("İmtahan quruluşundakı hazır kart çapı hazırlandı." if key == "qc_prt" else "İmtahan quruluşundakı hazır kart PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bound_pdf":
        from app.routers.answer_sheet_stocks import download_answer_sheet_stock_pdf

        exam_row = await db.get(Exam, int(draft.exam_id))
        await download_answer_sheet_stock_pdf(int(exam_row.stock_sheet_id), db, user, int(draft.exam_id))
        return _done("İmtahana bağlı stok kartı PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "sheet_get":
        from app.routers.answer_sheets import download_answer_sheet

        await download_answer_sheet(int(draft.exam_id), db, user)
        return _done("Hazır cavab kartı PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "scan_csv":
        from app.routers.scans import export_results

        await export_results(int(draft.order_id), db, user)
        return _done("Skan nəticə CSV hazırlandı.", "/scan", "Skan")
    if key == "scan_json":
        from app.routers.scans import export_session_reading_json

        await export_session_reading_json(int(draft.order_id), db, user)
        return _done("Skan oxuma JSON hazırlandı.", "/scan", "Skan")
    if key == "fin_csv":
        from app.routers.open_questions import get_finance_export_csv

        n = norm_az(val)
        kind = "courses" if "kurs" in n else "transactions" if "emeliyyat" in n else "markers"
        await get_finance_export_csv(kind, db, user)
        return _done("Açıq sual maliyyə CSV hazırlandı.", "/open-questions", "Maliyyə")
    if key == "ext_book":
        from app.routers.exams import download_external_booklet

        await download_external_booklet(int(draft.exam_id), db, user)
        return _done("Xarici kitabça PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "acar_csv":
        from app.routers.exams import get_answer_key
        from app.services.booklet_layout_spec import resolve_booklet_config

        exam_row = await db.get(Exam, int(draft.exam_id))
        variants = list(resolve_booklet_config(dict(exam_row.grading_config or {}) if exam_row else {}).get("variants") or ["A"])
        for variant in variants:
            await get_answer_key(int(draft.exam_id), variant, "", db, user)
        return _done("Saxlanmış cavab açarı CSV hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "poster_png":
        from app.routers.exam_topics import admin_poster_png, manager_poster_png, student_poster_png

        if user.role == UserRole.STUDENT:
            await student_poster_png(int(draft.order_id), "post", db, user)
        elif user.role == UserRole.ADMIN:
            await admin_poster_png(int(draft.order_id), draft.course_id, None, "post", db, user)
        else:
            await manager_poster_png(int(draft.order_id), draft.course_id, None, "post", None, db, user)
        return _done("Mövzu afişası PNG hazırlandı.", "/topics", "Mövzular")
    if key == "poster_story":
        from app.routers.exam_topics import admin_poster_png, manager_poster_png, student_poster_png

        if user.role == UserRole.STUDENT:
            await student_poster_png(int(draft.order_id), "story", db, user)
        elif user.role == UserRole.ADMIN:
            await admin_poster_png(int(draft.order_id), draft.course_id, None, "story", db, user)
        else:
            await manager_poster_png(int(draft.order_id), draft.course_id, None, "story", None, db, user)
        return _done("Mövzu afişası Story PNG hazırlandı.", "/topics", "Mövzular")
    if key == "sale_jpg":
        from app.routers.tickets import course_sale_cover_jpg

        await course_sale_cover_jpg(int(draft.course_id), int(draft.order_id), db, user)
        return _done("Tək satılmış bilet üz qapağı JPG hazırlandı.", f"/courses/{draft.course_id}", "Satış")
    if key == "adm_csv":
        from app.routers.admin_ticket_orders import list_admin_ticket_orders

        await list_admin_ticket_orders(None, None, None, None, None, None, None, None, None, None, 200, 0, db, user)
        return _done("Admin bilet satışları CSV hazırlandı.", "/admin/ticket-sales", "Satış")
    if key == "crs_csv":
        from app.routers.tickets import list_course_sales

        await list_course_sales(int(draft.course_id), None, None, None, None, None, None, None, None, None, 100, 0, db, user)
        return _done("Kurs satışları CSV hazırlandı.", f"/courses/{draft.course_id}?tab=sales", "Satış")
    if key in {"adm_fcsv", "crs_fcsv"}:
        extra = _x(draft)
        grade = int(extra.get("grade") or 0) or None
        section = extra.get("section") if extra.get("section") in {"az", "rus"} else None
        search = str(extra.get("search") or "") or None
        exam_id = int(extra.get("exam") or 0) or None
        days = [p for p in str(extra.get("dates") or "").split(",") if p]
        date_from = datetime.fromisoformat(days[0]) if days else None
        date_to = datetime.fromisoformat(days[1]) if len(days) > 1 else None
        if key == "adm_fcsv":
            from app.models.entities import TicketOrderStatus
            from app.routers.admin_ticket_orders import list_admin_ticket_orders

            status = {"pending": TicketOrderStatus.PENDING, "confirmed": TicketOrderStatus.CONFIRMED, "cancelled": TicketOrderStatus.CANCELLED}.get(str(extra.get("status") or ""))
            course_id = int(extra.get("course") or 0) or None
            await list_admin_ticket_orders(course_id, exam_id, status, date_from, date_to, grade, section, None, None, search, 200, 0, db, user)
            return _done("Süzgəcli admin bilet satışları CSV hazırlandı.", "/admin/ticket-sales", "Satış")
        from app.routers.tickets import list_course_sales

        await list_course_sales(int(draft.course_id), date_from, date_to, exam_id, grade, section, None, None, search, None, 100, 0, db, user)
        return _done("Süzgəcli kurs satışları CSV hazırlandı.", f"/courses/{draft.course_id}?tab=sales", "Satış")
    if key in {"af_html", "af_look", "af_brand"}:
        extra = _x(draft)
        theme = str(extra.get("theme") or "") or None
        note = str(extra.get("note") or "") or None
        course_id = int(draft.course_id) if draft.course_id else None
        if key == "af_html":
            from app.routers.exam_topics import admin_poster_html, manager_poster_html, student_poster_html

            if user.role == UserRole.STUDENT:
                await student_poster_html(int(draft.order_id), "post", db, user)
            elif user.role == UserRole.ADMIN:
                await admin_poster_html(int(draft.order_id), course_id, theme, "post", db, user)
            else:
                await manager_poster_html(int(draft.order_id), course_id, theme, "post", note, db, user)
            return _done("Mövzu afişası HTML önizləmə hazırlandı.", "/topics", "Mövzular")
        from app.routers.exam_topics import admin_poster_png, manager_poster_png, student_poster_png

        if user.role == UserRole.STUDENT:
            await student_poster_png(int(draft.order_id), "post", db, user)
        elif user.role == UserRole.ADMIN:
            await admin_poster_png(int(draft.order_id), course_id, theme, "post", db, user)
        else:
            await manager_poster_png(int(draft.order_id), course_id, theme, "post", note, db, user)
        return _done("Kurs brendli mövzu afişası hazırlandı." if key == "af_brand" else "Seçilmiş dizaynlı mövzu afişası PNG hazırlandı.", "/topics", "Mövzular")
    if key == "bkl_2cd":
        from app.routers.exams import download_question_booklet_full

        exam_row = await db.get(Exam, int(draft.exam_id))
        extra = _x(draft)
        variant = (val or "A").strip().upper()[:1] or "A"
        duration = int(extra.get("dur") or 0) or None
        await download_question_booklet_full(int(draft.exam_id), db, user, str(exam_row.description or "") if exam_row else "", str(extra.get("line1") or ""), str(extra.get("line2") or ""), str(extra.get("inst") or ""), str(extra.get("code") or ""), variant, duration, 2, True, True, "auto")
        return _done("Sənəd 2 sütunlu sual kitabçası PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "html_doc":
        from app.routers.exams import preview_question_booklet_html

        exam_row = await db.get(Exam, int(draft.exam_id))
        extra = _x(draft)
        variant = (val or "A").strip().upper()[:1] or "A"
        duration = int(extra.get("dur") or 0) or None
        await preview_question_booklet_html(int(draft.exam_id), db, user, str(exam_row.description or "") if exam_row else "", str(extra.get("line1") or ""), str(extra.get("line2") or ""), str(extra.get("inst") or ""), str(extra.get("code") or ""), variant, duration, int(extra.get("cols") or 1), True, True)
        return _done("Sənəd HTML preview hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bkv_page":
        from app.routers.course_booklets import get_course_booklet_meta, get_course_booklet_page

        meta = await get_course_booklet_meta(int(draft.exam_id), _req(), int(draft.course_id), db, user)
        await get_course_booklet_page(int(draft.exam_id), 1, int(draft.course_id), 150, db, user)
        pages = int(getattr(meta, "page_count", 0) or 0)
        return _done(f"Kurs sual kitabçası qorunan baxış hazırlandı. {pages} səhifə.", f"/question-booklets", "Kitabça")
    if key == "cov_view":
        from app.routers.tickets import course_sale_cover_jpg

        await course_sale_cover_jpg(int(draft.course_id), int(draft.order_id), db, user)
        return _done("Satılmış bilet üz qapağı baxışı hazırlandı.", "/students", "Satış")
    if key == "png_exam":
        from app.routers.answer_sheets import preview_answer_sheet
        from app.schemas.answer_sheets import AnswerSheetPreviewRequest

        preset = int(draft.order_id) if draft.order_id else None
        await preview_answer_sheet(AnswerSheetPreviewRequest(exam_id=int(draft.exam_id), layout_preset_id=preset, page_index=0), db, user)
        return _done("İmtahan cavab kartı PNG önizləmə hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "png_dz":
        from app.routers.answer_sheets import preview_answer_sheet
        from app.schemas.answer_sheets import AnswerSheetPreviewRequest

        await preview_answer_sheet(AnswerSheetPreviewRequest(exam_id=0, layout_preset_id=int(draft.order_id), page_index=0), db, user)
        return _done("Dizayner canlı PNG önizləmə hazırlandı.", "/designer", "Dizayner")
    if key == "skn_img":
        from app.routers.scans import get_result_image

        await get_result_image(int(val), db, user)
        return _done("Skan kart şəkli hazırlandı.", "/scan", "Skan")
    if key == "pg_img":
        from app.routers.ai_brain_books import page_image

        await page_image(int(draft.order_id), int(val), _req(), 130, db, user)
        return _done("Dərslik səhifə şəkli hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "as_img":
        from app.routers.ai_brain_books import asset_image

        await asset_image(int(draft.order_id), db, user)
        return _done("Dərslikdən çıxarılmış şəkil hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "ds_img":
        from app.routers.question_media import get_question_media

        item = await db.get(AiBrainSetItem, int(draft.student_id))
        name = str(getattr(item, "image_url", "") or "").rsplit("/", 1)[-1]
        if not name:
            raise HTTPException(status_code=404, detail="Sual şəkli yoxdur")
        await get_question_media(name, user)
        return _done("Dəst sual şəkli hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "crp_img":
        from app.routers.open_questions import get_approval_task_crop_endpoint, get_my_marker_task_crop_endpoint

        if user.role == UserRole.ADMIN:
            await get_approval_task_crop_endpoint(int(draft.order_id), db, user)
        else:
            await get_my_marker_task_crop_endpoint(int(draft.order_id), db, user)
        return _done("Açıq sual kəsim şəkli hazırlandı.", "/open-questions", "Yoxlama")
    if key == "rev_scan":
        from app.services.answer_review import build_scan_attempt_review

        result = await db.get(ScanResult, int(val))
        exam_row = await db.get(Exam, int(draft.exam_id))
        if result is None or exam_row is None:
            raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
        if user.role == UserRole.STUDENT:
            from app.routers.student_portal import my_scan_attempt_review

            review = await my_scan_attempt_review(int(draft.exam_id), int(val), user, db)
        else:
            review = await build_scan_attempt_review(db, exam=exam_row, scan_result=result)
        items = review.get("questions") if isinstance(review, dict) else getattr(review, "questions", None)
        count = len(items or [])
        return _done(f"Şagird skan cəhdinin cavabları hazırlandı. {count} sual.", f"/exams", "Nəticə")
    if key == "cnt_prev":
        from app.routers.content import admin_list_content

        await admin_list_content(user, db, None, None, "all", None)
        row = await db.get(ContentPost, int(draft.order_id))
        if row is None:
            raise HTTPException(status_code=404, detail="Yazı tapılmadı")
        preview = " — ".join(p for p in (row.title, row.summary or "", (row.body or "")[:180]) if p)
        return _done(f"Məzmun önbaxışı: {preview}", "/admin/content", "Məzmun")
    if key == "acq_view":
        from app.routers.booklet_sales import view_entitlement_pdf

        await view_entitlement_pdf(int(draft.order_id), _req(), None, None, None, db, user)
        return _done("Əldə edilmiş PDF kitabça baxışı hazırlandı.", "/pdf-booklets", "Kitabça")
    if key == "ext_look":
        from app.routers.exams import download_external_booklet

        await download_external_booklet(int(draft.exam_id), db, user)
        return _done("Xarici kitabça önizləməsi hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "bkl_prt":
        from app.routers.course_booklets import get_course_booklet_meta, get_course_booklet_page, record_course_booklet_print

        meta = await get_course_booklet_meta(int(draft.exam_id), _req(), int(draft.course_id), db, user)
        await get_course_booklet_page(int(draft.exam_id), 1, int(draft.course_id), 150, db, user)
        await record_course_booklet_print(int(draft.exam_id), _req(), int(draft.course_id), db, user)
        pages = int(getattr(meta, "page_count", 0) or 0)
        return _done(f"Kurs sual kitabçası çapı hazırlandı. {pages} səhifə.", "/question-booklets", "Kitabça")
    if key == "room_prt":
        from app.routers.course_rooms import get_seating

        data = await get_seating(int(draft.course_id), db, user)
        rooms = data.get("rooms") or []
        people = data.get("participants") or []
        return _done(f"Oturacaq siyahısı hazırlandı. {len(rooms)} otaq, {len(people)} iştirakçı.", f"/courses/{draft.course_id}", "Oturacaq")
    if key == "bk_read":
        from app.routers.ai_brain_books import get_page

        page = await get_page(int(draft.order_id), int(val), db, user)
        text = (getattr(page, "content", None) or "")[:180]
        return _done(f"Dərslik səhifə mətni: {text}" if text else "Dərslik səhifə mətni hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "fmt_page":
        from app.routers.ai_brain_samples import sample_page

        await sample_page(int(draft.order_id), int(val), db, user)
        return _done("Nümunə imtahan səhifəsi hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "bon_open":
        from app.routers.bonuses import my_bonuses

        rows = await my_bonuses(db, user)
        award = next((r for r in rows if int(r.id) == int(draft.order_id)), None)
        url = str((award.reward_payload or {}).get("download_url") or "") if award is not None else ""
        if not url:
            raise HTTPException(status_code=404, detail="Bonus materialı yoxdur")
        return _done(f"Bonus materialı açıldı: {url}", "/bonuses", "Bonuslar")
    if key == "own_look":
        from app.routers.student_portal import my_student_profile

        profile = await my_student_profile(user, db)
        rows = list(getattr(profile, "results", None) or [])
        latest = rows[0] if rows else None
        title = getattr(latest, "exam_title", "") if latest is not None else ""
        extra = f" Son: {title}." if title else ""
        return _done(f"Öz nəticələriniz hazırlandı. {len(rows)} nəticə.{extra}", "/neticelerim", "Nəticələr")
    if key == "det_look":
        from app.routers.student_portal import my_student_exam_detail

        detail = await my_student_exam_detail(int(draft.exam_id), user, db)
        best = getattr(detail, "best_percent", None)
        attempts = int(getattr(detail, "attempt_count", 0) or 0)
        title = str(getattr(detail, "exam_title", "") or "")
        pct = f" Ən yaxşı: {best}%." if best is not None else ""
        return _done(f"Şagird imtahan detalı hazırlandı. {title}. {attempts} cəhd.{pct}", f"/profil/imtahan/{draft.exam_id}", "Nəticə")
    if key == "crs_res":
        from app.routers.courses import list_course_student_results

        rows = await list_course_student_results(int(draft.course_id), None, 100, db, user)
        names = [str(getattr(r, "student_name", "") or "") for r in rows[:5] if getattr(r, "student_name", None)]
        extra = f" {', '.join(names)}." if names else ""
        return _done(f"Kurs şagird nəticələri hazırlandı. {len(rows)} nəticə.{extra}", f"/courses/{draft.course_id}", "Nəticələr")
    if key == "nq_look":
        from app.routers.ai_brain_samples import list_sample_questions

        rows = await list_sample_questions(int(draft.order_id), db, user)
        bits = [f"№{r.number} {(r.text or '')[:40]}".strip() for r in rows[:4]]
        extra = f" {'; '.join(bits)}" if bits else ""
        return _done(f"Nümunə imtahan sualları hazırlandı. {len(rows)} sual.{extra}", "/ai-brain", "AI Beyni")
    if key == "pg_list":
        from app.routers.ai_brain_books import list_pages

        rows = await list_pages(int(draft.order_id), db, user)
        bits = [f"{r.page_no}:{r.method}" for r in rows[:8]]
        extra = f" {', '.join(bits)}" if bits else ""
        return _done(f"Dərslik səhifə siyahısı hazırlandı. {len(rows)} səhifə.{extra}", "/ai-brain", "AI Beyni")
    if key == "note_see":
        from app.routers.student_portal import list_notifications

        rows = await list_notifications(user, db, 50, False)
        titles = [str(getattr(r, "title", "") or "") for r in rows[:4] if getattr(r, "title", None)]
        extra = f" {', '.join(titles)}." if titles else ""
        return _done(f"Şagird bildirişləri hazırlandı. {len(rows)} bildiriş.{extra}", "/bildirisler", "Bildirişlər")
    if key == "seas_see":
        from app.routers.student_portal import my_season_rating

        data = await my_season_rating(user, db)
        active = "aktiv" if data.get("active") else "bağlı"
        rank = data.get("rank")
        place = f" Yer: {rank}." if rank else ""
        return _done(f"Şagird mövsüm reytinqi hazırlandı. Mövsüm {active}. Xal: {data.get('points') or 0}.{place}", "/kabinet", "Reytinq")
    if key == "cert_see":
        from app.routers.certificates import my_certificates

        rows = await my_certificates(user, db)
        titles = [str(getattr(r, "exam_title", "") or getattr(r, "code", "") or "") for r in rows[:4]]
        extra = f" {', '.join(t for t in titles if t)}." if any(titles) else ""
        return _done(f"Şagird sertifikatları hazırlandı. {len(rows)} sertifikat.{extra}", "/sertifikatlar", "Sertifikatlar")
    if key == "rdy_see":
        from app.routers.exams import get_exam_readiness

        data = await get_exam_readiness(int(draft.exam_id), db, user)
        missing = list(data.get("missing") or [])
        extra = f" Çatışmayan: {', '.join(missing[:4])}." if missing else ""
        ready = "hazırdır" if data.get("ready_for_scan") or data.get("ready_for_online") else "hazır deyil"
        return _done(f"İmtahan hazırlığı hazırlandı. Skan üçün {ready}.{extra}", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
    if key == "dash_see":
        from app.routers.exams import get_exam_dashboard

        data = await get_exam_dashboard(int(draft.exam_id), db, user)
        ops = data.get("ops") if isinstance(data, dict) else getattr(data, "ops", None)
        part = int((ops.get("participation") if isinstance(ops, dict) else getattr(ops, "participation", 0)) or 0)
        title = str((data.get("title") if isinstance(data, dict) else getattr(data, "title", "")) or "")
        return _done(f"İmtahan dashboardu hazırlandı. {title}. İştirak: {part}.", f"/exams/{draft.exam_id}/dashboard", "İmtahan")
    if key == "item_see":
        from app.routers.reports import item_analysis

        data = await item_analysis(int(draft.exam_id), db, user)
        items = list((data or {}).get("items") or [])
        return _done(f"İmtahan hesabatının sual analizi hazırlandı. {len(items)} sual.", f"/reports?exam={draft.exam_id}", "Nəticələr")
    if key == "rank_see":
        from app.routers.reports import exam_report_detail

        data = await exam_report_detail(int(draft.exam_id), db, user)
        rows = list(getattr(data, "leaderboard", None) or [])
        names = [str(getattr(r, "student_full_name", "") or "") for r in rows[:4] if getattr(r, "student_full_name", None)]
        extra = f" {', '.join(names)}." if names else ""
        return _done(f"İmtahan hesabatının reytinqi hazırlandı. {len(rows)} şagird.{extra}", f"/reports?exam={draft.exam_id}", "Nəticələr")
    if key == "onl_see":
        if user.role == UserRole.STUDENT:
            from app.routers.online_exams import get_online_attempt

            data = await get_online_attempt(int(draft.order_id), db, user)
        else:
            from app.routers.online_exams import get_attempt_admin

            data = await get_attempt_admin(int(draft.order_id), db, user)
        status = str(getattr(data, "status", "") or "")
        score = getattr(data, "score", None)
        extra = f" Bal: {score}." if score is not None else ""
        return _done(f"Onlayn imtahan cəhdi hazırlandı. {status}.{extra}", "/exams", "Onlayn")
    if key == "bk_top":
        from app.routers.ai_brain_books import list_topics

        rows = await list_topics(int(draft.order_id), db, user)
        titles = [str(getattr(r, "title", "") or "") for r in rows[:5] if getattr(r, "title", None)]
        extra = f" {', '.join(titles)}." if titles else ""
        return _done(f"Dərslik mövzuları hazırlandı. {len(rows)} mövzu.{extra}", "/ai-brain", "AI Beyni")
    if key == "over_see":
        from app.routers.courses import get_course_dashboard

        data = await get_course_dashboard(int(draft.course_id), db, user)
        stats = getattr(data, "stats", None)
        students = int(getattr(stats, "students_count", 0) or 0)
        exams = int(getattr(stats, "exams_own_count", 0) or 0)
        name = str(getattr(data, "course_name", "") or "")
        return _done(f"Kurs icmalı hazırlandı. {name}. {students} şagird, {exams} imtahan.", f"/courses/{draft.course_id}", "Kurs")
    if key == "rate_see":
        from app.routers.courses import get_course_rating

        data = await get_course_rating(int(draft.course_id), db, user)
        groups = list(data.get("groups") or [])
        title = str(data.get("exam_title") or "")
        extra = f" {title}." if title else ""
        return _done(f"Kurs reytinqi hazırlandı. {len(groups)} qrup.{extra}", f"/courses/{draft.course_id}", "Reytinq")
    if key == "home_see":
        from app.routers.dashboard import dashboard_overview

        data = await dashboard_overview(db, user)
        totals = data.get("totals") if isinstance(data, dict) else getattr(data, "totals", None)
        if isinstance(totals, dict):
            exams = int(totals.get("exams_total") or 0)
            students = int(totals.get("students_total") or 0)
        else:
            exams = int(getattr(totals, "exams_total", 0) or 0)
            students = int(getattr(totals, "students_total", 0) or 0)
        return _done(f"İdarə paneli hazırlandı. {exams} imtahan, {students} şagird.", "/", "İdarə")
    if key == "rep_see":
        from app.routers.reports import reports_overview

        data = await reports_overview(db, user)
        totals = (data or {}).get("totals") or {}
        exams = int(totals.get("exam_count") or totals.get("exams_with_results") or 0)
        return _done(f"Nəticələr icmalı hazırlandı. {exams} imtahan.", "/reports", "Nəticələr")
    if key == "summ_see":
        from app.routers.reports import exam_report_detail

        data = await exam_report_detail(int(draft.exam_id), db, user)
        if isinstance(data, dict):
            title = str((data.get("exam") or {}).get("title") or "")
            part = int((data.get("summary") or {}).get("participation") or 0)
        else:
            exam = getattr(data, "exam", None)
            summary = getattr(data, "summary", None)
            title = str(getattr(exam, "title", "") or "")
            part = int(getattr(summary, "participation", 0) or 0)
        return _done(f"İmtahan hesabatının ümumi baxışı hazırlandı. {title}. İştirak: {part}.", f"/reports?exam={draft.exam_id}", "Nəticələr")
    if key == "fin_look":
        from app.routers.public_results import lookup_results
        from app.schemas.public_results import PublicResultLookupIn

        data = await lookup_results(_req(), PublicResultLookupIn(fin_code=val.strip().upper()), db)
        rows = list(getattr(data, "results", None) or [])
        name = str(getattr(data, "student_name", "") or "")
        extra = f" {rows[0].exam_title}." if rows else ""
        return _done(f"FİN nəticəsi hazırlandı. {name}.{extra}", "/", "Nəticə")
    if key == "ast_see":
        from app.routers.ai_brain_books import list_assets

        rows = await list_assets(int(draft.order_id), None, db, user)
        titles = [str(getattr(r, "title", "") or "") for r in rows[:4] if getattr(r, "title", None)]
        extra = f" {', '.join(titles)}." if titles else ""
        return _done(f"Dərslik şəkilləri hazırlandı. {len(rows)} şəkil.{extra}", "/exams", "AI Beyni")
    if key == "att_see":
        from app.routers.online_exams import list_attempts

        rows = await list_attempts(int(draft.exam_id), db, user)
        return _done(f"Onlayn cəhd siyahısı hazırlandı. {len(rows)} cəhd.", f"/exams/{draft.exam_id}/online", "Onlayn")
    if key == "scn_see":
        from app.routers.scans import list_results

        rows = await list_results(int(draft.order_id), db, user)
        return _done(f"Skan nəticələri hazırlandı. {len(rows)} nəticə.", "/scan", "Skan")
    if key == "qst_see":
        from app.routers.questions import list_questions

        rows = await list_questions(int(draft.exam_id), db, user)
        return _done(f"İmtahan sualları hazırlandı. {len(rows)} sual.", f"/exams?exam={draft.exam_id}", "Cavablar")
    if key == "bnk_see":
        from app.routers.question_bank import list_bank_questions

        data = await list_bank_questions(db, user, None, None, None, None, 50, 0, None)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Sual bazası hazırlandı. {total} sual.", "/question-bank", "Sual bazası")
    if key == "oq_see":
        from app.routers.open_questions import get_open_question_dashboard

        data = await get_open_question_dashboard(db, user)
        total = int(getattr(data, "total_questions", 0) or 0)
        return _done(f"Açıq sual paneli hazırlandı. {total} sual.", "/yoxlama", "Açıq suallar")
    if key == "que_see":
        from app.routers.essay_grading import grading_queue

        rows = await grading_queue("active", db, user)
        return _done(f"Yoxlama növbəsi hazırlandı. {len(rows)} imtahan.", "/yoxlama", "Yoxlama")
    if key == "mrk_see":
        from app.routers.open_questions import get_my_marker_cabinet

        data = await get_my_marker_cabinet(db, user)
        pending = int(getattr(data, "pending_count", 0) or 0)
        return _done(f"Marker kabineti hazırlandı. Gözləyən: {pending}.", "/yoxlama?tab=cabinet", "Marker")
    if key == "fin_see":
        from app.routers.finance import admin_finance_overview

        data = await admin_finance_overview(db, user)
        revenue = (data or {}).get("total_revenue") or 0
        return _done(f"Maliyyə icmalı hazırlandı. Gəlir: {revenue}.", "/admin/finance", "Maliyyə")
    if key == "ent_see":
        from app.routers.booklet_sales import list_my_entitlements

        rows = await list_my_entitlements(int(draft.course_id), db, user)
        return _done(f"Əldə edilmiş kitabça siyahısı hazırlandı. {len(rows)} kitabça.", f"/courses/{draft.course_id}", "Kitabça")
    if key == "prt_see":
        from app.routers.course_exam_sales import list_participants

        rows = await list_participants(int(draft.course_id), None, db, user)
        return _done(f"Kurs iştirakçı siyahısı hazırlandı. {len(rows)} iştirakçı.", "/sales-tools", "Satış")
    if key == "mkt_see":
        from app.routers.course_exam_sales import marketplace_courses

        rows = await marketplace_courses(None, None, None, db, user)
        return _done(f"Marketpleys kursları hazırlandı. {len(rows)} kurs.", "/kurs-imtahanlari", "Kurslar")
    if key == "chk_see":
        from app.routers.student_self_check import list_self_check_exams

        data = await list_self_check_exams(user, db)
        rows = list((data or {}).get("exams") or [])
        return _done(f"Özünü yoxlama imtahanları hazırlandı. {len(rows)} imtahan.", "/yoxlama", "Yoxlama")
    if key == "apl_see":
        from app.routers.course_exam_sales import list_my_applications

        rows = await list_my_applications(db, user)
        return _done(f"Şagird müraciətləri hazırlandı. {len(rows)} müraciət.", "/kurs-imtahanlari?muraciet=1", "Müraciət")
    if key == "iss_see":
        from app.routers.certificates import list_issued

        rows = await list_issued(int(draft.program_id), None, None, 300, user, db)
        return _done(f"Verilmiş sertifikatlar hazırlandı. {len(rows)} sertifikat.", "/certificates", "Sertifikat")
    if key == "map_see":
        from app.routers.users import users_map

        data = await users_map(user, db)
        groups = list((data or {}).get("groups") or [])
        return _done(f"İstifadəçi xəritəsi hazırlandı. {len(groups)} qrup.", "/admin/users", "Xəritə")
    if key == "bon_see":
        from app.routers.bonuses import my_bonuses

        rows = await my_bonuses(db, user)
        return _done(f"Şagird bonusları hazırlandı. {len(rows)} bonus.", "/bonuslar", "Bonuslar")
    if key == "mov_see":
        from app.routers.exam_topics import student_list_packs

        rows = await student_list_packs(db, user)
        return _done(f"Şagird imtahan mövzuları hazırlandı. {len(rows)} paket.", "/movzular", "Mövzular")
    if key == "tpk_see":
        from app.routers.exam_topics import admin_list_packs, manager_list_packs

        rows = await admin_list_packs(db, user) if user.role == UserRole.ADMIN else await manager_list_packs(None, db, user)
        return _done(f"İmtahan mövzu paketləri hazırlandı. {len(rows)} paket.", "/exam-topics", "Mövzular")
    if key == "wal_see":
        from app.routers.courses import get_course_wallet

        data = await get_course_wallet(int(draft.course_id), db, user)
        balance = getattr(data, "balance", 0)
        return _done(f"Kurs balansı hazırlandı. Balans: {balance}.", f"/courses/{draft.course_id}", "Balans")
    if key == "opr_see":
        from app.routers.courses import list_course_operators

        rows = await list_course_operators(int(draft.course_id), db, user)
        return _done(f"Kurs operatorları hazırlandı. {len(rows)} operator.", f"/courses/{draft.course_id}", "Operatorlar")
    if key == "scr_see":
        from app.routers.exam_scoring_profiles import list_scoring_profiles

        rows = await list_scoring_profiles(None, True, False, None, db, user)
        return _done(f"Hesablama profilləri hazırlandı. {len(rows)} profil.", "/scoring-profiles", "Profil")
    if key == "sht_see":
        from app.routers.answer_sheet_presets import list_answer_sheet_presets

        rows = await list_answer_sheet_presets(db, user, None, None)
        return _done(f"Cavab vərəqi şablonları hazırlandı. {len(rows)} şablon.", "/designer", "Dizayner")
    if key == "sal_see":
        from app.routers.tickets import course_sales_summary

        data = await course_sales_summary(int(draft.course_id), None, None, None, None, None, None, db, user)
        sold = int(getattr(data, "tickets_sold", 0) or 0)
        return _done(f"Bilet satış icmalı hazırlandı. {sold} bilet.", "/sales-tools", "Satış")
    if key == "b2c_see":
        from app.routers.admin_course_exam_sales import admin_exam_sale_stats

        data = await admin_exam_sale_stats(db, user)
        listings = int(getattr(data, "active_listings", 0) or 0)
        return _done(f"B2C imtahan satışları hazırlandı. {listings} listing.", "/admin/exam-sales", "Satış")
    if key == "ord_see":
        from app.routers.booklet_sales import list_orders

        rows = await list_orders(int(draft.course_id), db, user)
        return _done(f"Kitabça satış sifarişləri hazırlandı. {len(rows)} sifariş.", f"/courses/{draft.course_id}", "Kitabça")
    if key == "psh_see":
        from app.routers.admin_notifications import list_campaigns

        rows = await list_campaigns(user, db, 40)
        return _done(f"Push bildiriş kampaniyaları hazırlandı. {len(rows)} kampaniya.", "/admin/notifications", "Bildiriş")
    if key == "rwd_see":
        from app.routers.bonuses import list_rewards

        rows = await list_rewards(db, user, None, False)
        return _done(f"Bonus mükafatları hazırlandı. {len(rows)} mükafat.", "/admin/bonuses", "Bonuslar")
    if key == "prf_see":
        from app.routers.student_portal import my_student_profile

        data = await my_student_profile(user, db)
        student = getattr(data, "student", None)
        name = str(getattr(student, "full_name", "") or "")
        return _done(f"Şagird profili hazırlandı. {name}.", "/profil", "Profil")
    if key == "act_see":
        from app.routers.users import list_users_activity

        rows = await list_users_activity(None, None, None, None, 150, user, db)
        return _done(f"İstifadəçi fəaliyyəti hazırlandı. {len(rows)} qeyd.", "/admin/users", "Fəaliyyət")
    if key == "cpg_see":
        from app.routers.certificates import list_programs

        rows = await list_programs(None, user, db)
        return _done(f"Sertifikat proqramları hazırlandı. {len(rows)} proqram.", "/certificates", "Sertifikat")
    if key == "cand_see":
        from app.routers.certificates import candidates

        rows = await candidates(int(draft.program_id), int(draft.exam_id), user, db)
        return _done(f"Sertifikat namizədləri hazırlandı. {len(rows)} namizəd.", "/certificates", "Sertifikat")
    if key == "rd_see":
        from app.routers.scans import get_result_reading

        data = await get_result_reading(int(val), db, user)
        title = str(getattr(data, "exam_title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"Skan oxunuşu hazırlandı.{extra}", "/scan", "Skan")
    if key == "seat_see":
        from app.routers.course_rooms import get_seating

        data = await get_seating(int(draft.course_id), db, user)
        rooms = list((data or {}).get("rooms") or [])
        people = list((data or {}).get("participants") or [])
        return _done(f"Oturacaq planı hazırlandı. {len(rooms)} otaq, {len(people)} iştirakçı.", f"/courses/{draft.course_id}", "Oturacaq")
    if key == "bk_see":
        from app.routers.ai_brain_books import list_books

        rows = await list_books(None, None, None, db, user)
        return _done(f"AI beyin dərslik siyahısı hazırlandı. {len(rows)} dərslik.", "/exams", "AI Beyni")
    if key == "set_see":
        from app.routers.ai_brain_sets import list_sets

        rows = await list_sets(db, user)
        return _done(f"AI beyin dəst siyahısı hazırlandı. {len(rows)} dəst.", "/exams", "AI Beyni")
    if key == "hard_see":
        from app.routers.ai_brain_books import difficulty_summary

        rows = await difficulty_summary(db, user)
        return _done(f"Dərslik çətinlik xülasəsi hazırlandı. {len(rows)} qrup.", "/exams", "AI Beyni")
    if key == "unr_see":
        from app.routers.student_portal import unread_notification_count

        data = await unread_notification_count(user, db)
        n = int(getattr(data, "unread_count", 0) or 0)
        return _done(f"Şagird oxunmamış bildiriş sayı hazırlandı. {n} bildiriş.", "/bildirisler", "Bildiriş")
    if key == "chat_see":
        from app.routers.student_portal import list_question_ai_chat

        rows = await list_question_ai_chat(int(val), user, db)
        return _done(f"Şagird sual AI söhbəti hazırlandı. {len(rows)} mesaj.", "/imtahanlar", "Söhbət")
    if key == "ess_see":
        from app.routers.scans import list_essay_grades

        rows = await list_essay_grades(int(val), db, user)
        return _done(f"Skan esse balları hazırlandı. {len(rows)} bal.", "/scan", "Skan")
    if key == "csov_see":
        from app.routers.admin_ticket_orders import admin_courses_sales_overview

        rows = await admin_courses_sales_overview(None, None, db, user)
        return _done(f"Kurs satış icmalı hazırlandı. {len(rows)} kurs.", "/admin/ticket-sales", "Satış")
    if key == "csl_see":
        from app.routers.tickets import list_course_sales

        rows = await list_course_sales(int(draft.course_id), None, None, None, None, None, None, None, None, None, 100, 0, db, user)
        return _done(f"Kurs satış siyahısı hazırlandı. {len(rows)} satış.", "/sales-tools", "Satış")
    if key == "kas_see":
        from app.routers.tickets import list_course_kassa_exams

        rows = await list_course_kassa_exams(int(draft.course_id), db, user)
        return _done(f"Kassa imtahanları hazırlandı. {len(rows)} imtahan.", f"/courses/{draft.course_id}", "Kassa")
    if key == "atix_see":
        from app.routers.admin_ticket_orders import list_admin_ticket_orders

        rows = await list_admin_ticket_orders(None, None, None, None, None, None, None, None, None, None, 200, 0, db, user)
        return _done(f"Admin bilet sifarişləri hazırlandı. {len(rows)} sifariş.", "/admin/ticket-sales", "Satış")
    if key == "free_see":
        from app.routers.tickets import list_free_ticket_allowances

        rows = await list_free_ticket_allowances(db, user)
        return _done(f"Pulsuz bilet icazələri hazırlandı. {len(rows)} kurs.", "/admin/ticket-sales", "Satış")
    if key == "ctix_see":
        from app.routers.tickets import list_tickets

        rows = await list_tickets(int(draft.course_id), None, db, user)
        return _done(f"Kurs biletləri hazırlandı. {len(rows)} bilet.", f"/courses/{draft.course_id}", "Bilet")
    if key == "bord_see":
        from app.routers.tickets import list_orders_for_ticket

        rows = await list_orders_for_ticket(int(draft.order_id), db, user)
        return _done(f"Bilet sifarişləri hazırlandı. {len(rows)} sifariş.", "/sales-tools", "Satış")
    if key == "sess_see":
        from app.routers.exam_sessions import list_sessions

        rows = await list_sessions(None, db, user)
        return _done(f"İmtahan sessiyaları hazırlandı. {len(rows)} sessiya.", "/exams", "Sessiya")
    if key == "cex_see":
        from app.routers.course_exams import list_course_exams

        data = await list_course_exams(int(draft.course_id), db, user)
        rows = list(getattr(data, "exams", None) or [])
        return _done(f"Kurs imtahanları hazırlandı. {len(rows)} imtahan.", f"/courses/{draft.course_id}", "İmtahan")
    if key == "mcex_see":
        from app.routers.course_exam_sales import marketplace_course_listings

        if not draft.course_id:
            return _done("Marketpleys kurs imtahanları hazırlandı. 0 listing.", "/marketpleys", "Marketpleys")
        rows = await marketplace_course_listings(int(draft.course_id), db, user)
        return _done(f"Marketpleys kurs imtahanları hazırlandı. {len(rows)} listing.", "/marketpleys", "Marketpleys")
    if key == "onls_see":
        from app.routers.student_marketplace import list_online_sessions

        data = await list_online_sessions(db, user)
        rows = list(getattr(data, "sessions", None) or [])
        return _done(f"Şagird onlayn sessiyaları hazırlandı. {len(rows)} sessiya.", "/onlayn", "Onlayn")
    if key == "oacc_see":
        from app.routers.online_exams import online_exam_access

        data = await online_exam_access(int(draft.exam_id), db, user)
        title = str(getattr(data, "title", "") or "")
        phase = str(getattr(data, "window_phase", "") or "")
        extra = f" {title}." if title else ""
        more = f" {phase}." if phase else ""
        return _done(f"Onlayn imtahan girişi hazırlandı.{extra}{more}", "/onlayn", "Onlayn")
    if key == "cstu_see":
        from app.routers.courses import list_students

        data = await list_students(int(draft.course_id), db, user, None, None, "full_name", "asc", 50, 0)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Kurs şagird siyahısı hazırlandı. {total} şagird.", f"/courses/{draft.course_id}", "Şagird")
    if key == "opsl_see":
        from app.routers.courses import list_course_operators_sales_overview

        rows = await list_course_operators_sales_overview(int(draft.course_id), None, None, db, user)
        return _done(f"Operator satışları hazırlandı. {len(rows)} operator.", f"/courses/{draft.course_id}", "Operator")
    if key == "oact_see":
        from app.routers.courses import list_course_operator_activity

        rows = await list_course_operator_activity(int(draft.course_id), int(draft.user_id), None, None, None, 150, db, user)
        return _done(f"Operator fəaliyyəti hazırlandı. {len(rows)} qeyd.", f"/courses/{draft.course_id}", "Operator")
    if key == "plat_see":
        from app.routers.courses import get_course_platform_exams

        rows = await get_course_platform_exams(int(draft.course_id), db, user)
        return _done(f"Platforma imtahanları hazırlandı. {len(rows)} imtahan.", f"/courses/{draft.course_id}", "İmtahan")
    if key == "bnote_see":
        from app.routers.courses import get_booklet_entries

        rows = await get_booklet_entries(int(draft.course_id), db, user, None, None)
        return _done(f"Kitabça qeydləri hazırlandı. {len(rows)} qeyd.", f"/courses/{draft.course_id}", "Kitabça")
    if key == "bsum_see":
        from app.routers.courses import get_booklet_summary

        data = await get_booklet_summary(int(draft.course_id), db, user)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Kitabça qeydiyyat xülasəsi hazırlandı. {total} qeyd.", f"/courses/{draft.course_id}", "Kitabça")
    if key == "card_see":
        from app.routers.courses import list_course_sheet_assignments

        rows = await list_course_sheet_assignments(int(draft.course_id), db, user)
        return _done(f"Kurs kart təyinatları hazırlandı. {len(rows)} təyinat.", f"/courses/{draft.course_id}", "Kart")
    if key == "usr_see":
        from app.routers.users import list_users

        rows = await list_users(user, db)
        return _done(f"İstifadəçilər siyahısı hazırlandı. {len(rows)} istifadəçi.", "/admin/users", "İstifadəçi")
    if key == "subj_see":
        from app.routers.question_bank import list_bank_subjects

        rows = await list_bank_subjects(db, user, False, None)
        return _done(f"Sual bazası fənləri hazırlandı. {len(rows)} fənn.", "/question-bank", "Fənn")
    if key == "bankq_see":
        from app.routers.question_bank import get_bank_question

        data = await get_bank_question(int(draft.order_id), db, user, None)
        stem = str(getattr(data, "stem", "") or "")[:40]
        extra = f" {stem}." if stem else ""
        return _done(f"Bank sualı hazırlandı.{extra}", "/question-bank", "Bank")
    if key == "mark_see":
        from app.routers.open_questions import get_markers

        rows = await get_markers(db, user)
        return _done(f"Marker siyahısı hazırlandı. {len(rows)} marker.", "/yoxlama", "Marker")
    if key == "eop_see":
        from app.routers.open_questions import get_essay_operators

        rows = await get_essay_operators(db, user)
        return _done(f"Esse operatorları hazırlandı. {len(rows)} operator.", "/yoxlama", "Operator")
    if key == "task_see":
        from app.routers.open_questions import get_open_question_tasks

        rows = await get_open_question_tasks(None, None, None, None, None, 200, db, user)
        return _done(f"Açıq sual tapşırıqları hazırlandı. {len(rows)} tapşırıq.", "/yoxlama", "Tapşırıq")
    if key == "aiov_see":
        from app.routers.open_questions import get_ai_overview

        data = await get_ai_overview(db, user)
        total = int(getattr(data, "total_items", 0) or 0)
        return _done(f"Açıq sual AI icmalı hazırlandı. {total} element.", "/yoxlama", "AI")
    if key == "appr_see":
        from app.routers.open_questions import get_approval_queue_endpoint

        rows = await get_approval_queue_endpoint(None, None, None, "graded", False, 300, db, user)
        return _done(f"Mərkəzi təsdiq növbəsi hazırlandı. {len(rows)} iş.", "/yoxlama", "Təsdiq")
    if key == "oqf_see":
        from app.routers.open_questions import get_finance_overview_endpoint

        data = await get_finance_overview_endpoint(db, user)
        paid = getattr(data, "total_paid_azn", 0) or 0
        return _done(f"Açıq sual maliyyəsi hazırlandı. Ödənilib: {paid}.", "/yoxlama", "Maliyyə")
    if key == "pub_see":
        from app.routers.open_questions import get_approval_exams_readiness

        rows = await get_approval_exams_readiness(db, user)
        return _done(f"Nəticə yayım hazırlığı hazırlandı. {len(rows)} imtahan.", "/yoxlama", "Yayım")
    if key == "stk_see":
        from app.routers.answer_sheet_stocks import list_answer_sheet_stocks

        rows = await list_answer_sheet_stocks(db, user, None, None, True, None)
        return _done(f"Stok cavab kartları hazırlandı. {len(rows)} stok.", "/designer", "Stok")
    if key == "ait_see":
        from app.routers.ai_brain_tests import list_tests

        rows = await list_tests(db, user)
        return _done(f"AI test siyahısı hazırlandı. {len(rows)} test.", "/exams", "AI Beyni")
    if key == "aitq_see":
        from app.routers.ai_brain_tests import list_questions

        rows = await list_questions(int(draft.order_id), db, user)
        return _done(f"AI test sualları hazırlandı. {len(rows)} sual.", "/exams", "AI Beyni")
    if key == "samp_see":
        from app.routers.ai_brain_samples import list_samples

        rows = await list_samples(None, db, user)
        return _done(f"AI nümunə siyahısı hazırlandı. {len(rows)} nümunə.", "/exams", "AI Beyni")
    if key == "src_see":
        from app.routers.ai_brain_sources import list_sources

        rows = await list_sources(db, user)
        return _done(f"AI mənbə siyahısı hazırlandı. {len(rows)} mənbə.", "/exams", "AI Beyni")
    if key == "aim_see":
        from app.routers.ai_brain import list_materials

        rows = await list_materials(None, db, user)
        return _done(f"AI materialları hazırlandı. {len(rows)} material.", "/exams", "AI Beyni")
    if key == "aitp_see":
        rows = list((await db.scalars(select(AiBrainTopic).order_by(AiBrainTopic.id.desc()).limit(200))).all())
        return _done(f"AI mövzuları hazırlandı. {len(rows)} mövzu.", "/exams", "AI Beyni")
    if key == "cpex_see":
        from app.routers.certificates import program_exams

        rows = await program_exams(int(draft.program_id), user, db)
        return _done(f"Sertifikat proqram imtahanları hazırlandı. {len(rows)} imtahan.", "/certificates", "Sertifikat")
    if key == "fmla_see":
        from app.routers.scoring_formula_presets import list_formula_presets

        rows = await list_formula_presets(True, db, user)
        return _done(f"Bal formulaları hazırlandı. {len(rows)} formula.", "/scoring-profiles", "Formula")
    if key == "etyp_see":
        from app.routers.exam_types import list_exam_types

        rows = await list_exam_types(True, db, user)
        return _done(f"İmtahan növləri hazırlandı. {len(rows)} növ.", "/scoring-profiles", "Növ")
    if key == "stor_see":
        from app.routers.admin_storage import storage_capacity

        data = await storage_capacity(user)
        used = getattr(getattr(data, "disk", None), "used_percent", 0) or 0
        return _done(f"Yaddaş tutumu hazırlandı. Disk: {used}%.", "/admin/storage", "Yaddaş")
    if key == "scanm_see":
        from app.routers.admin_storage import scan_storage_stats

        rows = await scan_storage_stats(user, db)
        return _done(f"Skan yaddaş statistikası hazırlandı. {len(rows)} ay.", "/admin/storage", "Yaddaş")
    if key == "pushs_see":
        from app.routers.admin_notifications import push_status

        data = await push_status(user, db)
        devices = int(getattr(data, "active_devices", 0) or 0)
        state = "açıq" if getattr(data, "push_enabled", False) else "bağlı"
        return _done(f"Push statusu hazırlandı. {state}. {devices} cihaz.", "/admin/notifications", "Push")
    if key == "integ_see":
        from app.routers.exams import get_exam_integrations

        data = await get_exam_integrations(int(draft.exam_id), db, user)
        tickets = len(getattr(data, "linked_tickets", None) or [])
        return _done(f"İmtahan inteqrasiyaları hazırlandı. {tickets} bilet.", f"/exams/{draft.exam_id}", "İmtahan")
    if key == "asht_see":
        from app.routers.answer_sheets import list_exam_sheet_templates

        rows = await list_exam_sheet_templates(int(draft.exam_id), db, user)
        return _done(f"İmtahan cavab kartı şablonları hazırlandı. {len(rows)} şablon.", f"/exams/{draft.exam_id}", "Kart")
    if key == "listn_see":
        from app.routers.course_exam_sales import list_listings

        rows = await list_listings(int(draft.course_id), None, None, db, user)
        return _done(f"Kurs imtahan satış listingləri hazırlandı. {len(rows)} listing.", f"/courses/{draft.course_id}", "Listing")
    if key == "appl_see":
        from app.routers.course_exam_sales import list_course_applications

        rows = await list_course_applications(int(draft.course_id), None, db, user)
        return _done(f"Kurs imtahan müraciətləri hazırlandı. {len(rows)} müraciət.", f"/courses/{draft.course_id}", "Müraciət")
    if key == "form_see":
        from app.routers.student_self_check import self_check_form

        try:
            data = await self_check_form(int(draft.exam_id), user, db)
        except HTTPException as exc:
            return _done(str(exc.detail), "/yoxlama", "Yoxlama")
        questions = list((data or {}).get("questions") or [])
        title = str((data or {}).get("title") or "")
        extra = f" {title}." if title else ""
        return _done(f"Özünü yoxlama forması hazırlandı.{extra} {len(questions)} sual.", "/yoxlama", "Yoxlama")
    if key == "smap_see":
        from app.routers.course_exam_sales import marketplace_courses

        rows = await marketplace_courses(None, None, None, db, user)
        pinned = [r for r in rows if getattr(r, "latitude", None) is not None and getattr(r, "longitude", None) is not None]
        return _done(f"Şagird xəritəsi hazırlandı. {len(pinned)} kurs.", "/xerite", "Xəritə")
    if key == "cver_see":
        from app.routers.certificates import verify_certificate

        row = await db.get(Certificate, int(draft.order_id))
        if row is None:
            return _done("Sertifikat yoxdur.", "/certificates", "Sertifikat")
        data = await verify_certificate(_req(), row.verify_token, db)
        code = str(getattr(data, "code", "") or row.code)
        status = str(getattr(data, "status", "") or "")
        return _done(f"Sertifikat yoxlaması hazırlandı. {code}. {status}.", "/certificates", "Sertifikat")
    if key == "bres_see":
        from app.routers.public_results import booklet_result
        from app.services.admit_card import booklet_result_token

        data = await booklet_result(_req(), booklet_result_token(int(draft.order_id)), db)
        exam_title = str((data or {}).get("exam_title") or "")
        extra = f" {exam_title}." if exam_title else ""
        return _done(f"Kitabça nəticəsi hazırlandı.{extra}", "/neticem", "Nəticə")
    if key == "pric_see":
        from app.routers.exam_sessions import get_course_pricing_summary

        rows = await get_course_pricing_summary(None, db, user)
        return _done(f"Kurs qiymət xülasəsi hazırlandı. {len(rows)} sətir.", "/exams", "Qiymət")
    if key == "scou_see":
        from app.routers.exam_sessions import get_session_courses

        rows = await get_session_courses(int(draft.order_id), db, user)
        return _done(f"Sessiya kursları hazırlandı. {len(rows)} kurs.", "/exams", "Sessiya")
    if key == "nws_see":
        from app.routers.content import admin_list_content

        rows = await admin_list_content(user, db, None, None, None, None)
        return _done(f"Xəbərlər siyahısı hazırlandı. {len(rows)} xəbər.", "/admin/content", "Xəbər")
    if key == "akey_see":
        from app.routers.exams import get_answer_key

        rows = await get_answer_key(int(draft.exam_id), "A", "", db, user)
        return _done(f"Cavab açarı hazırlandı. {len(rows)} sətir.", f"/exams/{draft.exam_id}", "Açar")
    if key == "wtxn_see":
        from app.routers.courses import list_course_wallet_transactions

        rows = await list_course_wallet_transactions(int(draft.course_id), 50, db, user)
        return _done(f"Kurs balans əməliyyatları hazırlandı. {len(rows)} əməliyyat.", f"/courses/{draft.course_id}", "Balans")
    if key == "bcat_see":
        from app.routers.booklet_sales import list_catalog

        rows = await list_catalog(None, False, db, user)
        return _done(f"Kitabça satış kataloqu hazırlandı. {len(rows)} sətir.", "/admin/booklet-sales", "Kataloq")
    if key == "boff_see":
        from app.routers.booklet_sales import list_offers

        rows = await list_offers(None, None, False, db, user)
        return _done(f"Kitabça satış təklifləri hazırlandı. {len(rows)} təklif.", "/admin/booklet-sales", "Təklif")
    if key == "bsts_see":
        from app.routers.course_booklets import get_course_booklet_stats

        rows = await get_course_booklet_stats(None, None, db, user)
        return _done(f"Kitabça satış statistikası hazırlandı. {len(rows)} imtahan.", "/admin/booklet-sales", "Statistika")
    if key == "b2cl_see":
        from app.routers.admin_course_exam_sales import admin_exam_sale_listings

        rows = await admin_exam_sale_listings(None, None, None, None, None, None, None, None, None, 200, db, user)
        return _done(f"B2C listinglər hazırlandı. {len(rows)} listing.", "/admin/exam-sales", "Listing")
    if key == "b2ca_see":
        from app.routers.admin_course_exam_sales import admin_exam_sale_applications

        rows = await admin_exam_sale_applications(None, None, None, None, None, None, None, None, None, False, 200, db, user)
        return _done(f"B2C müraciətlər hazırlandı. {len(rows)} müraciət.", "/admin/exam-sales", "Müraciət")
    if key == "atlg_see":
        from app.routers.admin_ticket_orders import admin_exam_catalog

        rows = await admin_exam_catalog(db, user)
        return _done(f"Admin bilet kataloqu hazırlandı. {len(rows)} imtahan.", "/admin/ticket-sales", "Kataloq")
    if key == "acso_see":
        from app.routers.admin_ticket_orders import admin_ticket_orders_summary

        data = await admin_ticket_orders_summary(None, None, None, None, None, None, None, None, db, user)
        sold = int(getattr(data, "total_tickets_sold", 0) or 0)
        return _done(f"Admin kurs satış icmalı hazırlandı. {sold} bilet.", "/admin/ticket-sales", "Satış")
    if key == "cab_see":
        from app.routers.student_portal import my_student_profile

        data = await my_student_profile(user, db)
        student = getattr(data, "student", None)
        name = str(getattr(student, "full_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Şagird kabineti hazırlandı.{extra}", "/profil", "Kabinet")
    if key == "scns_see":
        from app.routers.scans import list_sessions

        rows = await list_sessions(None, db, user)
        return _done(f"Skan sessiyaları hazırlandı. {len(rows)} sessiya.", "/scan", "Skan")
    if key == "crls_see":
        from app.routers.courses import list_courses

        rows = await list_courses(db, user)
        return _done(f"Kurslar siyahısı hazırlandı. {len(rows)} kurs.", "/courses", "Kurslar")
    if key == "crdt_see":
        from app.routers.courses import get_course

        data = await get_course(int(draft.course_id), db, user)
        name = str(getattr(data, "name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Kurs məlumatı hazırlandı.{extra}", f"/courses/{draft.course_id}", "Kurs")
    if key == "exls_see":
        from app.routers.exams import list_exams

        rows = await list_exams(None, None, None, db, user)
        return _done(f"İmtahanlar siyahısı hazırlandı. {len(rows)} imtahan.", "/exams", "İmtahanlar")
    if key == "exdt_see":
        from app.routers.exams import get_exam

        data = await get_exam(int(draft.exam_id), db, user)
        title = str(getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"İmtahan məlumatı hazırlandı.{extra}", f"/exams/{draft.exam_id}", "İmtahan")
    if key == "ssdt_see":
        from app.routers.exam_sessions import get_session

        data = await get_session(int(draft.order_id), db, user)
        title = str(getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"İmtahan sessiyası detalı hazırlandı.{extra}", "/exams", "Sessiya")
    if key == "adst_see":
        from app.routers.students_admin import admin_list_students

        data = await admin_list_students(db, user, None, None, None, "full_name", "asc", 50, 0)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Admin şagird siyahısı hazırlandı. {total} şagird.", "/admin/students", "Şagirdlər")
    if key == "adsx_see":
        from app.routers.students_admin import admin_students_summary

        data = await admin_students_summary(None, db, user)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Admin şagird xülasəsi hazırlandı. {total} şagird.", "/admin/students", "Şagirdlər")
    if key == "adsp_see":
        from app.routers.students_admin import admin_get_student_profile

        data = await admin_get_student_profile(int(draft.student_id), db, user)
        name = str(getattr(getattr(data, "student", None), "full_name", None) or getattr(data, "full_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Admin şagird profili hazırlandı.{extra}", f"/admin/students/{draft.student_id}", "Şagird")
    if key == "cssx_see":
        from app.routers.courses import students_summary

        data = await students_summary(int(draft.course_id), db, user)
        total = int(getattr(data, "total", 0) or 0)
        return _done(f"Kurs şagird xülasəsi hazırlandı. {total} şagird.", f"/courses/{draft.course_id}", "Şagirdlər")
    if key == "cssp_see":
        from app.routers.courses import get_student_profile

        data = await get_student_profile(int(draft.course_id), int(draft.student_id), db, user)
        name = str(getattr(getattr(data, "student", None), "full_name", None) or getattr(data, "full_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Kurs şagird profili hazırlandı.{extra}", f"/courses/{draft.course_id}", "Şagird")
    if key == "crst_see":
        from app.routers.courses import list_course_staff

        rows = await list_course_staff(int(draft.course_id), db, user)
        return _done(f"Kurs heyəti hazırlandı. {len(rows)} nəfər.", f"/courses/{draft.course_id}", "Heyət")
    if key == "opsd_see":
        from app.routers.courses import list_course_operator_sales

        rows = await list_course_operator_sales(int(draft.course_id), int(draft.user_id), None, None, db, user)
        return _done(f"Operator satış sifarişləri hazırlandı. {len(rows)} sifariş.", f"/courses/{draft.course_id}", "Satış")
    if key == "scdt_see":
        from app.routers.scans import get_session

        data = await get_session(int(draft.order_id), db, user)
        title = str(getattr(data, "exam_title", "") or getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"Skan sessiyası detalı hazırlandı.{extra}", "/scan", "Skan")
    if key == "srdt_see":
        from app.routers.scans import get_result

        data = await get_result(int(val), db, user)
        name = str(getattr(data, "student_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Skan nəticəsi detalı hazırlandı.{extra}", "/scan", "Skan")
    if key == "pubx_see":
        from app.routers.admin_course_exam_sales import admin_publish_exams

        rows = await admin_publish_exams(None, None, db, user)
        return _done(f"Admin nəşr imtahanları hazırlandı. {len(rows)} imtahan.", "/admin/exam-sales", "Nəşr")
    if key == "sctl_see":
        from app.routers.student_marketplace import list_student_exams

        rows = await list_student_exams(None, None, None, None, None, None, None, db, user)
        return _done(f"Şagird imtahan kataloqu hazırlandı. {len(rows)} imtahan.", "/imtahanlar", "Kataloq")
    if key == "sctd_see":
        from app.routers.student_marketplace import get_student_exam

        data = await get_student_exam(int(draft.exam_id), db, user)
        title = str(getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"Şagird kataloq imtahanı hazırlandı.{extra}", f"/imtahanlar/{draft.exam_id}", "Kataloq")
    if key == "brul_see":
        from app.routers.bonuses import list_rules

        rows = await list_rules(db, user, None)
        return _done(f"Bonus qaydaları hazırlandı. {len(rows)} qayda.", "/bonuses", "Bonus")
    if key == "bawd_see":
        from app.routers.bonuses import list_awards_admin

        rows = await list_awards_admin(db, user, None, 100)
        return _done(f"Bonus mükafat qeydləri hazırlandı. {len(rows)} qeyd.", "/bonuses", "Bonus")
    if key == "feed_see":
        from app.routers.content import public_home_feed

        data = await public_home_feed(db, user, 12)
        posts = list(getattr(data, "posts", None) or [])
        anns = list(getattr(data, "announcements", None) or [])
        return _done(f"Ana lent hazırlandı. {len(posts)} yazı, {len(anns)} elan.", "/", "Lent")
    if key == "fdst_see":
        from app.routers.content import public_feed_detail

        data = await public_feed_detail(int(draft.order_id), db, user)
        title = str(getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"Lent yazısı hazırlandı.{extra}", f"/lent/{draft.order_id}", "Lent")
    if key == "nprf_see":
        from app.routers.student_portal import get_notification_prefs

        await get_notification_prefs(user, db)
        return _done("Şagird bildiriş ayarları hazırlandı.", "/profil", "Bildiriş")
    if key == "oprs_see":
        from app.routers.auth import list_operators

        rows = await list_operators(db, user)
        return _done(f"Operatorlar siyahısı hazırlandı. {len(rows)} nəfər.", "/operators", "Operatorlar")
    if key == "grsm_see":
        from app.routers.essay_grading import get_grading_summary

        data = await get_grading_summary(int(draft.exam_id), db, user)
        title = str(getattr(data, "exam_title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"Müəllim yoxlama xülasəsi hazırlandı.{extra}", "/yoxlama", "Yoxlama")
    if key == "grit_see":
        from app.routers.essay_grading import list_items

        data = await list_items(int(draft.exam_id), None, False, False, db, user)
        items = list(getattr(data, "items", None) or [])
        return _done(f"Müəllim yoxlama sualları hazırlandı. {len(items)} sual.", "/yoxlama", "Yoxlama")
    if key == "grdt_see":
        from app.routers.essay_grading import get_item

        data = await get_item(int(draft.exam_id), str(draft.body), db, user)
        item = str(getattr(data, "item_id", "") or draft.body or "")
        extra = f" {item}." if item else ""
        return _done(f"Müəllim yoxlama sualı hazırlandı.{extra}", "/yoxlama", "Yoxlama")
    if key == "baud_see":
        from app.routers.exams import get_exam_booklet_audit

        await get_exam_booklet_audit(int(draft.exam_id), db, user, "A")
        return _done("İmtahan kitabça yoxlaması hazırlandı.", f"/exams/{draft.exam_id}", "Kitabça")
    if key == "scrl_see":
        from app.routers.exams import list_score_rules

        rows = await list_score_rules(user)
        return _done(f"Bal qaydaları hazırlandı. {len(rows)} qayda.", "/exams", "Bal")
    if key == "cscp_see":
        from app.routers.certificates import scopes

        rows = await scopes(user, db)
        return _done(f"Sertifikat sahələri hazırlandı. {len(rows)} sahə.", "/certificates", "Sertifikat")
    if key == "regn_see":
        from app.routers.regions import list_regions

        rows = await list_regions(db)
        return _done(f"Regionlar hazırlandı. {len(rows)} region.", "/regions", "Region")
    if key == "area_see":
        from app.routers.regions import list_areas

        rows = await list_areas(int(draft.order_id), db)
        return _done(f"Ərazilər hazırlandı. {len(rows)} ərazi.", "/regions", "Ərazi")
    if key == "venu_see":
        from app.routers.regions import list_venues

        rows = await list_venues(int(draft.order_id), db)
        return _done(f"Məkanlar hazırlandı. {len(rows)} məkan.", "/regions", "Məkan")
    if key == "sets_see":
        from app.routers.settings import admin_settings

        data = await admin_settings(user, db)
        name = str(getattr(data, "system_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Sistem ayarları hazırlandı.{extra}", "/admin/settings", "Ayarlar")
    if key == "moff_see":
        from app.routers.booklet_sales import list_my_offers

        rows = await list_my_offers(int(draft.course_id), True, db, user)
        return _done(f"Kurs kitabça satış təklifləri hazırlandı. {len(rows)} təklif.", f"/courses/{draft.course_id}", "Təklif")
    if key == "cfre_see":
        from app.routers.tickets import get_course_free_ticket_allowance

        await get_course_free_ticket_allowance(int(draft.course_id), db, user)
        return _done("Kurs pulsuz bilet icazəsi hazırlandı.", f"/courses/{draft.course_id}", "Bilet")
    if key == "expr_see":
        from app.routers.tickets import list_exam_course_prices

        rows = await list_exam_course_prices(int(draft.exam_id), db, user)
        n = len(rows) if isinstance(rows, list) else len(getattr(rows, "courses", None) or getattr(rows, "items", None) or [])
        return _done(f"İmtahan kurs qiymətləri hazırlandı. {n} kurs.", f"/exams/{draft.exam_id}", "Qiymət")
    if key == "finl_see":
        from app.routers.tickets import lookup_student_fin

        data = await lookup_student_fin(val, db, user)
        if getattr(data, "found", False):
            name = str(getattr(data, "full_name", "") or "")
            extra = f" {name}." if name else ""
            return _done(f"FİN şagird axtarışı hazırlandı.{extra}", "/tickets", "FİN")
        return _done("FİN şagird axtarışı hazırlandı. Nəticə tapılmadı.", "/tickets", "FİN")
    if key == "oqcr_see":
        from app.routers.open_questions import get_open_question_courses

        rows = await get_open_question_courses(db, user)
        return _done(f"Açıq sual kursları hazırlandı. {len(rows)} kurs.", "/yoxlama", "Açıq sual")
    if key == "oqex_see":
        from app.routers.open_questions import get_open_question_course_exams

        rows = await get_open_question_course_exams(int(draft.course_id), db, user)
        return _done(f"Açıq sual kurs imtahanları hazırlandı. {len(rows)} imtahan.", "/yoxlama", "Açıq sual")
    if key == "mtls_see":
        from app.routers.open_questions import get_my_marker_tasks_endpoint

        rows = await get_my_marker_tasks_endpoint(None, None, None, 300, db, user)
        return _done(f"Marker tapşırıq siyahısı hazırlandı. {len(rows)} tapşırıq.", "/yoxlama", "Marker")
    if key == "mtdt_see":
        from app.routers.open_questions import get_my_marker_task_detail_endpoint

        await get_my_marker_task_detail_endpoint(int(draft.order_id), db, user)
        return _done("Marker tapşırıq detalı hazırlandı.", "/yoxlama", "Marker")
    if key == "setd_see":
        from app.routers.ai_brain_sets import get_set

        data = await get_set(int(draft.order_id), db, user)
        title = str(getattr(getattr(data, "set", None), "title", None) or getattr(data, "title", "") or "")
        extra = f" {title}." if title else ""
        return _done(f"AI dəst detalı hazırlandı.{extra}", "/ai-brain", "AI Beyni")
    if key == "setf_see":
        from app.routers.ai_brain_sets import list_formats

        rows = await list_formats(user)
        n = len(rows) if isinstance(rows, (list, tuple, dict)) else 0
        return _done(f"AI dəst formatları hazırlandı. {n} format.", "/ai-brain", "AI Beyni")
    if key == "srcq_see":
        from app.routers.ai_brain_sources import list_items

        rows = await list_items(int(draft.order_id), db, user)
        n = len(rows) if isinstance(rows, list) else len(getattr(rows, "items", None) or [])
        return _done(f"AI mənbə sualları hazırlandı. {n} sual.", "/ai-brain", "AI Beyni")
    if key == "smpc_see":
        from app.routers.ai_brain_samples import sample_cards

        data = await sample_cards(int(draft.order_id), db, user)
        n = len((data or {}).get("images") or []) + len((data or {}).get("passages") or []) + len((data or {}).get("sections") or []) if isinstance(data, dict) else 0
        return _done(f"AI nümunə kartları hazırlandı. {n} kart.", "/ai-brain", "AI Beyni")
    if key == "etyd_see":
        from app.routers.exam_types import get_exam_type

        data = await get_exam_type(int(draft.order_id), db, user)
        label = str(getattr(data, "label", "") or "")
        extra = f" {label}." if label else ""
        return _done(f"İmtahan növü detalı hazırlandı.{extra}", "/exam-types", "Növ")
    if key == "shtd_see":
        from app.routers.answer_sheet_presets import get_answer_sheet_preset

        data = await get_answer_sheet_preset(int(draft.order_id), db, user)
        name = str(getattr(data, "name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Cavab vərəqi şablonu detalı hazırlandı.{extra}", "/answer-sheets", "Şablon")
    if key == "stkd_see":
        from app.routers.answer_sheet_stocks import get_answer_sheet_stock

        data = await get_answer_sheet_stock(int(draft.order_id), db, user)
        name = str(getattr(data, "name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Stok cavab kartı detalı hazırlandı.{extra}", "/answer-sheets", "Stok")
    if key == "cord_see":
        from app.routers.courses import get_course_coordinates

        await get_course_coordinates(int(draft.course_id), db, user)
        return _done("Kurs koordinatları hazırlandı.", f"/courses/{draft.course_id}", "Koordinat")
    if key == "retn_see":
        from app.routers.admin_storage import get_storage_settings

        data = await get_storage_settings(user, db)
        months = int(getattr(data, "retention_months", 0) or 0)
        return _done(f"Yaddaş saxlama ayarları hazırlandı. {months} ay.", "/admin/storage", "Yaddaş")
    if key == "rsum_see":
        from app.routers.reports import exam_summary

        data = await exam_summary(int(draft.exam_id), db, user)
        avg = (data or {}).get("average") if isinstance(data, dict) else getattr(data, "average", 0)
        return _done(f"İmtahan hesabat xülasəsi hazırlandı. Orta: {avg}.", "/reports", "Hesabat")
    if key == "hist_see":
        from app.routers.reports import student_history

        data = await student_history(int(draft.student_id), db, user)
        rows = list((data or {}).get("history") or []) if isinstance(data, dict) else list(getattr(data, "history", None) or [])
        return _done(f"Şagird tarixçəsi hazırlandı. {len(rows)} nəticə.", "/reports", "Tarixçə")
    if key == "tchr_see":
        from app.routers.users import list_teachers

        rows = await list_teachers(user, db)
        return _done(f"Müəllimlər siyahısı hazırlandı. {len(rows)} müəllim.", "/admin/users", "Müəllim")
    if key == "scpd_see":
        from app.routers.exam_scoring_profiles import get_scoring_profile

        data = await get_scoring_profile(int(draft.order_id), db, user)
        name = str(getattr(data, "name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Hesablama profili detalı hazırlandı.{extra}", "/scoring-profiles", "Profil")
    if key == "fdet_see":
        from app.routers.scoring_formula_presets import get_formula_preset

        data = await get_formula_preset(int(draft.order_id), db, user)
        label = str(getattr(data, "label", "") or "")
        extra = f" {label}." if label else ""
        return _done(f"Bal formula detalı hazırlandı.{extra}", "/scoring-profiles", "Formula")
    if key == "ldet_see":
        from app.routers.course_exam_sales import get_listing

        data = await get_listing(int(draft.order_id), db, user)
        price = getattr(data, "default_price_amount", "")
        return _done(f"Listing detalı hazırlandı. {price} AZN.", "/sales-tools", "Listing")
    if key == "lprc_see":
        from app.routers.course_exam_sales import resolve_price

        data = await resolve_price(int(draft.order_id), 6, db, user)
        price = getattr(data, "price_amount", "")
        return _done(f"Listing qiyməti hazırlandı. {price} AZN.", "/sales-tools", "Qiymət")
    if key == "mktd_see":
        from app.routers.course_exam_sales import marketplace_course_detail

        data = await marketplace_course_detail(int(draft.course_id), db, user)
        name = str(getattr(data, "course_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Marketpleys kurs detalı hazırlandı.{extra}", "/kurs-imtahanlari", "Kurs")
    if key == "mkcp_see":
        from app.routers.course_exam_sales import marketplace_compare_listing

        rows = await marketplace_compare_listing(int(draft.order_id), db, user)
        return _done(f"Marketpleys listing müqayisəsi hazırlandı. {len(rows)} təklif.", "/kurs-imtahanlari", "Müqayisə")
    if key == "appd_see":
        from app.routers.course_exam_sales import get_application

        data = await get_application(int(draft.order_id), db, user)
        name = str(getattr(data, "student_full_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Müraciət detalı hazırlandı.{extra}", "/sales-tools", "Müraciət")
    if key == "cgrn_see":
        from app.routers.courses import list_course_exam_grants

        rows = await list_course_exam_grants(int(draft.course_id), db, user)
        return _done(f"Kurs imtahan qrantları hazırlandı. {len(rows)} qrant.", f"/courses/{draft.course_id}", "Qrant")
    if key == "egrn_see":
        from app.routers.tickets import list_exam_course_grants

        rows = await list_exam_course_grants(int(draft.exam_id), db, user)
        return _done(f"İmtahan kurs qrantları hazırlandı. {len(rows)} qrant.", "/admin/exam-sales", "Qrant")
    if key == "fmtp_see":
        from app.routers.answer_sheet_presets import list_format_profiles

        rows = await list_format_profiles(user)
        n = len(rows) if isinstance(rows, list) else len((rows or {}).get("profiles") or (rows or {}).get("items") or [])
        return _done(f"Cavab vərəqi format profilləri hazırlandı. {n} profil.", "/designer", "Format")
    if key == "omrt_see":
        from app.routers.answer_sheets import get_exam_omr_template

        await get_exam_omr_template(int(draft.exam_id), db, user)
        return _done("İmtahan OMR şablonu hazırlandı.", f"/exams/{draft.exam_id}", "OMR")
    if key == "shuu_see":
        from app.routers.answer_sheets import get_sheet_by_uuid

        data = await get_sheet_by_uuid(str(val), db, user)
        exam_id = getattr(data, "exam_id", "")
        return _done(f"Cavab vərəqi UUID məlumatı hazırlandı. İmtahan {exam_id}.", "/exams", "Kart")
    if key == "fcom_see":
        from app.routers.content import public_feed_comments

        rows = await public_feed_comments(int(draft.order_id), db, user)
        return _done(f"Lent şərhləri hazırlandı. {len(rows)} şərh.", f"/elan/{draft.order_id}", "Şərh")
    if key == "pthm_see":
        from app.routers.exam_topics import list_poster_themes

        rows = await list_poster_themes()
        return _done(f"Poster mövzuları hazırlandı. {len(rows)} mövzu.", "/exam-topics", "Poster")
    if key == "dimm_see":
        from app.routers.question_bank import ai_dim_models

        data = await ai_dim_models(user)
        rows = list((data or {}).get("models") or [])
        return _done(f"DIM modelləri hazırlandı. {len(rows)} model.", "/question-bank", "DIM")
    if key == "knws_see":
        from app.routers.ai_brain import knowledge_search

        data = await knowledge_search("monitorinq_6", str(val), 8, db, user)
        hits = list((data or {}).get("hits") or [])
        return _done(f"AI bilik axtarışı hazırlandı. {len(hits)} nəticə.", "/ai-brain", "Bilik")
    if key == "aavl_see":
        from app.routers.ai_brain_sets import available

        sector = "ru" if "ru" in norm_az(val) else "az"
        data = await available(sector, "questions", None, None, "all", None, db, user)
        n = len(data or {})
        return _done(f"AI mövcud sual sayı hazırlandı. {n} fənn.", "/ai-brain", "AI Beyni")
    if key == "abnk_see":
        from app.routers.ai_brain_sets import bank_target_subjects

        rows = await bank_target_subjects(None, db, user)
        return _done(f"AI bank hədəf fənləri hazırlandı. {len(rows)} fənn.", "/ai-brain", "AI Beyni")
    if key == "atsrc_see":
        from app.routers.ai_brain_tests import test_sources

        sector = "ru" if "ru" in norm_az(val) else "az"
        rows = await test_sources(sector, db, user)
        return _done(f"AI test mənbələri hazırlandı. {len(rows)} mənbə.", "/ai-brain", "AI Beyni")
    if key == "atop_see":
        from app.routers.ai_brain_tests import topic_options

        parts = str(val).split()
        sector = "ru" if parts and parts[0].lower() == "ru" else "az"
        grade = int(parts[-1]) if parts and parts[-1].isdigit() else 6
        subject = " ".join(parts[1:-1] if parts and parts[-1].isdigit() else parts[1:]) or "Riyaziyyat"
        rows = await topic_options(sector, subject, grade, db, user)
        return _done(f"AI test mövzu seçimləri hazırlandı. {len(rows)} mövzu.", "/ai-brain", "AI Beyni")
    if key == "tixs_see":
        from app.routers.student_portal import my_student_profile

        data = await my_student_profile(user, db)
        rows = list(getattr(data, "registrations", None) or [])
        return _done(f"Şagird biletləri hazırlandı. {len(rows)} bilet.", "/biletlerim", "Bilet")
    if key == "abut_see":
        from app.routers.settings import public_settings

        data = await public_settings(db)
        name = str(getattr(data, "system_name", "") or "")
        extra = f" {name}." if name else ""
        return _done(f"Haqqında məlumatı hazırlandı.{extra}", "/haqqinda", "Haqqında")
    if key == "elig_see":
        from app.routers.course_exam_sales import list_eligible

        rows = await list_eligible(int(draft.course_id), None, None, db, user)
        return _done(f"Kursun satışa uyğun imtahanları hazırlandı. {len(rows)} imtahan.", "/sales-tools", "Satış")
    if key == "set_file":
        from app.routers.ai_brain_sets import export_pdf

        kind = "teacher" if "muellim" in norm_az(val) or "teacher" in val else "key" if "key" in val or "acar" in norm_az(val) else "student"
        approved = "tesdiq" in norm_az(val) or "tesdiq" in str(_x(draft).get("phrase") or "")
        await export_pdf(int(draft.order_id), kind, approved, db, user)
        return _done("Dəst PDF faylı hazırlandı.", "/ai-brain", "AI Beyni")
    if key == "set_ok":
        from app.routers.ai_brain_sets import export_docx, export_pdf, export_xlsx

        if "excel" in n or "xlsx" in n:
            await export_xlsx(int(draft.order_id), db, user)
            return _done("Dəst Excel hazırlandı.", "/ai-brain", "AI Beyni")
        if "word" in n or "docx" in n:
            teacher = "muellim" in n or "teacher" in n
            await export_docx(int(draft.order_id), teacher, True, db, user)
            return _done("Dəst Word hazırlandı.", "/ai-brain", "AI Beyni")
        kind = "teacher" if "muellim" in n or "teacher" in n else "key" if "key" in n or "acar" in n else "student"
        await export_pdf(int(draft.order_id), kind, True, db, user)
        return _done("Dəst PDF faylı hazırlandı.", "/ai-brain", "AI Beyni")
    from app.routers.answer_sheets import download_sheet_by_uuid

    await download_sheet_by_uuid(int(draft.exam_id), str(draft.body), db, user)
    return _done("Köhnə cavab kartı PDF hazırlandı.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")
