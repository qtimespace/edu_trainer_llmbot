"use client";
import { useState } from "react";
import { Button, Card, Empty, ErrorBox, Loading, Table } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { type Heatmap as HeatmapData, heatColor, type MathAnswer, needText, type TopicCell } from "@/lib/maths";

const cellTitle = (title: string, c: TopicCell | undefined, need: number) =>
  c ? `${title}: верно ${c.right} из ${c.attempts}, серия ${c.streak} — ${needText(c.streak, need, c.mastered)}` : `${title}: не встречалась`;

// Тепловая карта школьной группы: ученики × темы курса (столбцы сгруппированы по урокам), предмет — переключателем.
export function GroupHeatmap() {
  const [course, setCourse] = useState<string | null>(null);
  const { data, error } = useApi<HeatmapData>(`/group/math/heatmap${course ? `?course=${course}` : ""}`, { pollMs: 10000 });
  if (!data) return <><ErrorBox error={error} /><Loading /></>;
  const lessons = [...new Set(data.topics.map((t) => t.lesson))];
  const courses = data.courses ?? [];
  return (
    <Card title="Тепловая карта по темам" className="mt-4" actions={courses.length > 1 && <div className="flex gap-1">
      {courses.map((c) => <Button key={c.key} variant={c.key === data.course ? "primary" : "ghost"}
        onClick={() => setCourse(c.key)}>{c.subject}</Button>)}</div>}>
      <p className="mb-2 text-xs text-zinc-500">Серый — тема не встречалась, красный → зелёный — доля верных в последних
        ответах, ярко-зелёный — освоена ({data.need} верных подряд). Наведите на клетку — подробности.</p>
      <div className="overflow-x-auto">
        <table className="border-collapse text-xs">
          <thead><tr><th />{lessons.map((n) => <th key={n} className="px-1 text-center font-medium text-zinc-500"
            colSpan={data.topics.filter((t) => t.lesson === n).length}>Урок {n}</th>)}</tr></thead>
          <tbody>{data.students.map((s) => (
            <tr key={s.id}><td className="whitespace-nowrap pr-2 font-medium">{s.name}</td>
              {data.topics.map((t) => <td key={t.key} className="p-0.5">
                <div title={cellTitle(t.title, s.cells[t.key], data.need)}
                  className={`h-5 w-5 rounded-sm ${heatColor(s.cells[t.key])}`} /></td>)}
            </tr>))}</tbody>
        </table>
      </div>
    </Card>
  );
}

// Лента ответов ученика (преподавателю — с правильными ответами).
export function MathAnswers({ studentId }: { studentId: string }) {
  const { data, error } = useApi<MathAnswer[]>(`/group/students/${studentId}/math/answers?limit=200`, { pollMs: 5000 });
  if (!data) return <><ErrorBox error={error} /><Loading /></>;
  if (data.length === 0) return <Empty>Ответов пока нет</Empty>;
  const mark = { right: "✓", wrong: "✗", form: "≈", unclear: "?" } as const;
  return (
    <Card>
      <Table head={["Когда", "Тема", "Задача", "Ответ ученика", "Правильный", ""]}>
        {data.map((a, i) => (
          <tr key={i} className={a.counted ? "" : "text-zinc-400"}>
            <td className="whitespace-nowrap text-xs">{new Date(a.at).toLocaleString("ru")}</td>
            <td className="text-xs">{a.topic_title}</td>
            <td className="max-w-md text-sm">{a.text}</td>
            <td><code>{a.raw}</code></td>
            <td><code>{a.right_answer}</code></td>
            <td title={a.counted ? "учтён в серии" : "повторная попытка или не разобран — не учтён"}
              className={a.status === "right" ? "text-emerald-600" : a.status === "wrong" ? "text-red-600" : "text-amber-600"}>
              {mark[a.status]}</td>
          </tr>
        ))}
      </Table>
    </Card>
  );
}
