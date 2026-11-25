import { type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { type Tone, TONE_SOFT_BG, TONE_TEXT } from "@/components/badges";
import { Skeleton } from "@/components/ui/skeleton";

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="num text-gradient text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function SectionCard({
  title,
  description,
  icon,
  action,
  tone = "muted",
  children,
  className,
  contentClassName,
}: {
  title?: ReactNode;
  description?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
  tone?: Tone;
  children: ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  return (
    <div className={cn("glass-card relative overflow-hidden rounded-xl text-card-foreground", className)}>
      {(title || action) && (
        <div className="flex items-start justify-between gap-3 border-b border-border/60 px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            {icon && (
              <span
                className={cn(
                  "grid h-7 w-7 shrink-0 place-items-center rounded-lg",
                  TONE_SOFT_BG[tone],
                  tone === "muted" ? "text-muted-foreground" : TONE_TEXT[tone],
                )}
              >
                {icon}
              </span>
            )}
            <div className="min-w-0">
              {title && (
                <h3 className={cn("truncate text-sm font-semibold leading-tight tracking-tight", TONE_TEXT[tone])}>
                  {title}
                </h3>
              )}
              {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
            </div>
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      <div className={cn("px-5 py-4", contentClassName)}>{children}</div>
    </div>
  );
}

export function EmptyState({ icon, children }: { icon?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center text-sm text-muted-foreground">
      {icon && <span className="text-muted-foreground/60">{icon}</span>}
      {children}
    </div>
  );
}

export function LoadingRows({ rows = 5 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-10 w-full rounded-lg" />
      ))}
    </div>
  );
}

export function StatSkeleton() {
  return <Skeleton className="h-[104px] w-full rounded-xl" />;
}
