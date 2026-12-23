"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Button from "@/components/ui/Button";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const adminNav = [
  { name: "Dashboard", href: "/admin/dashboard" },
  { name: "AI Analytics", href: "/admin/ai-analytics" },
  { name: "Products", href: "/admin/product" },
  { name: "Categories", href: "/admin/category" },
  { name: "Orders", href: "/admin/shippingstatus" },
];

export default function AdminSidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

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

  return (
    <>
      <div className="border-b border-slate-200 bg-white px-4 py-3 md:hidden">
        <div className="flex gap-2 overflow-x-auto pb-1">{adminNav.map(renderLink)}</div>
      </div>
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white p-4 md:block">
        <div className="mb-6">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Admin workspace</p>
          <p className="mt-1 truncate text-sm font-semibold text-slate-950">{user?.email}</p>
        </div>
        <nav className="flex flex-col gap-1">{adminNav.map(renderLink)}</nav>
        <div className="mt-6 space-y-2">
          <Button href="/user/dashboard" variant="secondary" className="w-full">
            Customer account
          </Button>
          <Button type="button" variant="ghost" className="w-full" onClick={logout}>
            Sign out
          </Button>
        </div>
      </aside>
    </>
  );
}
