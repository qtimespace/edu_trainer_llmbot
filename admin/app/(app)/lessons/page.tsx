"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Loading, PageTitle, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { type CourseInfo, type Lesson, lessonSections } from "@/lib/lessons";

export default function LessonsPage() {
  const router = useRouter();
  const { data, error, reload } = useApi<Lesson[]>("/lessons");
  const groupApi = useApi<{ group: { name: string; subject?: string } | null }>("/group");
  const group = groupApi.data?.group;
  const math = group?.subject === "math";
  const courses = useApi<CourseInfo[]>("/lessons/courses");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [err, setErr] = useState<Error | null>(null);
  if (!data) return <><ErrorBox error={error} /><Loading /></>;
  return (
    <>
      <PageTitle actions={<a href="#new"><Button variant="secondary">+ Новый урок</Button></a>}>Уроки{group ? ` · группа «${group.name}»` : ""}</PageTitle>
      <ErrorBox error={err} />
      {data.length === 0 && !math && <Card className="mb-4"><Empty>Уроков пока нет</Empty></Card>}
      {lessonSections(data, math ? courses.data ?? [] : []).map((s) => (
        <Card key={s.key} className="mb-4" title={s.subject}>
          {s.course && <div className="mb-2 flex flex-wrap items-center gap-2 text-sm text-zinc-600 dark:text-zinc-400">
            <span>«{s.course.title}»: {s.course.lessons} уроков с объяснениями и задачами. Уроки с пометкой
              «проверить» написал методист — просмотрите их перед одобрением.</span>
            {s.lessons.length < s.course.lessons && <Button variant="secondary" onClick={() => api<{ added: number }>(
              "/lessons/load-course", { method: "POST", body: { course: s.key } })
              .then(() => { setErr(null); reload(); }, setErr)}>Загрузить программу</Button>}
          </div>}
          <ol className="space-y-1">
            {s.lessons.map((l) => <li key={l.id}><Link className="text-indigo-600 hover:underline" href={`/lessons/${l.id}`}>
              {l.course ? "" : `${l.position}. `}{l.title}</Link>{" "}
              {l.prep_status === "running" && <Badge tone="blue">готовятся задания</Badge>}
              {l.prep_status === "failed" && <Badge tone="red">ошибка подготовки</Badge>}
              {l.review && <Badge tone="yellow">проверить</Badge>}</li>)}
          </ol>
        </Card>))}
      <Card title="Новый урок" id="new">
        <ErrorBox error={err} />
        <Field label="Тема"><Input value={title} onChange={(e) => setTitle(e.target.value)}
          placeholder="Bash: подключение и файлы" /></Field>
        <Field label="Описание урока" hint="Что ученики должны уметь после урока: команды, понятия, примеры заданий.
          По этому описанию методист подготовит задания под каждого ученика.">
          <Textarea rows={8} className="font-sans text-sm" value={description}
            onChange={(e) => setDescription(e.target.value)} /></Field>
        <Button disabled={!title} onClick={() => api<Lesson>("/lessons", { method: "POST", body: { title, description } })
          .then((l) => router.push(`/lessons/${l.id}`), setErr)}>Создать урок</Button>
      </Card>
    </>
  );
}
