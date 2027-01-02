import { api } from "./client";

export type AnswerEditQuestion = {
  question_number: number;
  kind: "open" | "closed";
  correct_answer: string;
  accepted_answers: string[];
  points: number;
};

export type AnswerEditStudent = {
  student_id: number;
  student_name: string;
  student_number: string | null;
  result_id: number;
  score: number | null;
  marks: Record<string, string>;
  grades: Record<string, number>;
  ai_suggested: Record<string, number>;
};

export type AnswerEditBoard = {
  exam: { id: number; title: string; course_id: number | null } | null;
  role?: string;
  students: AnswerEditStudent[];
  questions: AnswerEditQuestion[];
};

export async function getAnswerEditBoard() {
  const { data } = await api.get<AnswerEditBoard>("/api/answer-edits/latest");
  return data;
}

export async function applyAnswerEdit(body: {
  exam_id: number;
  mode: "individual" | "general";
  kind: "mark" | "key" | "grade";
  question_number: number;
  student_id?: number;
  value?: string;
  extra_answers?: string[];
  points?: number;
}) {
  const { data } = await api.post<AnswerEditBoard>("/api/answer-edits/apply", body);
  return data;
}
