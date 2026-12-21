"""Bal qaydası üçün ortaq köməkçilər.

Hər qayda öz faylında fənn aralığını və cavab kartının sual növlərini
(qapalı / kod / yazılı) elan edir. Əmsallar buradan çıxır ki, kartın
quruluşu dəyişəndə cədvəl əl ilə yenidən hesablanmasın.

Üç prinsip:
- ``dim_double_written``: yazılı sual 2 vahid, qapalı və kod 1 vahid.
  Əmsal elə seçilir ki, hamısı düzgün olanda fənn balı 100 olsun.
- ``equal_items``: hər tapşırıq (qapalı, kod, yazılı) eyni xalda;
  fənn balı düzgün sayının faizidir (0–100).
- ``raw_point``: ARTİ/ETN monitorinq — hər düzgün cavab 1 bal,
  səhv mənfi vermir; fənn maks = sual sayı.
"""

from __future__ import annotations

from typing import Any

KIND_LABEL_AZ = {
    "mcq": "qapalı",
    "tf": "doğru/yanlış",
    "choice_group": "uyğunluq",
    "grid_in": "rəqəm",
    "essay": "yazılı",
}


def normalize_kind_run_row(row: Any) -> dict[str, Any]:
    """(from, to, qtype) və ya dict → vahid kind_run sətri."""
    if isinstance(row, dict):
        kind = str(row.get("qtype") or "mcq").strip().lower().replace("-", "_")
        lo = int(row["from_q"])
        hi = int(row["to_q"])
        out: dict[str, Any] = {"from_q": lo, "to_q": hi, "qtype": kind}
        if kind == "mcq" and row.get("multi"):
            out["multi"] = True
        if kind == "choice_group":
            try:
                parts = int(row.get("parts") or 4)
            except (TypeError, ValueError):
                parts = 4
            try:
                choices = int(row.get("choices") or 2)
            except (TypeError, ValueError):
                choices = 2
            out["parts"] = max(1, min(12, parts))
            out["choices"] = max(2, min(5, choices))
            if str(row.get("partial") or "") == "dy":
                out["partial"] = "dy"
        if kind == "essay":
            try:
                lines = int(row.get("lines") or row.get("max_lines") or 9)
            except (TypeError, ValueError):
                lines = 9
            out["lines"] = max(1, min(40, lines))
            try:
                scale = int(row.get("scale") or 0)
            except (TypeError, ValueError):
                scale = 0
            if 1 <= scale <= 10:
                out["scale"] = scale
        if kind == "grid_in":
            try:
                rows = int(row.get("rows") or 1)
            except (TypeError, ValueError):
                rows = 1
            out["rows"] = max(1, min(8, rows))
        return out
    if isinstance(row, (list, tuple)) and len(row) >= 3:
        kind = str(row[2]).strip().lower().replace("-", "_")
        out = {"from_q": int(row[0]), "to_q": int(row[1]), "qtype": kind}
        if kind == "choice_group":
            out["parts"] = 4
            out["choices"] = 2
        if kind == "essay":
            out["lines"] = 9
        if kind == "grid_in":
            out["rows"] = 1
        return out
    raise ValueError(f"kind_run formatı yanlışdır: {row!r}")


def essay_scale_for(grading_config: dict | None, question_number: int) -> int | None:
    """Esse N ballıq şkaladadırsa N (məs. 9-cu sinif xarici dil essesi — 5), yoxsa None."""
    for run in (grading_config or {}).get("kind_runs") or []:
        if not isinstance(run, dict) or str(run.get("qtype") or "") != "essay" or not run.get("scale"):
            continue
        try:
            if int(run["from_q"]) <= int(question_number) <= int(run["to_q"]):
                return int(run["scale"])
        except (KeyError, TypeError, ValueError):
            continue
    return None


def dy_partial_questions(grading_config: dict | None) -> set[int]:
    """Doğru/yanlış bəndli suallar: hamısı düz → 1, biri səhv → 0.5, qalan hallar → 0."""
    out: set[int] = set()
    for run in (grading_config or {}).get("kind_runs") or []:
        if not isinstance(run, dict) or str(run.get("partial") or "") != "dy":
            continue
        try:
            out.update(range(int(run["from_q"]), int(run["to_q"]) + 1))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def multi_select_questions(grading_config: dict | None) -> set[int]:
    """Bir neçə düzgün variantı ola bilən qapalı suallar: bütün düzgün bəndlər seçiləndə 1, əks halda 0."""
    out: set[int] = set()
    for run in (grading_config or {}).get("kind_runs") or []:
        if not isinstance(run, dict) or str(run.get("qtype") or "") != "mcq" or not run.get("multi"):
            continue
        try:
            out.update(range(int(run["from_q"]), int(run["to_q"]) + 1))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def multi_select_letters(value: Any) -> str:
    """«CA», «A,C», «MULTI» → sıralanmış unikal hərflər («AC»); hərf yoxdursa boş."""
    raw = str(value or "").upper()
    if raw == "MULTI":
        return ""
    return "".join(sorted({ch for ch in raw if "A" <= ch <= "H"}))


def dim_relative_params(
    units: int, *, guess: bool = False, options_k: int = 5, written_weight: int = 2
) -> dict[str, Any]:
    """Qapalı/kod = 100/vahid, yazılı = w·100/vahid. Vahid = qapalı + kod + w×yazılı (adətən w=2)."""
    if units <= 0:
        raise ValueError("bal vahidi 0-dan böyük olmalıdır")
    return {
        "closed_coeff": round(100.0 / units, 8),
        "open_coded_coeff": round(100.0 / units, 8),
        "open_written_coeff": round(written_weight * 100.0 / units, 8),
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": bool(guess),
        "options_k": int(options_k),
    }


def equal_item_params(item_count: int) -> dict[str, Any]:
    """Hər tapşırıq eyni pay. item_count düzgün cavab → fənn balı 100."""
    if item_count <= 0:
        raise ValueError("fənn sual sayı 0-dan böyük olmalıdır")
    coeff = round(100.0 / item_count, 8)
    return {
        "closed_coeff": coeff,
        "open_coded_coeff": coeff,
        "open_written_coeff": coeff,
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": False,
        "options_k": 5,
    }


def raw_point_params(item_count: int, *, options_k: int = 4) -> dict[str, Any]:
    """ARTİ monitorinq: hər düzgün = 1 bal; səhv nəticəyə təsir etmir."""
    if item_count <= 0:
        raise ValueError("fənn sual sayı 0-dan böyük olmalıdır")
    return {
        "closed_coeff": 1.0,
        "open_coded_coeff": 1.0,
        "open_written_coeff": 1.0,
        "relative_max": float(item_count),
        "round_step": 0.1,
        "guess_correction": False,
        "options_k": int(options_k),
    }


def _covers(spans: list[tuple[int, int]], question_count: int, *, label: str) -> None:
    if question_count < 1:
        raise ValueError(f"{label}: sual sayı boşdur")
    seen = [False] * (question_count + 1)
    for lo, hi in spans:
        if lo < 1 or hi > question_count or hi < lo:
            raise ValueError(f"{label}: yanlış aralıq {lo}–{hi} (sual sayı {question_count})")
        for n in range(lo, hi + 1):
            if seen[n]:
                raise ValueError(f"{label}: {n} nömrəli sual təkrarlanır")
            seen[n] = True
    missing = [n for n in range(1, question_count + 1) if not seen[n]]
    if missing:
        raise ValueError(f"{label}: əhatə olunmayan suallar: {missing[:8]}")


def booklet_sections(
    subjects: list[dict[str, Any]],
    kind_runs: list[Any],
) -> list[dict[str, Any]]:
    """Fənn aralığı ilə kartın sual növü kəsişir — kitabça ardıcıllığı sual nömrəsinə görədir."""
    out: list[dict[str, Any]] = []
    for raw in kind_runs:
        run = normalize_kind_run_row(raw)
        kind = str(run["qtype"]).strip().lower()
        label = KIND_LABEL_AZ.get(kind, kind)
        lo = int(run["from_q"])
        hi = int(run["to_q"])
        for sub in subjects:
            a = max(lo, int(sub["from_q"]))
            b = min(hi, int(sub["to_q"]))
            if a > b:
                continue
            title = str(sub["title"])
            sec: dict[str, Any] = {
                "subject_code": str(sub["code"]),
                "title": f"{title} — {label}",
                "from_q": a,
                "to_q": b,
                "qtype": kind,
            }
            if kind == "choice_group":
                sec["parts"] = int(run.get("parts") or 4)
                sec["choices"] = int(run.get("choices") or 2)
                if run.get("partial"):
                    sec["partial"] = run["partial"]
            if kind == "essay" and run.get("scale"):
                sec["scale"] = int(run["scale"])
            if kind == "mcq" and run.get("multi"):
                sec["multi"] = True
            out.append(sec)
    out.sort(key=lambda row: (int(row["from_q"]), int(row["to_q"])))
    return out


class ScoreRule:
    """Bir imtahan formatının bal cədvəli və kitabça/cavab ardıcıllığı."""

    def __init__(
        self,
        *,
        slug: str,
        name: str,
        category: str,
        description: str,
        grades: tuple[int, ...],
        question_count: int,
        options_per_question: int,
        max_total: float,
        version: int,
        subjects: list[dict[str, Any]],
        kind_runs: list[Any],
        formula_style: str,
        guess_correction: bool = False,
        options_k: int = 5,
        answer_card: str = "",
        scoring_locked: bool = True,
        negative_marking: bool = False,
    ) -> None:
        self.slug = slug
        self.name = name
        self.category = category
        self.description = description
        self.grades = tuple(int(g) for g in grades)
        self.question_count = int(question_count)
        self.options_per_question = int(options_per_question)
        self.max_total = float(max_total)
        self.version = int(version)
        self.subjects_in = [dict(s) for s in subjects]
        self.kind_runs = [normalize_kind_run_row(row) for row in kind_runs]
        self.formula_style = formula_style
        self.guess_correction = bool(guess_correction)
        self.options_k = int(options_k)
        self.answer_card = answer_card
        self.scoring_locked = bool(scoring_locked)
        self.negative_marking = bool(negative_marking)
        self.sections = booklet_sections(self.subjects_in, self.kind_runs)
        self._validate()

    def _validate(self) -> None:
        if self.formula_style not in ("dim_double_written", "equal_items", "raw_point"):
            raise ValueError(f"{self.slug}: naməlum formula_style {self.formula_style}")
        _covers(
            [(int(r["from_q"]), int(r["to_q"])) for r in self.kind_runs],
            self.question_count,
            label=f"{self.slug} sual növləri",
        )
        _covers(
            [(int(s["from_q"]), int(s["to_q"])) for s in self.subjects_in],
            self.question_count,
            label=f"{self.slug} fənnlər",
        )
        _covers(
            [(int(s["from_q"]), int(s["to_q"])) for s in self.sections],
            self.question_count,
            label=f"{self.slug} kitabça bölmələri",
        )

    def kind_counts(self, code: str) -> tuple[int, int, int]:
        """(qapalı, kod, yazılı) sayı."""
        closed = coded = written = 0
        for sec in self.sections:
            if sec["subject_code"] != code:
                continue
            n = int(sec["to_q"]) - int(sec["from_q"]) + 1
            kind = sec["qtype"]
            if kind == "essay":
                written += n
            elif kind == "grid_in":
                coded += n
            else:
                closed += n
        return closed, coded, written

    def formula_params_for(self, code: str) -> dict[str, Any]:
        closed, coded, written = self.kind_counts(code)
        total = closed + coded + written
        if self.formula_style == "equal_items":
            return equal_item_params(total)
        if self.formula_style == "raw_point":
            return raw_point_params(total, options_k=self.options_k)
        weights = {
            int(sec.get("scale") or 2)
            for sec in self.sections
            if sec["subject_code"] == code and sec["qtype"] == "essay"
        }
        if len(weights) > 1:
            raise ValueError(f"{self.slug}/{code}: bir fənndə fərqli esse şkalası ola bilməz")
        w = weights.pop() if weights else 2
        units = closed + coded + w * written
        return dim_relative_params(units, guess=self.guess_correction, options_k=self.options_k, written_weight=w)

    def formula_config(self) -> dict[str, Any]:
        subjects: list[dict[str, Any]] = []
        for raw in self.subjects_in:
            code = str(raw["code"])
            row: dict[str, Any] = {
                "code": code,
                "title": str(raw["title"]),
                "weight": float(raw.get("weight", 1.0)),
                "priority": int(raw.get("priority", 0)),
                "formula": "weighted_linear",
                "formula_params": self.formula_params_for(code),
                "from_q": int(raw["from_q"]),
                "to_q": int(raw["to_q"]),
            }
            subjects.append(row)
        return {
            "version": self.version,
            "slug": self.slug,
            "question_count": self.question_count,
            "options_per_question": self.options_per_question,
            "negative_marking": self.negative_marking,
            "max_total": self.max_total,
            "scoring_locked": self.scoring_locked,
            "answer_card": self.answer_card,
            "grades": list(self.grades),
            "subjects": subjects,
            "booklet_sections": [dict(s) for s in self.sections],
            "kind_runs": [dict(r) for r in self.kind_runs],
        }

    def as_builtin_spec(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "formula_config": self.formula_config(),
        }
