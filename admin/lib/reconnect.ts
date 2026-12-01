// Терминал переподключается сам после обрыва (сеть, выкладка API): сессия tmux в песочнице возвращает ученика туда же.
// Не переподключаемся, когда оболочка завершилась (4000 — exit на входе или сессию забрала другая вкладка) и когда
// доступа нет (4401, 4403). Паузы 1, 2, 4, 8, 10… с — около двух минут, дальше кнопка «Переподключиться».
export const MAX_TRIES = 15;
const FINAL = new Set([4000, 4401, 4403]);

export function reconnectDelay(code: number, tries: number): number | null {
  if (FINAL.has(code) || tries >= MAX_TRIES) return null;
  return Math.min(1000 * 2 ** tries, 10000);
}
