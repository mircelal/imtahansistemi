# Kurs cavab kartı yoxlaması (OMR) — balans və icazə axını

## Model

Admin kurs üçün üç ayrı icazə və tarif təyin edir:

| Sahə | Mənası |
|------|--------|
| `can_create_own_exams` | Öz imtahanı / sessiyası yarada bilər |
| `can_check_answers` | Öz imtahanında OMR skan |
| `can_design_sheets` | Öz cavab kartı şablonunu dizayn edə bilər |
| `scan_price_cents` | Kursun öz tarifi (boşdursa qlobal) |

Platform (ümumi) imtahan üçün ayrıca `course_exam_grants`:

| Sahə | Mənası |
|------|--------|
| `can_check` | Bu kurs həmin imtahanı skan edə bilər |
| `scan_price_cents` | Bu imtahan+kurs tarifi |

**Tarif sırası:** qrant qiyməti → kurs qiyməti → qlobal `scan.price_per_sheet_cents`.

Bilet satışı yoxlama icazəsi vermir.

## Ödəniş qaydaları

- Debit skanı edən kursun kisəsindən çıxır (öz imtahanı və ya qrantlı platform skanı).
- Platform imtahanını **admin** skan edəndə tutulma olmur.
- Qiymət `0` olduqda skan pulsuzdur.
- Status `ERROR` → tutulmur; `OK` və `MANUAL_REVIEW` → tutulur.
- Debit hər `ScanResult` üçün idempotentdir (`ref_type=scan_result`).
- Yükləmədən əvvəl balans kifayət etməsə → HTTP **402** `INSUFFICIENT_WALLET_BALANCE`.

## Nəticələr

Kurs öz şagirdlərinin nəticəsini həmişə görür və manual düzəliş edə bilər (`ScanResult.student.course_id`), skanı admin etsə belə. Şagird rolu düzəliş edə bilməz.

## Ops aktivləşdirmə

1. Admin → Ayarlar: qlobal yoxlama qiyməti (istəyə görə).
2. Admin → Kurslar: icazələr + kurs tarifi.
3. Platform imtahanında: kurs qiymətləri panelində «Yoxlaya bilər» + imtahan tarifi.
4. Kurs paneli → Maliyyə: balans.
5. `/scan?exam=…` — uğurlu kart → `scan_debit`.

## Əsas kod

- `backend/app/services/course_caps.py` — icazə və qrant
- `backend/app/services/course_wallet.py` — tarif sırası, debit, pre-check
- `backend/app/worker/scan_tasks.py` — `_debit_after_scan_result`
- `backend/app/routers/scans.py` — upload öncəsi balans və icazə
- `backend/app/routers/settings.py` — qlobal qiymət
