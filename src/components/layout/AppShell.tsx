import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { ApiClientError, getHealth } from "@/lib/api";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

interface AppShellProps {
  title: string;
  breadcrumb: string;
  children: ReactNode;
}

export function AppShell({ title, breadcrumb, children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
    refetchInterval: 30_000,
  });

  const isOffline =
    healthQuery.isError &&
    (!(healthQuery.error instanceof ApiClientError) || healthQuery.error.isOffline);

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <Sidebar openMobile={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          title={title}
          breadcrumb={breadcrumb}
          health={healthQuery.data}
          isOffline={isOffline}
          isLoading={healthQuery.isPending}
          onRefreshHealth={() => void healthQuery.refetch()}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">
          <div className="mx-auto w-full max-w-[1320px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
