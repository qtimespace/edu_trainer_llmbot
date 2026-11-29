"use client";
import { Card, Empty } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { heatColor, needText, type TopicCell } from "@/lib/maths";

type Progress = { lessons: { n: number; title: string; topics: TopicCell[] }[] };

// Свои темы по урокам: цвет освоения и сколько верных подряд осталось (ученик группы math).
export function MyTopics({ need = 10 }: { need?: number }) {
  const { data } = useApi<Progress>("/me/math/progress", { pollMs: 10000 });
  if (!data) return null;
  return (
    <Card title="Мои темы" className="mb-4">
      {data.lessons.length === 0 ? <Empty>Темы появятся, когда преподаватель откроет урок</Empty> : (
        <div className="space-y-3">{data.lessons.map((l) => (
          <div key={l.n}><div className="mb-1 text-sm font-medium">Урок {l.n}. {l.title}</div>
            <div className="flex flex-wrap gap-2">{l.topics.map((t) => (
              <div key={t.key} className="flex items-center gap-2 rounded border border-zinc-200 px-2 py-1 text-xs dark:border-zinc-800">
                <span className={`inline-block h-3 w-3 rounded-sm ${heatColor(t)}`} />{t.title}
                <span className="text-zinc-500">{needText(t.streak, need, t.mastered)}</span></div>))}</div>
          </div>))}</div>)}
    </Card>
  );
}
