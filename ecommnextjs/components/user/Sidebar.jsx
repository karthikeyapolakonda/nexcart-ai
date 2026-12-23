"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";
import Button from "@/components/ui/Button";

const navItems = [
  { name: "Overview", href: "/user/dashboard" },
  { name: "Orders", href: "/user/order" },
  { name: "Addresses", href: "/user/address" },
  { name: "Payments", href: "/user/payments" },
  { name: "Security", href: "/user/security" },
];

export default function Sidebar() {
  const pathname = usePathname();
  const { user, loading, logout } = useAuth();

  const renderLink = (item) => {
    const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
    return (
      <Link
        key={item.href}
        href={item.href}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          "rounded-md px-3 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-100 hover:text-slate-950",
          isActive && "bg-slate-950 text-white hover:bg-slate-950 hover:text-white"
        )}
      >
        {item.name}
      </Link>
    );
  };

  if (loading) {
    return (
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white p-4 md:block">
        <div className="h-6 w-32 animate-pulse rounded bg-slate-200" />
        <div className="mt-6 space-y-2">
          {[1, 2, 3, 4].map((item) => (
            <div key={item} className="h-9 animate-pulse rounded bg-slate-100" />
          ))}
        </div>
      </aside>
    );
  }

  return (
    <>
      <div className="border-b border-slate-200 bg-white px-4 py-3 md:hidden">
        <div className="flex gap-2 overflow-x-auto pb-1">
          {navItems.map(renderLink)}
          {user?.is_admin && renderLink({ name: "Admin", href: "/admin/dashboard" })}
        </div>
      </div>
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white p-4 md:block">
        <div className="mb-6">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Account</p>
          <p className="mt-1 truncate text-sm font-semibold text-slate-950">{user?.email}</p>
        </div>
        <nav className="flex flex-col gap-1">
          {navItems.map(renderLink)}
          {user?.is_admin && renderLink({ name: "Admin workspace", href: "/admin/dashboard" })}
        </nav>
        <Button type="button" variant="secondary" className="mt-6 w-full" onClick={logout}>
          Sign out
        </Button>
      </aside>
    </>
  );
}
