import { Fragment, useId } from "react";
import {
  Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, PolarAngleAxis,
  RadialBar, RadialBarChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { cn } from "@/lib/utils";
import { TONE_FILL, TONE_VAR, type Tone } from "@/components/badges";

const AXIS = { fill: "hsl(var(--muted-foreground))", fontSize: 11 } as const;

/** themed tooltip — colors come from each series (CSS-var tokens), not hard-coded. */
function VizTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-border/70 bg-popover px-2.5 py-1.5 text-xs shadow-lift">
      {label != null && label !== "" && <div className="mb-1 font-medium">{label}</div>}
      {payload.map((p: any, i: number) => (
        <div key={i} className="flex items-center gap-2">
          <span className="h-2 w-2 shrink-0 rounded-[2px]" style={{ background: p.color || p.payload?.fill }} />
          <span className="text-muted-foreground">{p.name}</span>
          <span className="num ml-auto font-medium">
            {typeof p.value === "number" ? p.value.toLocaleString("en-IN") : p.value}
          </span>
        </div>
      ))}
    </div>
  );
}

export function MiniSparkline({ data, tone = "brand", height = 38 }: { data: number[]; tone?: Tone; height?: number }) {
  const uid = useId().replace(/:/g, "");
  const color = TONE_VAR[tone];
  const series = data.map((v, i) => ({ i, v }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={series} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id={`spark-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.32} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <Area type="monotone" dataKey="v" stroke={color} strokeWidth={1.6} fill={`url(#spark-${uid})`} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export type TrendSeries = { key: string; label: string; tone: Tone };

export function TrendArea({
  data, series, xKey = "day", height = 220, stacked = false,
}: {
  data: any[]; series: TrendSeries[]; xKey?: string; height?: number; stacked?: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`grad-${uid}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={TONE_VAR[s.tone]} stopOpacity={0.3} />
              <stop offset="100%" stopColor={TONE_VAR[s.tone]} stopOpacity={0.02} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid vertical={false} stroke="hsl(var(--border))" strokeDasharray="3 3" />
        <XAxis dataKey={xKey} tick={AXIS} tickLine={false} axisLine={false} tickMargin={8} minTickGap={24} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} width={34} allowDecimals={false} />
        <Tooltip content={<VizTooltip />} cursor={{ stroke: "hsl(var(--border))" }} />
        {series.map((s) => (
          <Area
            key={s.key} type="monotone" dataKey={s.key} name={s.label}
            stroke={TONE_VAR[s.tone]} strokeWidth={2} fill={`url(#grad-${uid}-${s.key})`}
            stackId={stacked ? "1" : undefined}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function Donut({
  data, centerValue, centerLabel, height = 200,
}: {
  data: { name: string; value: number; tone: Tone }[]; centerValue?: string; centerLabel?: string; height?: number;
}) {
  return (
    <div className="relative" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="92%" paddingAngle={2} strokeWidth={0}>
            {data.map((d, i) => <Cell key={i} fill={TONE_VAR[d.tone]} />)}
          </Pie>
          <Tooltip content={<VizTooltip />} />
        </PieChart>
      </ResponsiveContainer>
      {(centerValue || centerLabel) && (
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          {centerValue && <span className="num text-2xl font-semibold">{centerValue}</span>}
          {centerLabel && <span className="text-[11px] text-muted-foreground">{centerLabel}</span>}
        </div>
      )}
    </div>
  );
}

export function RadialGauge({ value, label, tone = "brand", size = 132 }: { value: number; label?: string; tone?: Tone; size?: number }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  const data = [{ name: "v", value: pct }];
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart innerRadius="70%" outerRadius="100%" data={data} startAngle={90} endAngle={90 - 3.6 * pct}>
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
          <RadialBar dataKey="value" cornerRadius={9} fill={TONE_VAR[tone]} background={{ fill: "hsl(var(--muted))" }} />
        </RadialBarChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="num text-xl font-semibold">{pct}%</span>
        {label && <span className="px-2 text-center text-[11px] leading-tight text-muted-foreground">{label}</span>}
      </div>
    </div>
  );
}

export function FunnelSteps({ steps }: { steps: { label: string; value: number; tone?: Tone }[] }) {
  const max = Math.max(1, steps[0]?.value ?? 1);
  return (
    <div className="space-y-2.5">
      {steps.map((s, i) => {
        const pct = Math.round((s.value / max) * 100);
        const prev = steps[i - 1]?.value;
        const conv = i > 0 && prev ? Math.round((s.value / prev) * 100) : null;
        return (
          <div key={s.label}>
            <div className="mb-1 flex items-center justify-between text-xs">
              <span className="text-muted-foreground">{s.label}</span>
              <span className="num font-medium">
                {s.value.toLocaleString("en-IN")}
                {conv != null && <span className="ml-1 text-muted-foreground">· {conv}%</span>}
              </span>
            </div>
            <div className="h-3 overflow-hidden rounded-md bg-muted">
              <div
                className={cn("h-full rounded-md w-fill transition-[width] duration-500", TONE_FILL[s.tone ?? "brand"])}
                style={{ ["--value"]: `${pct}%` } as React.CSSProperties}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function Heatmap({
  rowLabels, colLabels, matrix, tone = "bad",
}: {
  rowLabels: string[]; colLabels: string[]; matrix: number[][]; tone?: Tone;
}) {
  const max = Math.max(1, ...matrix.flat());
  return (
    <div className="overflow-x-auto">
      <div
        className="inline-grid gap-1"
        style={{ gridTemplateColumns: `minmax(72px,auto) repeat(${colLabels.length}, minmax(44px,1fr))` }}
      >
        <div />
        {colLabels.map((c) => (
          <div key={c} className="px-1 pb-1 text-center text-[10px] font-medium uppercase tracking-wide text-muted-foreground">{c}</div>
        ))}
        {rowLabels.map((r, ri) => (
          <Fragment key={r}>
            <div className="flex items-center pr-2 text-xs text-muted-foreground">{r}</div>
            {colLabels.map((c, ci) => {
              const v = matrix[ri]?.[ci] ?? 0;
              const a = v ? 0.14 + 0.74 * (v / max) : 0;
              return (
                <div
                  key={c}
                  className="flex aspect-square items-center justify-center rounded-md border border-border/40 text-xs font-medium"
                  style={{
                    background: v ? `hsl(var(--${tone}) / ${a.toFixed(2)})` : "transparent",
                    color: a > 0.55 ? "hsl(var(--background))" : undefined,
                  }}
                >
                  {v || ""}
                </div>
              );
            })}
          </Fragment>
        ))}
      </div>
    </div>
  );
}
