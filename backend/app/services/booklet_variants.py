"""Variant üzrə deterministik sual və MCQ variant qarışdırma."""

from __future__ import annotations

import hashlib
import random
from typing import Any


def variant_seed(exam_id: int, variant: str) -> int:
    raw = f"{exam_id}:{str(variant or 'A').upper()}".encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:16], 16)


def _rng(exam_id: int, variant: str) -> random.Random:
    return random.Random(variant_seed(exam_id, variant))


def shuffle_question_orders(
    orders: list[int],
    *,
    exam_id: int,
    variant: str,
    shuffle_questions: bool = True,
) -> list[int]:
    """Return a new order of question order_index values for the variant."""
    items = list(orders)
    if not shuffle_questions or len(items) < 2:
        return items
    # Variant A keeps original order for predictability
    if str(variant or "A").upper() == "A":
        return items
    rng = _rng(exam_id, variant)
    rng.shuffle(items)
    return items


def shuffle_mcq_choices(
    choices: list[dict[str, Any]],
    *,
    exam_id: int,
    variant: str,
    question_order: int,
    shuffle_choices: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """
    Shuffle MCQ choice bodies; keep display keys A,B,C… in order.
    Returns (new_choices, key_map) where key_map maps new_key -> original_key.
    """
    if not choices or not shuffle_choices or str(variant or "A").upper() == "A":
        identity = {str(c.get("key", "")).upper(): str(c.get("key", "")).upper() for c in choices}
        return list(choices), identity

    bodies = []
    for ch in choices:
        if not isinstance(ch, dict):
            continue
        bodies.append(
            {
                "orig_key": str(ch.get("key", "")).strip().upper(),
                "html": ch.get("html") or "",
            }
        )
    if len(bodies) < 2:
        identity = {b["orig_key"]: b["orig_key"] for b in bodies}
        return list(choices), identity

    rng = random.Random(variant_seed(exam_id, f"{variant}:q{question_order}"))
    rng.shuffle(bodies)
    letters = "ABCDEFGH"
    new_choices: list[dict[str, Any]] = []
    key_map: dict[str, str] = {}
    for i, b in enumerate(bodies):
        new_key = letters[i] if i < len(letters) else str(i + 1)
        new_choices.append({"key": new_key, "html": b["html"]})
        key_map[new_key] = b["orig_key"]
    return new_choices, key_map


def remap_correct_key(original_correct: str, key_map: dict[str, str]) -> str:
    """key_map is new_key -> original_key; invert to find new key for original correct."""
    orig = (original_correct or "").strip().upper()
    if not orig or not key_map:
        return orig
    for new_key, old_key in key_map.items():
        if old_key == orig:
            return new_key
    return orig


def apply_variant_to_questions(
    questions_by_order: dict[int, dict],
    *,
    exam_id: int,
    variant: str,
    shuffle_questions: bool = True,
    shuffle_choices: bool = True,
) -> tuple[list[dict], dict[int, str]]:
    """
    Returns:
      - ordered list of question dicts (with possibly shuffled choices)
      - answer_key_map: display_number (1..n) -> correct_key (for MCQ)
    """
    orders = sorted(int(k) for k in questions_by_order.keys())
    shuffled_orders = shuffle_question_orders(
        orders, exam_id=exam_id, variant=variant, shuffle_questions=shuffle_questions
    )
    out: list[dict] = []
    answer_key: dict[int, str] = {}
    for display_num, order_idx in enumerate(shuffled_orders, start=1):
        item = dict(questions_by_order[order_idx])
        item["display_number"] = display_num
        item["source_order_index"] = order_idx
        opts = item.get("options")
        qtype = str(item.get("qtype") or "mcq").lower()
        if qtype == "mcq" and isinstance(opts, dict):
            choices = opts.get("choices")
            if isinstance(choices, list) and choices:
                new_choices, key_map = shuffle_mcq_choices(
                    [c for c in choices if isinstance(c, dict)],
                    exam_id=exam_id,
                    variant=variant,
                    question_order=order_idx,
                    shuffle_choices=shuffle_choices,
                )
                correct = str(opts.get("correct_key") or "").strip().upper()
                new_correct = remap_correct_key(correct, key_map)
                item["options"] = {**opts, "choices": new_choices, "correct_key": new_correct}
                if new_correct:
                    answer_key[display_num] = new_correct
        out.append(item)
    return out, answer_key
