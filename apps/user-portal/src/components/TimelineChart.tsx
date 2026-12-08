import { useState } from "react";

/** Single-series daily bar chart with per-bar hover tooltip. */
export default function TimelineChart({ data, unit }: { data: { date: string; credits: number }[]; unit: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 720, H = 160, padB = 22, gap = 2;
  const max = Math.max(1, ...data.map((d) => d.credits));
  const bw = W / data.length;
  const ticks = [0, Math.floor(data.length / 2), data.length - 1];
  const label = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" });
  return (
    <div className="chart" onMouseLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Verified ${unit} per day`}>
        <line x1={0} x2={W} y1={H - padB} y2={H - padB} stroke="rgba(255,255,255,.12)" />
        {data.map((d, i) => {
          const h = (d.credits / max) * (H - padB - 8);
          const x = i * bw + gap / 2;
          const w = Math.max(1, bw - gap);
          const y = H - padB - h;
          const r = Math.min(4, w / 2, h);
          return (
            <g key={d.date} onMouseEnter={() => setHover(i)}>
              <rect x={i * bw} y={0} width={bw} height={H - padB} fill="transparent" />
              {h > 0 && (
                <path
                  d={`M${x},${H - padB} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${H - padB} Z`}
                  fill={hover === i ? "#ffffff" : "#8ab4ff"}
                />
              )}
            </g>
          );
        })}
        {ticks.map((i) => (
          <text key={i} x={i * bw + bw / 2} y={H - 4} fill="#6e6e76" fontSize="11" textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}>
            {label(data[i].date)}
          </text>
        ))}
      </svg>
      {hover !== null && (
        <div className="tip" style={{ left: `${((hover + 0.5) / data.length) * 100}%`, top: `${(1 - (data[hover].credits / max) * ((H - padB - 8) / H)) * 100 - 14}%` }}>
          {label(data[hover].date)} · <b>{data[hover].credits}</b> {unit}
        </div>
      )}
    </div>
  );
}
