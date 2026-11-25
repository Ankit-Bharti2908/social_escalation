import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { BarChart3, Bot, Cable, Inbox, LayoutDashboard } from "lucide-react";
import {
  CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator,
} from "@/components/ui/command";
import { CategoryBadge, PriorityBadge } from "@/components/badges";
import { useCases } from "@/api/client";

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const navigate = useNavigate();
  const { data: cases } = useCases({ sort: "priority", limit: 50 });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  const go = (to: string) => {
    onOpenChange(false);
    navigate(to);
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput placeholder="Search cases, jump to a page…" />
      <CommandList>
        <CommandEmpty>No results found.</CommandEmpty>
        <CommandGroup heading="Navigate">
          <CommandItem onSelect={() => go("/")}>
            <LayoutDashboard /> Dashboard
          </CommandItem>
          <CommandItem onSelect={() => go("/cases")}>
            <Inbox /> Cases
          </CommandItem>
          <CommandItem onSelect={() => go("/analytics")}>
            <BarChart3 /> Analytics
          </CommandItem>
          <CommandItem onSelect={() => go("/agents")}>
            <Bot /> AI Agents
          </CommandItem>
          <CommandItem onSelect={() => go("/connectors")}>
            <Cable /> Connectors
          </CommandItem>
        </CommandGroup>
        {cases && cases.length > 0 && (
          <>
            <CommandSeparator />
            <CommandGroup heading="Cases">
              {cases.slice(0, 24).map((c) => (
                <CommandItem
                  key={c.id}
                  value={`${c.author_name ?? ""} ${c.author_handle} ${c.content}`}
                  onSelect={() => go(`/cases/${c.id}`)}
                >
                  <div className="flex w-full items-center gap-2">
                    <PriorityBadge band={c.priority_band} score={c.priority_score} />
                    <span className="min-w-0 truncate">
                      <span className="font-medium">{c.author_name || c.author_handle}</span>
                      <span className="text-muted-foreground"> · {c.content}</span>
                    </span>
                    <span className="ml-auto shrink-0">
                      <CategoryBadge c={c.category} />
                    </span>
                  </div>
                </CommandItem>
              ))}
            </CommandGroup>
          </>
        )}
      </CommandList>
    </CommandDialog>
  );
}
