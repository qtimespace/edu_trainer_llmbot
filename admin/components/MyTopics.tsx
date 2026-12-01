"use client";
import { useState } from "react";
import { Button, Card, Empty } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { heatColor, type MyProgress, needText } from "@/lib/maths";

// Свои темы по урокам — по предметам группы (математика, физика): цвет освоения и сколько верных подряд осталось.
export function MyTopics({ need = 10 }: { need?: number }) {
  const { data } = useApi<MyProgress>("/me/math/progress", { pollMs: 10000 });
  const [pick, setPick] = useState<string | null>(null);
  if (!data || data.courses.length === 0) return null;
  const course = data.courses.find((c) => c.key === pick) ?? data.courses[0];
  return (
    <Card title="Мои темы" className="mb-4" actions={data.courses.length > 1 && <div className="flex gap-1">
      {data.courses.map((c) => <Button key={c.key} variant={c.key === course.key ? "primary" : "ghost"}
        onClick={() => setPick(c.key)}>{c.subject}</Button>)}</div>}>
      {course.lessons.length === 0 ? <Empty>Темы появятся, когда преподаватель откроет урок</Empty> : (
        <div className="space-y-3">{course.lessons.map((l) => (
          <div key={l.n}><div className="mb-1 text-sm font-medium">Урок {l.n}. {l.title}</div>
            <div className="flex flex-wrap gap-2">{l.topics.map((t) => (
              <div key={t.key} className="flex items-center gap-2 rounded border border-zinc-200 px-2 py-1 text-xs dark:border-zinc-800">
                <span className={`inline-block h-3 w-3 rounded-sm ${heatColor(t)}`} />{t.title}
                <span className="text-zinc-500">{needText(t.streak, need, t.mastered)}</span></div>))}</div>
          </div>))}</div>)}
    </Card>
  );
}
