// Тренажёр школьной группы — математика, физика (apps/api/maths.py): задача без ответа, сверка программой, темы урока, тепловая карта.
export type FigAngle = { at: string; a: string; b: string; label: string; right: boolean };
export type Figure = { points: Record<string, [number, number]>; segments: [string, string][];
  labels: Record<string, string>; angles: FigAngle[]; show_points: boolean; hide: string[] };
export type MathProblem = { id: string; text: string; kind: "number" | "expr" | "choice" | "word" | "tuple";
  choices: string[]; figure: Figure | null; topic: string };
export type TopicCell = { key: string; title: string; attempts: number; right: number; streak: number;
  mastered: boolean; recent: boolean[] };
export type MathTask = { problem: MathProblem; scratch: string; topics: TopicCell[]; need: number; final: boolean;
  explanation: { key: string; title: string; text: string; figures: Record<string, Figure> }[]; status: string;
  subject?: string; tutor?: string };
export type Verdict = "right" | "wrong" | "form" | "unclear";
export type AnswerResult = { status: Verdict; hint: string; streak: number; topic: string; mastered_now: boolean;
  task_done: boolean; problem: MathProblem };
export type Heatmap = { need: number; topics: { key: string; title: string; lesson: number }[];
  students: { id: string; name: string; cells: Record<string, TopicCell> }[]; course?: string;
  courses?: { key: string; subject: string }[] };
// «Мои темы» ученика: по курсам (предметам) группы
export type MyProgress = { courses: { key: string; subject: string; title: string;
  lessons: { n: number; title: string; topics: TopicCell[] }[] }[] };
export type MathAnswer = { at: string; problem_id: string; topic: string; topic_title: string; text: string;
  right_answer: string; raw: string; status: Verdict; counted: boolean; subject?: string };

const GREY = "bg-zinc-200 dark:bg-zinc-700";

// цвет клетки карты: не встречалась — серый, освоена — зелёный, иначе по доле верных среди последних ответов
export function heatColor(cell?: { attempts: number; recent: boolean[]; mastered: boolean }): string {
  if (!cell || cell.attempts === 0) return GREY;
  if (cell.mastered) return "bg-emerald-500";
  const share = cell.recent.length ? cell.recent.filter(Boolean).length / cell.recent.length : 0;
  return share < 0.5 ? "bg-red-400" : share < 0.8 ? "bg-amber-300" : "bg-lime-300";
}

export const needText = (streak: number, need: number, mastered: boolean): string =>
  mastered ? "освоено" : `осталось ${Math.max(0, need - streak)} подряд`;

export function verdictText(status: Verdict, hint: string): string {
  if (status === "right") return "Верно!";
  if (status === "wrong") return "Неверно — разберём ошибку в чате.";
  return hint;
}

export const LETTERS = "АБВГДЕ";
