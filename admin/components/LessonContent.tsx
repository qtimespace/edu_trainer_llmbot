"use client";
import { useState } from "react";
import { Figure, MathText } from "@/components/Figure";
import { Badge, Button, Card, ErrorBox, Loading } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { type Figure as Fig, LETTERS } from "@/lib/maths";

type ContentProblem = { id: string; text: string; answer: string; choices: string[]; kind: string; source: string;
  figure: Fig | null };
type ContentTopic = { key: string; title: string; grade: number; explanation: string; figures: Record<string, Fig>;
  prereqs: string[]; count: number; problems: ContentProblem[] };
type Content = { n: number; title: string; goal: string; review: boolean; final: boolean; topics: ContentTopic[] };

const SHOWN = 8;

function Topic({ t }: { t: ContentTopic }) {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const problems = all ? t.problems : t.problems.slice(0, SHOWN);
  return (
    <div className="border-t border-zinc-200 py-3 first:border-t-0 dark:border-zinc-800">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{t.title}</h3>
        <Badge>{t.grade} класс</Badge><Badge tone="blue">задач: {t.count}</Badge>
        {t.prereqs.length > 0 && <span className="text-xs text-zinc-500">опирается на: {t.prereqs.join(", ")}</span>}
        <Button variant="ghost" className="ml-auto" onClick={() => setOpen(!open)}>{open ? "Свернуть" : "Открыть"}</Button>
      </div>
      {open && <div className="mt-2 grid gap-4 lg:grid-cols-2">
        <div><div className="mb-1 text-xs font-medium text-zinc-500">Объяснение (его видит ученик)</div>
          <MathText text={t.explanation} figures={t.figures} /></div>
        <div><div className="mb-1 text-xs font-medium text-zinc-500">Задачи — ответы видите только вы</div>
          <ol className="space-y-2 text-sm">{problems.map((p) => (
            <li key={p.id} className="rounded bg-zinc-50 p-2 dark:bg-zinc-800/50">
              <div className="whitespace-pre-wrap">{p.text}</div>
              {p.choices.length > 0 && <div className="text-xs text-zinc-500">
                {p.choices.map((c, i) => `${LETTERS[i]}) ${c}`).join("   ")}</div>}
              {p.figure && <Figure figure={p.figure} width={220} />}
              <div className="text-xs">Ответ: <b>{p.answer}</b>{p.source === "file" && <span className="text-zinc-500"> · из вашего файла</span>}</div>
            </li>))}</ol>
          {t.problems.length > SHOWN && <Button variant="ghost" onClick={() => setAll(!all)}>
            {all ? "Показать меньше" : `Показать все ${t.problems.length}`}</Button>}
        </div>
      </div>}
    </div>
  );
}

// Содержание урока курса (группа math): темы, объяснения, банк задач с ответами — для преподавателя.
export function LessonContent({ lessonId }: { lessonId: string }) {
  const { data, error } = useApi<Content>(`/lessons/${lessonId}/course`);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <Card className="mb-4" title={<>Содержание урока {data.review && <Badge tone="yellow">написал методист — проверить</Badge>}</>}>
      {data.goal && <p className="mb-2 text-sm"><b>Цель:</b> {data.goal}</p>}
      {data.final ? <p className="text-sm text-zinc-600 dark:text-zinc-400">Итоговое повторение: задачи по всем темам
        уроков 1–11 вперемешку, чаще — слабые темы ученика. Урок пройден после 20 верных ответов подряд.</p>
        : <>
          <p className="mb-2 text-xs text-zinc-500">Ученик проходит урок в тренажёре: читает объяснение, решает задачи вперемешку
            с темами прошлых уроков; тема освоена после 10 верных ответов подряд, задание закрывается само.</p>
          {data.topics.map((t) => <Topic key={t.key} t={t} />)}
        </>}
    </Card>
  );
}
