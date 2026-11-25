import { type ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCountUp } from "@/lib/format";
import { type Tone, TONE_SOFT_BG, TONE_TEXT } from "@/components/badges";
import { MiniSparkline } from "@/components/viz";

export function TrendDelta({ value, invert = false, suffix = "%" }: { value?: number | null; invert?: boolean; suffix?: string }) {
  if (value == null) return null;
  const up = value >= 0;
  const positive = invert ? !up : up;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-xs font-medium", positive ? "text-good" : "text-bad")}>
      <Icon className="h-3 w-3" />
      {Math.abs(value).toFixed(0)}
      {suffix}
    </span>
  );
}

export function StatCard({
  label, value, format, tone = "brand", delta, invertDelta, deltaLabel, spark, sub, icon,
}: {
  label: string;
  value: number | string;
  format?: (n: number) => string;
  tone?: Tone;
  delta?: number;
  invertDelta?: boolean;
  deltaLabel?: string;
  spark?: number[];
  sub?: string;
  icon?: ReactNode;
}) {
  const isNum = typeof value === "number";
  const animated = useCountUp(isNum ? value : 0);
  const display = isNum ? (format ? format(animated) : Math.round(animated).toLocaleString("en-IN")) : value;
  return (
    <div className="glass-card relative overflow-hidden rounded-xl p-4 transition-transform duration-200 hover:-translate-y-0.5">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        {icon && (
          <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-lg", TONE_SOFT_BG[tone], TONE_TEXT[tone])}>
            {icon}
          </span>
        )}
      </div>
      <div className="mt-2 flex items-end gap-2">
        <span className={cn("num text-3xl font-semibold leading-none", TONE_TEXT[tone])}>{display}</span>
        {delta != null && (
          <span className="mb-0.5">
            <TrendDelta value={delta} invert={invertDelta} />
          </span>
        )}
      </div>
      {(deltaLabel || sub) && <p className="mt-1 text-[11px] text-muted-foreground">{deltaLabel ?? sub}</p>}
      {spark && spark.length > 1 && (
        <div className="-mx-1 mt-3">
          <MiniSparkline data={spark} tone={tone} />
        </div>
      )}
    </div>
  );
}

export function MiniStat({ label, value, tone = "muted" }: { label: string; value: ReactNode; tone?: Tone }) {
  return (
    <div className="rounded-lg border border-border/70 bg-muted/50 px-3 py-2 text-center">
      <div className={cn("num text-lg font-semibold", TONE_TEXT[tone])}>{value}</div>
      <div className="mt-0.5 text-[10.5px] text-muted-foreground">{label}</div>
    </div>
  );
}

export function KpiStrip({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6", className)}>{children}</div>;
}
