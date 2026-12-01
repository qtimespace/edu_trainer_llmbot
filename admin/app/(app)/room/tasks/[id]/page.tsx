"use client";
import Link from "next/link";
import { use, useState } from "react";
import { MathTrainer } from "@/components/MathTrainer";
import { TaskChat } from "@/components/TaskChat";
import { Terminal } from "@/components/Terminal";
import { Badge, Button, ErrorBox, Loading } from "@/components/ui";
import { api, isUuid } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Office } from "@/lib/rooms";
import { statusLabel, type StudentTask } from "@/lib/tasks";

export default function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const raw = use(params).id;
  // id из адреса — только UUID: иначе «../» в ссылке увёл бы POST (с CSRF-токеном) на другой адрес API
  const id = isUuid(raw) ? raw : "00000000-0000-0000-0000-000000000000";
  const task = useApi<StudentTask>(`/me/tasks/${id}`);
  const office = useApi<Office>("/office");
  const [generation, setGeneration] = useState(0);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  if (!task.data) return <><ErrorBox error={task.error} /><Loading /></>;
  const agentName = office.data?.rooms[0]?.agents.find((a) => a.key === task.data!.agent_key)?.name
    ?? ({ math: "Математик", phys: "Физик" } as Record<string, string>)[task.data.agent_key] ?? "Агент";
  if (office.data?.subject === "math" || ["math", "phys"].includes(task.data.agent_key)) return (
    <>
      <div className="mb-3">
        <Link href="/room" className="text-xs text-indigo-600 hover:underline">← к заданиям</Link>
        <h1 className="text-xl font-semibold">{task.data.title} <Badge>{statusLabel(task.data.status)}</Badge></h1>
        <p className="mt-1 max-w-3xl whitespace-pre-wrap text-zinc-600 dark:text-zinc-400">{task.data.statement}</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <MathTrainer taskId={id} onChange={() => task.reload()} />
        <TaskChat taskId={id} agentName={agentName} thinking="разбирает твоё решение…" onStatus={() => task.reload()} />
      </div>
    </>
  );
  const reset = async () => {
    if (!confirm("Пересоздать твой сервер? Зависшие программы остановятся, система станет как новая. "
      + "Твои файлы и папки в /home/student останутся.")) return;
    setResetting(true);
    try {
      await api("/me/sandbox/reset", { method: "POST" });
      setGeneration((n) => n + 1);
      setError(null);
    } catch (e) {
      setError(e as Error);
    } finally {
      setResetting(false);
    }
  };
  return (
    <>
      <div className="mb-3 flex items-start justify-between gap-4">
        <div>
          <Link href="/room" className="text-xs text-indigo-600 hover:underline">← к заданиям</Link>
          <h1 className="text-xl font-semibold">{task.data.title} <Badge>{statusLabel(task.data.status)}</Badge></h1>
          <p className="mt-1 max-w-3xl whitespace-pre-wrap">{task.data.statement}</p>
        </div>
        <Button variant="secondary" disabled={resetting} onClick={reset}>
          {resetting ? "Пересоздаю…" : "Пересоздать мой сервер"}</Button>
      </div>
      <ErrorBox error={error} />
      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <Terminal generation={generation} />
        <TaskChat taskId={id} agentName={agentName} onStatus={() => task.reload()} />
      </div>
    </>
  );
}
