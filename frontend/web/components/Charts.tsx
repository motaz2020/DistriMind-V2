"use client";

import { formatMoney, formatNumber } from "@/lib/format";

export function TrendChart({
  data,
  height = 220,
}: {
  data: Array<{ label: string; value: number }>;
  height?: number;
}) {
  if (data.length === 0) {
    return <p className="py-10 text-center text-sm text-slate-500">No data available yet.</p>;
  }
  const width = 640;
  const padding = { top: 16, right: 16, bottom: 28, left: 56 };
  const innerWidth = width - padding.left - padding.right;
  const innerHeight = height - padding.top - padding.bottom;
  const values = data.map((point) => point.value);
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = max - min || 1;
  const step = data.length > 1 ? innerWidth / (data.length - 1) : 0;

  const points = data.map((point, index) => {
    const x = padding.left + (data.length > 1 ? index * step : innerWidth / 2);
    const y = padding.top + innerHeight - ((point.value - min) / span) * innerHeight;
    return { x, y, ...point };
  });
  const line = points.map((point) => `${point.x},${point.y}`).join(" ");
  const area = `M ${points[0].x},${padding.top + innerHeight} L ${line.replace(/ /g, " L ")} L ${points[points.length - 1].x},${padding.top + innerHeight} Z`;

  const grid = [0, 0.25, 0.5, 0.75, 1].map((ratio) => ({
    y: padding.top + innerHeight * ratio,
    value: max - span * ratio,
  }));

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full"
      role="img"
      aria-label="Revenue trend"
    >
      <defs>
        <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#10b981" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#10b981" stopOpacity="0.02" />
        </linearGradient>
      </defs>
      {grid.map((row) => (
        <g key={row.y}>
          <line
            x1={padding.left}
            x2={width - padding.right}
            y1={row.y}
            y2={row.y}
            stroke="#e2e8f0"
            strokeDasharray="4 4"
          />
          <text x={padding.left - 8} y={row.y + 4} textAnchor="end" fontSize="10" fill="#94a3b8">
            {formatNumber(Math.round(row.value))}
          </text>
        </g>
      ))}
      <path d={area} fill="url(#trendFill)" />
      <polyline points={line} fill="none" stroke="#059669" strokeWidth="2.5" strokeLinejoin="round" />
      {points.map((point) => (
        <circle key={point.label} cx={point.x} cy={point.y} r="3.5" fill="#059669" />
      ))}
      {points.map((point, index) => {
        if (data.length > 6 && index % 2 !== 0 && index !== data.length - 1) {
          return null;
        }
        return (
          <text
            key={`label-${point.label}`}
            x={point.x}
            y={height - 8}
            textAnchor="middle"
            fontSize="10"
            fill="#64748b"
          >
            {point.label}
          </text>
        );
      })}
    </svg>
  );
}

export function BarList({
  data,
  money = false,
  emptyLabel = "No data available yet.",
}: {
  data: Array<{ label: string; value: number; hint?: string }>;
  money?: boolean;
  emptyLabel?: string;
}) {
  if (data.length === 0) {
    return <p className="py-6 text-center text-sm text-slate-500">{emptyLabel}</p>;
  }
  const max = Math.max(...data.map((item) => item.value), 1);
  return (
    <ul className="space-y-3">
      {data.map((item) => (
        <li key={item.label}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate font-medium text-slate-700">{item.label}</span>
            <span className="shrink-0 tabular-nums text-slate-500">
              {money ? formatMoney(item.value) : formatNumber(item.value)}
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-teal-600"
              style={{ width: `${Math.max((item.value / max) * 100, 2)}%` }}
            />
          </div>
          {item.hint ? <p className="mt-0.5 text-xs text-slate-400">{item.hint}</p> : null}
        </li>
      ))}
    </ul>
  );
}
