"use client";

import { useId } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { date, number, unit } from "@/lib/format";

export interface ChartSeries { key: string; label: string; color: string; area?: boolean; dashed?: boolean }
type ChartPoint = { timestamp: string } & Record<string, number | string | null>;

export function TimeChart({ data, series, suffix, label, monthly = false, hourly = false }: {
  data: ChartPoint[]; series: ChartSeries[]; suffix: string; label: string; monthly?: boolean; hourly?: boolean;
}) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const axisDate = (value: string) => date(value, hourly ? { hour: "2-digit", minute: "2-digit" }
    : monthly ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" });
  return <div className="chart" role="img" aria-label={label}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={260}>
      <ComposedChart data={data} margin={{ top: 14, right: 14, bottom: 0, left: 0 }}>
        <defs>{series.filter((s) => s.area).map((s) => <linearGradient key={s.key} id={`${id}-${s.key}`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={s.color} stopOpacity={0.24} /><stop offset="100%" stopColor={s.color} stopOpacity={0.01} />
        </linearGradient>)}</defs>
        <CartesianGrid stroke="#e5edf1" vertical={false} strokeDasharray="4 4" />
        <XAxis dataKey="timestamp" tickFormatter={axisDate} minTickGap={36} tickMargin={10} axisLine={false} tickLine={false} />
        <YAxis width={66} domain={suffix === "°C" ? ["auto", "auto"] : [0, "auto"]} tickFormatter={(value) => number(value, 1)} axisLine={false} tickLine={false} />
        <Tooltip labelFormatter={(value) => date(String(value), hourly
          ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : undefined)}
          formatter={(value) => unit(Number(value), suffix, 1)} />
        {series.length > 1 && <Legend iconType="plainline" />}
        {series.map((s) => s.area
          ? <Area key={s.key} name={s.label} dataKey={s.key} fill={`url(#${id}-${s.key})`} stroke={s.color} strokeWidth={2.4} dot={data.length === 1} isAnimationActive={false} />
          : <Line key={s.key} name={s.label} dataKey={s.key} stroke={s.color} strokeWidth={2.4} strokeDasharray={s.dashed ? "6 4" : undefined} dot={data.length === 1} isAnimationActive={false} />)}
      </ComposedChart>
    </ResponsiveContainer>
  </div>;
}
