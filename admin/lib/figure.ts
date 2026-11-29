// Геометрия чертежа: точки курса (ось y вверх) → рамка SVG, дуга угла, метки [[figure:…]] в объяснении.
export type Pt = [number, number];

export function fitBox(points: Record<string, Pt>, width: number, margin: number) {
  const all = Object.values(points);
  const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const spanX = Math.max(maxX - minX, 1e-6), spanY = Math.max(maxY - minY, 1e-6);
  const scale = (width - 2 * margin) / Math.max(spanX, spanY * 1.2);
  const height = spanY * scale + 2 * margin;
  return {
    width, height, scale,
    map: ([x, y]: Pt): Pt => [margin + (x - minX) * scale, margin + (maxY - y) * scale],
  };
}

// дуга угла с вершиной at между лучами на a и b (экранные координаты): всегда меньшая из двух
export function angleArc(at: Pt, a: Pt, b: Pt, r: number): { path: string; mid: Pt; sweep: number } {
  const t1 = Math.atan2(a[1] - at[1], a[0] - at[0]);
  let t2 = Math.atan2(b[1] - at[1], b[0] - at[0]);
  let d = t2 - t1;
  while (d <= -Math.PI) d += 2 * Math.PI;
  while (d > Math.PI) d -= 2 * Math.PI;
  t2 = t1 + d;
  const p1: Pt = [at[0] + r * Math.cos(t1), at[1] + r * Math.sin(t1)];
  const p2: Pt = [at[0] + r * Math.cos(t2), at[1] + r * Math.sin(t2)];
  const tm = t1 + d / 2;
  const path = `M ${p1[0].toFixed(1)} ${p1[1].toFixed(1)} A ${r} ${r} 0 0 ${d > 0 ? 1 : 0} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
  return { path, mid: [at[0] + (r + 12) * Math.cos(tm), at[1] + (r + 12) * Math.sin(tm)], sweep: Math.abs(d) };
}

export function splitFigureMarkers(text: string): (string | { figure: string })[] {
  const out: (string | { figure: string })[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[\[figure:([\w-]+)\]\]/g)) {
    if (m.index! > last) out.push(text.slice(last, m.index));
    out.push({ figure: m[1] });
    last = m.index! + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
