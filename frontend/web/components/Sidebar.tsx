"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { useAuth } from "@/components/AuthProvider";
import { cx } from "@/components/ui";
import { initials } from "@/lib/format";
import { navForRole, ROLE_LABELS } from "@/lib/roles";

export function Sidebar() {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  if (!user) {
    return null;
  }
  const items = navForRole(user.role);

  const signOut = async () => {
    await logout();
    router.replace("/login");
  };

  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-200 bg-ink-900 text-slate-200 md:flex">
        <div className="flex items-center gap-3 px-5 py-6">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-500 text-lg font-bold text-white">
            D
          </span>
          <div>
            <p className="text-base font-semibold text-white">DistriMind</p>
            <p className="text-xs text-slate-400">Retail intelligence</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3">
          {items.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cx(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                  active
                    ? "bg-brand-500/15 font-medium text-white ring-1 ring-inset ring-brand-500/40"
                    : "text-slate-300 hover:bg-white/5 hover:text-white",
                )}
              >
                <span className="w-4 text-center text-base">{item.icon}</span>
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-white/10 p-4">
          <div className="mb-3 flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-full bg-white/10 text-sm font-semibold text-white">
              {initials(user.full_name)}
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
              <p className="truncate text-xs text-slate-400">{ROLE_LABELS[user.role]}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void signOut()}
            className="w-full rounded-lg bg-white/5 px-3 py-2 text-sm text-slate-200 transition hover:bg-white/10"
          >
            Sign out
          </button>
        </div>
      </aside>

      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur md:hidden">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-sm font-bold text-white">
              D
            </span>
            <span className="font-semibold text-slate-900">DistriMind</span>
          </div>
          <button
            type="button"
            onClick={() => void signOut()}
            className="text-sm font-medium text-slate-500"
          >
            Sign out
          </button>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-2 pb-2">
          {items.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cx(
                  "whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium",
                  active ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>
    </>
  );
}
