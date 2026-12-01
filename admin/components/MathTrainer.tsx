"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Figure, MathText } from "@/components/Figure";
import { Badge, Button, Card, ErrorBox, Input, Loading, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { type AnswerResult, heatColor, LETTERS, type MathTask, needText, verdictText } from "@/lib/maths";

// Экран задания школьной группы (математика, физика): темы урока с освоением, объяснение, задача, ответ (сверяет программа), черновик.
export function MathTrainer({ taskId, onChange }: { taskId: string; onChange?: () => void }) {
  const { data, error, reload, setData } = useApi<MathTask>(`/me/tasks/${taskId}/math`);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<AnswerResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<Error | null>(null);
  const [scratch, setScratch] = useState<string | null>(null);
  const [showTheory, setShowTheory] = useState<boolean | null>(null);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => { if (data && scratch === null) setScratch(data.scratch); }, [data, scratch]);
  useEffect(() => { // объяснение открыто, пока ученик ещё не отвечал по уроку
    if (data && showTheory === null) setShowTheory(data.topics.every((t) => t.attempts === 0) && !data.final);
  }, [data, showTheory]);

  if (!data) return <><ErrorBox error={error} /><Loading /></>;
  const p = data.problem;
  const tutor = data.tutor ?? "Наставник";

  const send = async (value: string) => {
    if (!value.trim()) return;
    setBusy(true);
    try {
      const r = await api<AnswerResult>(`/me/tasks/${taskId}/math/answer`,
        { method: "POST", body: { answer: value.trim(), problem_id: p.id } });
      setResult(r);
      setErr(null);
      if (r.status === "right") { setAnswer(""); setScratch(""); }
      reload();
      onChange?.();
    } catch (e) {
      setErr(e as Error);
    } finally {
      setBusy(false);
    }
  };
  const next = async () => {
    try {
      const r = await api<{ problem: MathTask["problem"] }>(`/me/tasks/${taskId}/math/next`, { method: "POST" });
      setData({ ...data, problem: r.problem });
      setResult(null); setAnswer(""); setScratch("");
    } catch (e) { setErr(e as Error); }
  };
  const onScratch = (v: string) => {
    setScratch(v);
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      api(`/me/tasks/${taskId}/math/scratch`, { method: "PUT", body: { text: v } }).catch(() => undefined);
    }, 800);
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(answer); };
  const tone = result?.status === "right" ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
    : result?.status === "wrong" ? "bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200"
      : "bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2" aria-label="Темы урока">
        {data.topics.map((t) => (
          <div key={t.key} className="flex items-center gap-2 rounded-md border border-zinc-200 px-2 py-1 text-xs dark:border-zinc-800">
            <span className={`inline-block h-3 w-3 rounded-sm ${heatColor(t)}`} />
            <span className="font-medium">{t.title}</span>
            <span className="text-zinc-500">{needText(t.streak, data.need, t.mastered)}</span>
          </div>
        ))}
        {data.final && <Badge tone="blue">Итоговое повторение: 20 верных подряд по всем темам</Badge>}
      </div>

      {data.explanation.length > 0 && (
        <Card title="Объяснение" actions={<Button variant="ghost" onClick={() => setShowTheory(!showTheory)}>
          {showTheory ? "Свернуть" : "Показать"}</Button>}>
          {showTheory && <div className="space-y-5">{data.explanation.map((e) => (
            <div key={e.key}><h3 className="mb-1 font-semibold">{e.title}</h3><MathText text={e.text} figures={e.figures} /></div>
          ))}</div>}
        </Card>
      )}

      <Card title="Задача">
        <p className="mb-3 whitespace-pre-wrap text-lg">{p.text}</p>
        {p.figure && <div className="mb-3"><Figure figure={p.figure} /></div>}
        {result && <div role="status" className={`mb-3 rounded p-2 ${tone}`}>
          {verdictText(result.status, result.hint)}
          {result.mastered_now && " Тема освоена! 🎉"}
          {result.task_done && " Все темы урока освоены — задание готово! 🎉"}
        </div>}
        <ErrorBox error={err} />
        {p.kind === "choice" ? (
          <div className="flex flex-wrap gap-2">
            {p.choices.map((c, i) => <Button key={i} variant="secondary" disabled={busy} onClick={() => send(LETTERS[i])}>
              {LETTERS[i]}) {c}</Button>)}
          </div>
        ) : (
          <form onSubmit={submit} className="flex flex-wrap gap-2">
            <Input className="max-w-xs text-lg" value={answer} onChange={(e) => setAnswer(e.target.value)} autoFocus
              placeholder={p.kind === "tuple" ? "(2; −3)" : p.kind === "expr" ? "3a − 12" : p.kind === "word" ? "слово" : "число"} />
            <Button type="submit" disabled={busy || !answer.trim()}>Ответить</Button>
          </form>
        )}
        {result?.status === "wrong" && <Button variant="secondary" className="mt-3" onClick={next}>Следующая задача</Button>}
        <p className="mt-2 text-xs text-zinc-500">Дроби — через «/» (5/6), десятичные — через запятую (2,5), степень — через «^» (a^2).
          {data.subject === "Физика" && " Ответ — числом в единицах из задачи: 12 или 12 м/с."}
          {` Ошибся — ${tutor} в чате объяснит, где ошибка; можно ответить на ту же задачу ещё раз.`}</p>
      </Card>

      <Card title="Черновик">
        <Textarea rows={4} className="font-sans text-sm" value={scratch ?? ""} onChange={(e) => onScratch(e.target.value)}
          placeholder={`Здесь можно рассуждать и считать — это не проверяется. ${tutor} видит черновик, когда помогает.`} />
      </Card>
    </div>
  );
}
