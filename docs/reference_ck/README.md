# İstinad cavab kartı (Buraxılış A3)

Mənbə: `9-cu_sinif_CK.pdf` (VIII–IX–X buraxılış).

| | |
|--|--|
| Kağız | A3 landşaft 420×297 mm |
| Üzlər | 2 |
| Marker | 4 künc fiducial |
| MCQ | A–E |
| Grid-in | 12, 25, 72–77 |
| Esse / açıq yazı | 26, 45–46, 55–56, 78–81 |

Profil kodu: `buraxilis_a3_duplex_viii_x` — `backend/app/services/sheet_format_profiles.py`.

Preset seed: `POST /api/answer-sheet-presets/ensure-buraxilis-ref` (admin) və ya
`buraxilis_a3_ref_layout.ensure_buraxilis_a3_ref_preset`.

Skan: OMR (MCQ/grid) + Sonnet AI (açıq crop OCR və yoxlama). Fərqli ölçülü kartlar eyni boru xətti + öz `template_config` / `open_blocks`. A4 duplex üz1/üz2 cütləri essay crop üçün səhifə filtrli kəsilir.
