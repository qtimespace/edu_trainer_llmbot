"use client";
import { angleArc, fitBox, type Pt, splitFigureMarkers } from "@/lib/figure";
import type { Figure as Fig } from "@/lib/maths";

// Чертёж из курса: отрезки, имена точек, подписи длин у середины отрезка, дуги углов с подписью, прямой угол — квадратик.
export function Figure({ figure, width = 320 }: { figure: Fig; width?: number }) {
  const fit = fitBox(figure.points, width, 28);
  const P = (name: string): Pt => fit.map(figure.points[name]);
  const center: Pt = (() => {
    const all = Object.keys(figure.points).map(P);
    return [all.reduce((s, p) => s + p[0], 0) / all.length, all.reduce((s, p) => s + p[1], 0) / all.length];
  })();
  const hidden = new Set(figure.hide ?? []);
  return (
    <svg viewBox={`0 0 ${fit.width} ${fit.height}`} width={fit.width} height={fit.height} role="img"
      aria-label="чертёж" className="max-w-full text-zinc-800 dark:text-zinc-100">
      {figure.segments.map(([a, b], i) => {
        const [x1, y1] = P(a), [x2, y2] = P(b);
        return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="currentColor" strokeWidth={2} strokeLinecap="round" />;
      })}
      {figure.angles.map((ang, i) => {
        const at = P(ang.at), a = P(ang.a), b = P(ang.b);
        if (ang.right) {
          const u = (p: Pt): Pt => { const dx = p[0] - at[0], dy = p[1] - at[1], l = Math.hypot(dx, dy) || 1; return [dx / l * 12, dy / l * 12]; };
          const ua = u(a), ub = u(b);
          const d = `M ${at[0] + ua[0]} ${at[1] + ua[1]} L ${at[0] + ua[0] + ub[0]} ${at[1] + ua[1] + ub[1]} L ${at[0] + ub[0]} ${at[1] + ub[1]}`;
          return <g key={i}><path d={d} fill="none" stroke="#6366f1" strokeWidth={1.5} />
            {ang.label && <text x={at[0] + ua[0] + ub[0] + 6} y={at[1] + ua[1] + ub[1] + 6} fontSize={13} fill="#4f46e5">{ang.label}</text>}</g>;
        }
        const arc = angleArc(at, a, b, 20);
        return <g key={i}><path d={arc.path} fill="none" stroke="#6366f1" strokeWidth={1.5} />
          {ang.label && <text x={arc.mid[0]} y={arc.mid[1]} fontSize={13} textAnchor="middle" dominantBaseline="middle"
            fill="#4f46e5">{ang.label}</text>}</g>;
      })}
      {Object.entries(figure.labels ?? {}).map(([seg, label]) => {
        const a = P(seg[0]), b = P(seg[1]);
        const mid: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        const away: Pt = [mid[0] - center[0], mid[1] - center[1]];
        const l = Math.hypot(...away) || 1;
        return <text key={seg} x={mid[0] + away[0] / l * 14} y={mid[1] + away[1] / l * 14} fontSize={13}
          textAnchor="middle" dominantBaseline="middle" fill="currentColor">{label}</text>;
      })}
      {figure.show_points !== false && Object.keys(figure.points).filter((n) => !hidden.has(n)).map((name) => {
        const p = P(name);
        const away: Pt = [p[0] - center[0], p[1] - center[1]];
        const l = Math.hypot(...away) || 1;
        return <g key={name}><circle cx={p[0]} cy={p[1]} r={2.5} fill="currentColor" />
          <text x={p[0] + away[0] / l * 12} y={p[1] + away[1] / l * 12} fontSize={13} fontWeight={600}
            textAnchor="middle" dominantBaseline="middle" fill="currentColor">{name}</text></g>;
      })}
    </svg>
  );
}

// Текст объяснения: блоки ```text …``` — моноширинно, метки [[figure:…]] — чертежи темы.
export function MathText({ text, figures = {} }: { text: string; figures?: Record<string, Fig> }) {
  const parts = text.split(/```(?:text)?\n?([\s\S]*?)```/g);
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {parts.map((part, i) => i % 2 === 1
        ? <pre key={i} className="overflow-x-auto rounded bg-zinc-100 p-2 text-xs dark:bg-zinc-800">{part}</pre>
        : splitFigureMarkers(part).map((piece, j) => typeof piece === "string"
          ? <p key={`${i}-${j}`} className="whitespace-pre-wrap">{piece.replace(/^\n+|\n+$/g, "")}</p>
          : figures[piece.figure] ? <Figure key={`${i}-${j}`} figure={figures[piece.figure]} /> : null))}
    </div>
  );
}
