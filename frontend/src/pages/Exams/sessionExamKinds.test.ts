import { describe, expect, it } from "vitest";
import type { Exam } from "../../api/exams";
import {
  SESSION_EXAM_KIND_LABEL,
  groupChildrenByKind,
  kindForExam,
  kindIsStructured,
  nextSessionExamInOrder,
} from "./sessionExamKinds";

function exam(partial: Partial<Exam> & Pick<Exam, "title">): Exam {
  return {
    id: 1,
    course_id: null,
    description: null,
    question_count: 30,
    options_per_question: 5,
    columns_count: 4,
    negative_marking: false,
    negative_ratio: 0,
    grading_config: {},
    grading_policy: {},
    scheduled_at: null,
    seat_quota: null,
    created_at: "2026-01-01T00:00:00Z",
    is_active: true,
    grade_level: 9,
    exam_category: "buraxilis",
    ...partial,
  } as Exam;
}

describe("sessionExamKinds serbest_1..4", () => {
  it.each([
    ["Sərbəst-1", "serbest_1", "Sərbəst-1"],
    ["Sərbəst 2", "serbest_2", "Sərbəst-2"],
    ["Sərbəst-3", "serbest_3", "Sərbəst-3"],
    ["Sərbəst 4", "serbest_4", "Sərbəst-4"],
  ] as const)("maps %s to %s", (title, kind, label) => {
    expect(kindForExam(exam({ title }))).toBe(kind);
    expect(kindIsStructured(kind)).toBe(false);
    expect(SESSION_EXAM_KIND_LABEL[kind]).toBe(label);
  });

  it("groups serbest children in kind order", () => {
    const children = [
      exam({ id: 4, title: "Sərbəst-4", grade_level: 8 }),
      exam({ id: 1, title: "Sərbəst-1", grade_level: 7 }),
      exam({ id: 3, title: "Sərbəst-3", grade_level: 6 }),
      exam({ id: 2, title: "Sərbəst 2", grade_level: 5 }),
    ];
    const grouped = groupChildrenByKind(children);
    expect(grouped.map((g) => g.kind)).toEqual([
      "serbest_1",
      "serbest_2",
      "serbest_3",
      "serbest_4",
    ]);
    expect(grouped.every((g) => g.items.length === 1)).toBe(true);
  });

  it("advances across sectors and then across exam kinds in order", () => {
    const children = [
      exam({ id: 10, title: "9-buraxılış Az", grade_level: 9, language_section: "az" }),
      exam({ id: 11, title: "9-buraxılış Rus", grade_level: 9, language_section: "rus" }),
      exam({ id: 20, title: "10-buraxılış Az", grade_level: 10, language_section: "az" }),
      exam({ id: 21, title: "10-buraxılış Rus", grade_level: 10, language_section: "rus" }),
      exam({ id: 30, title: "Sərbəst-1", grade_level: 7, exam_category: "serbest" }),
    ];

    const step1 = nextSessionExamInOrder(children, 10);
    expect(step1?.exam.id).toBe(11);
    expect(step1?.nextLabel).toBe("9-Rus");

    const step2 = nextSessionExamInOrder(children, 11);
    expect(step2?.exam.id).toBe(20);
    expect(step2?.nextLabel).toBe("10-11 buraxılış · 10-Az");

    const step3 = nextSessionExamInOrder(children, 20);
    expect(step3?.exam.id).toBe(21);
    expect(step3?.nextLabel).toBe("10-Rus");

    const step4 = nextSessionExamInOrder(children, 21);
    expect(step4?.exam.id).toBe(30);
    expect(step4?.nextLabel).toBe("Sərbəst-1");

    expect(nextSessionExamInOrder(children, 30)).toBeNull();
  });
});
