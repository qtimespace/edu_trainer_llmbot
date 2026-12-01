// Группы: в каждой 2–5 мест, ученики по местам; у ученика свой дом на сервере (home_slot) по всем группам.
export type Student = { account_id: string; login: string; name: string; seat: number; note: string;
  budget_usd: number; lesson_password: string; group_id?: string; home_slot?: number | null };
export type Group = { id: string; name: string; size: number; subject?: "it" | "math"; course?: string | null };
export const SUBJECTS = [{ key: "it", label: "Программирование и Linux" }, { key: "math", label: "Школьные предметы: математика и физика" }] as const;

export const sizeOptions = () => [2, 3, 4, 5];

export function seatsView<T extends { seat: number }>(size: number, students: T[]): { seat: number; student: T | null }[] {
  return Array.from({ length: size }, (_, i) => ({ seat: i + 1, student: students.find((s) => s.seat === i + 1) ?? null }));
}

// Переключатель групп: все группы по порядку создания, активная отмечена.
export function groupChoices(groups: Group[], activeId: string): { id: string; label: string; active: boolean }[] {
  return groups.map((g) => ({ id: g.id, label: g.name, active: g.id === activeId }));
}
