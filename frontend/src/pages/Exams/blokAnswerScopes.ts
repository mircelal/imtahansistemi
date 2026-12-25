export const BLOK_ANSWER_SCOPES = [
  { id: "I-RK", label: "I · RK" },
  { id: "I-RI", label: "I · Rİ" },
  { id: "II", label: "II" },
  { id: "III-DT", label: "III · DT" },
  { id: "III-TC", label: "III · TC" },
  { id: "III-DT+TC", label: "III · DT+TC" },
  { id: "IV", label: "IV" },
] as const;

export type BlokAnswerScope = (typeof BLOK_ANSWER_SCOPES)[number]["id"];
