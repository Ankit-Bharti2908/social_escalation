import { NavLink } from "react-router-dom";
import { Activity, BarChart3, Bot, Cable, ChevronLeft, Inbox, LayoutDashboard } from "lucide-react";
import { cn } from "@/lib/utils";

export const NAV = [
  { to: "/", label: "Dashboard", Icon: LayoutDashboard, end: true },
  { to: "/cases", label: "Cases", Icon: Inbox, end: false },
  { to: "/analytics", label: "Analytics", Icon: BarChart3, end: false },
  { to: "/agents", label: "AI Agents", Icon: Bot, end: false },
  { to: "/connectors", label: "Connectors", Icon: Cable, end: false },
];

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-primary to-chart-4 text-primary-foreground shadow-glow">
        <Activity className="h-5 w-5" />
      </span>
      {!compact && (
        <div className="leading-tight">
          <div className="num text-[15px] font-semibold">PB Social Pulse</div>
          <div className="text-[10.5px] text-muted-foreground">Escalation Ops</div>
        </div>
      )}
    </div>
  );
}

export function NavList({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-1 px-3">
      {NAV.map((n) => (
        <NavLink
          key={n.to}
          to={n.to}
          end={n.end}
          onClick={onNavigate}
          title={collapsed ? n.label : undefined}
          className={({ isActive }) =>
            cn(
              "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              collapsed && "justify-center px-0",
              isActive ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && <span className="absolute left-0 h-5 w-0.5 rounded-r-full bg-primary" />}
              <n.Icon className="h-[18px] w-[18px] shrink-0" />
              {!collapsed && <span>{n.label}</span>}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  return (
    <aside
      className={cn(
        "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-card/30 backdrop-blur-sm transition-[width] duration-200 lg:flex",
        collapsed ? "w-[72px]" : "w-60",
      )}
    >
      <div className={cn("flex h-14 items-center px-4", collapsed && "justify-center px-0")}>
        <Brand compact={collapsed} />
      </div>
      <div className="mt-2 flex-1 overflow-y-auto pb-4">
        <NavList collapsed={collapsed} />
      </div>
      <button
        onClick={onToggle}
        className="m-3 flex items-center justify-center gap-2 rounded-lg border border-border/60 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        <ChevronLeft className={cn("h-3.5 w-3.5 transition-transform", collapsed && "rotate-180")} />
        {!collapsed && "Collapse"}
      </button>
    </aside>
  );
}
