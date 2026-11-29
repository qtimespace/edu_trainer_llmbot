"use client";
import { useState } from "react";
import { RoomsOffice } from "@/components/office/RoomsOffice";
import { TaskBoard } from "@/components/TaskBoard";
import { MyTopics } from "@/components/MyTopics";
import { Card, Empty, ErrorBox, Loading, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import type { Board } from "@/lib/board";
import { useApi } from "@/lib/hooks";
import type { Office } from "@/lib/rooms";

export default function RoomPage() {
  const office = useApi<Office>("/office", { pollMs: 2000 });
  const board = useApi<Board>("/me/board", { pollMs: 3000 });
  const math = office.data?.subject === "math";
  const site = useApi<{ url: string | null }>(office.data && !math ? "/me/site" : null);
  const [error, setError] = useState<Error | null>(null);
  if (!board.data) return <><ErrorBox error={board.error} /><Loading /></>;
  return (
    <>
      <PageTitle>Моя комната</PageTitle>
      <ErrorBox error={error} />
      {site.data?.url && <p className="mb-3 text-sm">Твой сайт в интернете:{" "}
        <a href={site.data.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
          {site.data.url}</a> — можно отправить родителям и друзьям.</p>}
      <Card title="Мои задания" className="mb-4">
        {board.data.tasks.length === 0 ? <Empty>Заданий пока нет — подожди преподавателя</Empty> : <>
          <p className="mb-2 text-xs text-zinc-500">{math ? "Открой задание урока и решай задачи. В «Готово» карточка "
            + "попадёт сама, когда освоишь все темы урока (10 верных ответов подряд по каждой)."
            : "Перетащи карточку на следующий этап — задание подхватит агент этого этапа. В «Готово» карточка попадёт, "
            + "только когда пройдут все проверки."}</p>
          <TaskBoard board={board.data} hrefFor={(t) => `/room/tasks/${t.id}`} onMove={(t, stage) =>
            api(`/me/tasks/${t.id}/move`, { method: "POST", body: { stage } }).then(() => setError(null), setError)
              .finally(board.reload)} />
        </>}
      </Card>
      {math && <MyTopics />}
      {office.data && <RoomsOffice office={office.data} />}
    </>
  );
}
