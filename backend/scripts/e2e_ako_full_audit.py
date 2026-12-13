"""AKO buraxılış axını: imtahan → açar → kart/preset → readiness → skan qapısı."""
from __future__ import annotations

import json
import sys
import time
import traceback

import httpx

from app.security import create_access_token

BASE = "http://localhost:8000"
TOKEN = create_access_token("1")
H = {"Authorization": f"Bearer {TOKEN}"}


def req(method: str, path: str, **kw):
    with httpx.Client(base_url=BASE, timeout=120.0) as c:
        r = getattr(c, method)(path, headers=H, **kw)
    if r.status_code >= 400:
        print(f"FAIL {method.upper()} {path} -> {r.status_code}")
        try:
            print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:4000])
        except Exception:
            print(r.text[:2000])
        raise SystemExit(1)
    ct = r.headers.get("content-type", "")
    if ct.startswith("application/json"):
        return r.json()
    return r.content


def main() -> None:
    ts = int(time.time())
    findings: list[str] = []

    print("=== 0. Format profiles + buraxilis preset ===")
    profiles = req("get", "/api/answer-sheet-presets/format-profiles")
    print(f"format-profiles: {len(profiles)}")
    ids = {p.get("id") for p in profiles}
    if "buraxilis_a3_duplex_viii_x" not in ids:
        findings.append("buraxilis format profile API-də yoxdur")
    ensure = req("post", "/api/answer-sheet-presets/ensure-buraxilis-ref")
    print("ensure-buraxilis-ref:", ensure)
    presets = req("get", "/api/answer-sheet-presets/?scope=global_only")
    bur = next((p for p in presets if (p.get("template_config") or {}).get("sheet_format_profile") == "buraxilis_a3_duplex_viii_x"), None)
    if not bur:
        bur = next((p for p in presets if "Buraxılış CK" in (p.get("name") or "")), None)
    print("buraxilis preset:", bur["id"] if bur else None, bur["name"] if bur else "MISSING")
    if not bur:
        findings.append("Buraxılış A3 preset tapılmadı")
        raise SystemExit(1)

    print("=== 1. Kurs + şagird ===")
    course = req(
        "post",
        "/api/courses/",
        json={"name": f"Audit Kurs {ts}", "description": "full flow", "manager_id": 1, "is_active": True},
    )
    cid = course["id"]
    req("post", f"/api/courses/{cid}/students", json={"student_number": "200001", "full_name": "Audit Şagird"})

    print("=== 2. AKO buraxılış imtahanı ===")
    exam = req(
        "post",
        "/api/exams/",
        json={
            "course_id": cid,
            "title": f"Audit Buraxılış AKO {ts}",
            "description": "e2e",
            "question_count": 81,
            "options_per_question": 5,
            "columns_count": 3,
            "negative_marking": False,
            "is_active": True,
            "content_mode": "answer_key_only",
            "delivery_mode": "in_person",
            "exam_category": "buraxilis",
            "scoring_profile_slug": "buraxilis_9",
            "answer_sheet_preset_id": bur["id"],
            "grading_config": {
                "booklet_config": {"variants": ["A", "B"]},
            },
        },
    )
    eid = exam["id"]
    print(f"exam_id={eid} content_mode={exam.get('content_mode')} preset={exam.get('answer_sheet_preset_id')}")

    print("=== 3. Readiness (açar/kart yox) ===")
    r0 = req("get", f"/api/exams/{eid}/readiness")
    print("ready_for_scan=", r0.get("ready_for_scan"), "missing=", r0.get("missing"))
    if r0.get("ready_for_scan"):
        findings.append("Açar/kart olmadan ready_for_scan True oldu")

    print("=== 4. Cavab açarı (2 variant) ===")
    letters = "ABCDE"
    for var in ("A", "B"):
        keys = [
            {
                "question_number": i,
                "variant": var,
                "correct_answer": letters[(i - 1 + (0 if var == "A" else 1)) % 5],
                "points": 1.0,
            }
            for i in range(1, 82)
        ]
        # açıq/esse: boş açar; grid_in: nümunə kod
        for qn in (26, 45, 46, 55, 56, 78, 79, 80, 81):
            for k in keys:
                if k["question_number"] == qn:
                    k["correct_answer"] = ""
                    k["points"] = 2.0
        for qn in (12, 25, 72, 73, 74, 75, 76, 77):
            for k in keys:
                if k["question_number"] == qn:
                    k["correct_answer"] = "12"
                    k["points"] = 1.0
        req("post", f"/api/exams/{eid}/answer-key", json=keys, params={"variant": var})
    print("A/B açarlar yazıldı")

    r1 = req("get", f"/api/exams/{eid}/readiness")
    print("after keys: ready=", r1.get("ready_for_scan"), "missing=", r1.get("missing"))
    ak_step = next((s for s in r1.get("steps") or [] if s.get("id") == "answer_key"), None)
    print("answer_key step:", ak_step)

    print("=== 5. Stok siyahısı / preset bağlama ===")
    stocks = req("get", "/api/answer-sheet-stocks/?active_only=true")
    print(f"stok sayı: {len(stocks)}")
    compatible = [s for s in stocks if int(s.get("max_question_count") or 0) >= 81]
    print(f"81+ stok: {len(compatible)}")

    # Preset-dən confirm sheet (generate) — AKO üçün tipik yol
    print("=== 6. Cavab kartı generate (preset layout) ===")
    cfg = dict(bur.get("template_config") or {})
    cfg["question_count"] = 81
    try:
        gen = req(
            "post",
            "/api/answer-sheets/generate",
            json={"exam_id": eid, "template_config": cfg, "layout_preset_id": bur["id"]},
        )
        print("generate OK:", {k: gen.get(k) for k in ("sheet_uuid", "pdf_path", "download_url") if k in gen})
    except SystemExit:
        findings.append("Preset layout ilə answer-sheets/generate uğursuz")
        # try attach stock if any
        if compatible:
            sid = compatible[0]["id"]
            upd = req("put", f"/api/exams/{eid}", json={"stock_sheet_id": sid})
            print("fallback stock bind:", upd.get("stock_sheet_id"))
        else:
            print("stok da yoxdur — kart addımı açıq qalır")
            raise

    r2 = req("get", f"/api/exams/{eid}/readiness")
    print("after sheet: ready=", r2.get("ready_for_scan"), "missing=", r2.get("missing"))
    for s in r2.get("steps") or []:
        print(f"  - {s.get('id')}: complete={s.get('complete')} detail={s.get('detail')}")

    print("=== 7. Skan sessiyası açma cəhdi ===")
    if r2.get("ready_for_scan"):
        sess = req("post", "/api/scans/sessions", json={"exam_id": eid, "operator_id": 1})
        print("scan session:", sess.get("id"), sess.get("status"))
    else:
        findings.append(f"Kart sonrası ready_for_scan False: {r2.get('missing')}")
        # expect 422
        with httpx.Client(base_url=BASE, timeout=60.0) as c:
            rr = c.post("/api/scans/sessions", headers=H, json={"exam_id": eid})
        print("scan gate status:", rr.status_code, rr.text[:500])
        if rr.status_code != 422:
            findings.append(f"SCAN_NOT_READY gözlənilirdi, {rr.status_code} gəldi")

    print("=== 8. Dashboard / report ===")
    dash = req("get", f"/api/exams/{eid}/dashboard")
    print("dashboard keys:", sorted(dash.keys())[:20] if isinstance(dash, dict) else type(dash))

    print("\n=== SUMMARY ===")
    print(json.dumps({"course_id": cid, "exam_id": eid, "preset_id": bur["id"], "findings": findings}, ensure_ascii=False, indent=2))
    if findings:
        print("FINDINGS:", len(findings))
        for f in findings:
            print(" -", f)
        sys.exit(2)
    print("UĞURLU — əsas AKO axını keçdi")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
