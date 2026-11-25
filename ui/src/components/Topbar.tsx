import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Bell, Clock, Flame, Menu, Scale, Search } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ThemeToggle } from "@/components/theme-toggle";
import { DataBadge } from "@/components/badges";
import { EmptyState } from "@/components/common";
import { type AlertKind, buildAlerts } from "@/lib/alerts";
import { useCases } from "@/api/client";

const KIND: Record<AlertKind, { Icon: typeof Clock; cls: string }> = {
  sla: { Icon: Clock, cls: "bg-warn/15 text-warn" },
  critical: { Icon: AlertTriangle, cls: "bg-bad/15 text-bad" },
  regulatory: { Icon: Scale, cls: "bg-bad/15 text-bad" },
  viral: { Icon: Flame, cls: "bg-warn/15 text-warn" },
};

function AlertsButton() {
  const { data } = useCases({ sort: "priority", limit: 50 });
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const alerts = useMemo(() => buildAlerts(data ?? []), [data]);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="ghost" size="icon" className="relative text-muted-foreground" aria-label="Alerts">
          <Bell className="h-[18px] w-[18px]" />
          {alerts.length > 0 && (
            <span className="absolute right-1.5 top-1.5 flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-bad opacity-70" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-bad" />
            </span>
          )}
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="flex w-full flex-col sm:max-w-md">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            At-risk alerts <DataBadge />
          </SheetTitle>
          <SheetDescription>Cases needing attention now — SLA risk, critical &amp; regulatory mentions.</SheetDescription>
        </SheetHeader>
        <div className="mt-4 flex-1 space-y-2 overflow-y-auto pr-1">
          {alerts.length === 0 ? (
            <EmptyState>Nothing urgent right now.</EmptyState>
          ) : (
            alerts.map((a) => {
              const k = KIND[a.kind];
              return (
                <button
                  key={`${a.kind}-${a.id}`}
                  onClick={() => {
                    setOpen(false);
                    navigate(`/cases/${a.id}`);
                  }}
                  className="flex w-full items-start gap-3 rounded-lg border border-border/60 p-3 text-left transition-colors hover:bg-muted"
                >
                  <span className={cn("mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full", k.cls)}>
                    <k.Icon className="h-3.5 w-3.5" />
                  </span>
                  <div className="min-w-0">
                    <div className="text-sm font-medium">{a.title}</div>
                    <div className="truncate text-xs text-muted-foreground">{a.detail}</div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}

export function Topbar({ onMenu, onOpenSearch }: { onMenu: () => void; onOpenSearch: () => void }) {
  return (
    <header className="glass sticky top-0 z-30 border-b border-border">
      <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
        <Button variant="ghost" size="icon" className="lg:hidden" onClick={onMenu} aria-label="Open menu">
          <Menu className="h-5 w-5" />
        </Button>
        <button
          onClick={onOpenSearch}
          className="hidden items-center gap-2 rounded-lg border border-border bg-background/60 px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-muted md:flex md:w-72"
        >
          <Search className="h-4 w-4" />
          <span className="flex-1 text-left">Search cases…</span>
          <kbd className="rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium">⌘K</kbd>
        </button>
        <Button variant="ghost" size="icon" className="md:hidden" onClick={onOpenSearch} aria-label="Search">
          <Search className="h-5 w-5" />
        </Button>
        <div className="ml-auto flex items-center gap-1">
          <span className="mr-1 hidden items-center gap-1.5 rounded-full border border-border bg-muted/50 px-2.5 py-1 text-[11px] text-muted-foreground sm:flex">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-good" /> Live
          </span>
          <AlertsButton />
          <ThemeToggle />
          <Avatar className="h-8 w-8 border border-border">
            <AvatarFallback className="bg-primary/10 text-xs font-semibold text-primary">PB</AvatarFallback>
          </Avatar>
        </div>
      </div>
    </header>
  );
}
