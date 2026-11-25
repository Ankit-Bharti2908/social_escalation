import { cn } from "@/lib/utils";
import { TONE_FILL, type Tone } from "@/components/badges";

/** generic meter; width comes from a CSS-variable passthrough, color from a token class. */
export function Meter({
  value, tone = "brand", className, trackClassName,
}: {
  value: number; tone?: Tone; className?: string; trackClassName?: string;
}) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-muted", trackClassName)}>
      <div
        className={cn("h-full rounded-full w-fill transition-[width] duration-500", TONE_FILL[tone], className)}
        style={{ ["--value"]: `${pct}%` } as React.CSSProperties}
      />
    </div>
  );
}

export function PriorityMeter({ score }: { score?: number | null }) {
  const v = score ?? 0;
  const tone: Tone = v >= 75 ? "bad" : v >= 50 ? "warn" : v >= 25 ? "info" : "muted";
  return (
    <div className="flex items-center gap-2">
      <Meter value={v} tone={tone} trackClassName="w-20" />
      <span className="num w-7 shrink-0 text-right text-xs font-semibold">{score ?? "—"}</span>
    </div>
  );
}

export function ConfidenceMeter({ value }: { value?: number | null }) {
  const v = Math.max(0, Math.min(1, value ?? 0));
  return (
    <div className="flex items-center gap-2">
      <Meter value={v * 100} tone="brand" trackClassName="w-24" />
      <span className="num w-9 shrink-0 text-right text-xs text-muted-foreground">{(v * 100).toFixed(0)}%</span>
    </div>
  );
}

export function BarList({
  data, tone, max: maxProp,
}: {
  data: { label: string; value: number; tone?: Tone }[]; tone?: Tone; max?: number;
}) {
  if (!data.length) return <p className="py-6 text-center text-sm text-muted-foreground">No data</p>;
  const max = Math.max(1, maxProp ?? Math.max(...data.map((d) => d.value)));
  return (
    <div className="space-y-2">
      {data.map((d) => (
        <div key={d.label} className="flex items-center gap-3">
          <span className="w-28 shrink-0 truncate text-xs text-muted-foreground" title={d.label}>{d.label}</span>
          <Meter value={(d.value / max) * 100} tone={d.tone ?? tone ?? "brand"} />
          <span className="num w-9 shrink-0 text-right text-xs font-medium tabular-nums">{d.value}</span>
        </div>
      ))}
    </div>
  );
}
