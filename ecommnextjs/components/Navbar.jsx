"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  Heart,
  Menu,
  MessageCircle,
  Search,
  ShoppingBag,
  Truck,
  User,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useStorefront } from "@/context/StorefrontContext";
import { aiService } from "@/lib/ai";
import { cn, formatCurrency, getProductImageUrl } from "@/lib/utils";
import Button from "@/components/ui/Button";
import { useToast } from "@/components/providers/ToastProvider";

const navLinks = [
  { href: "/", label: "Home" },
  { href: "/product", label: "Shop" },
  { href: "/assistant", label: "Assistant", icon: true },
];

export default function Navbar() {
  const { user, loading, logout } = useAuth();
  const { cart, openCartDrawer, wishlist, setWishlistOpen } = useStorefront();
  const pathname = usePathname();
  const router = useRouter();
  const toast = useToast();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchFocused, setSearchFocused] = useState(false);
  const searchBoxRef = useRef(null);

  useEffect(() => {
    setMobileOpen(false);
    setSearchFocused(false);
  }, [pathname]);

  useEffect(() => {
    const onOutside = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setSearchFocused(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  // Real-time debounced catalog autocomplete
  useEffect(() => {
    const q = searchText.trim();
    if (q.length < 2) {
      setResults([]);
      setSearching(false);
      return;
    }
    let cancelled = false;
    setSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await aiService.search({ q, limit: 5, mode: "hybrid" });
        if (!cancelled) setResults(res.data?.items || []);
      } catch {
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 240);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [searchText]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const q = searchText.trim();
    setSearchFocused(false);
    router.push(q ? `/product?q=${encodeURIComponent(q)}` : "/product");
  };

  const handleLogout = async () => {
    await logout();
    toast.info("Signed out", "See you again soon.");
  };

  const accountHref = user?.is_admin ? "/admin/dashboard" : "/user/dashboard";
  const cartCount = Number(cart?.total_quantity || 0);

  return (
    <header className="sticky top-0 z-50 border-b border-slate-200/80 bg-white/95 backdrop-blur-md">
      {/* Slim Live Store Announcement Strip */}
      <div className="bg-slate-950 text-[11px] font-medium text-slate-200">
        <div className="mx-auto flex h-8 max-w-7xl items-center justify-center gap-2 px-4 sm:justify-between sm:px-6 lg:px-8">
          <span className="inline-flex items-center gap-1.5">
            <Truck className="h-3.5 w-3.5 text-emerald-400" />
            Free express delivery on orders above <strong className="text-white">₹999</strong>
          </span>
          <span className="hidden items-center gap-4 text-slate-300 sm:inline-flex">
            <span>24h dispatch across India</span>
            <span className="h-3 w-px bg-slate-700" />
            <span>14-day easy returns</span>
            <span className="h-3 w-px bg-slate-700" />
            <Link href="/assistant" className="text-emerald-300 hover:underline">
              Instant shopping help
            </Link>
          </span>
        </div>
      </div>

      {/* Main Header Row */}
      <nav className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        {/* Brand */}
        <Link href="/" className="flex shrink-0 items-center gap-2.5 text-lg font-black tracking-tight text-slate-950">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-950 text-sm font-black text-emerald-400 shadow-sm">
            N
          </span>
          <span>NexCart</span>
        </Link>

        {/* Live Search Autocomplete */}
        <div ref={searchBoxRef} className="relative hidden max-w-md flex-1 md:block">
          <form onSubmit={handleSearchSubmit} className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={searchText}
              onFocus={() => setSearchFocused(true)}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search headphones, desks, cameras..."
              aria-label="Search products"
              className="h-10 w-full rounded-full border border-slate-200 bg-slate-100/80 pl-9 pr-4 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </form>

          {searchFocused && searchText.trim().length >= 2 && (
            <div className="absolute left-0 right-0 top-12 z-50 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl">
              {searching ? (
                <div className="px-4 py-4 text-xs text-slate-500">Searching catalog...</div>
              ) : results.length === 0 ? (
                <div className="px-4 py-4 text-xs text-slate-500">
                  No direct matches for &ldquo;{searchText}&rdquo;. Press Enter to browse all.
                </div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {results.map((item) => (
                    <li key={item.id}>
                      <Link
                        href={`/product/${item.slug}`}
                        onClick={() => setSearchFocused(false)}
                        className="flex items-center gap-3 px-3.5 py-2.5 transition hover:bg-slate-50"
                      >
                        <img
                          src={getProductImageUrl(item.image_url)}
                          alt={item.title}
                          className="h-11 w-14 shrink-0 rounded-lg bg-slate-100 object-cover"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold text-slate-950">{item.title}</p>
                          <p className="text-xs text-slate-500">
                            {(item.categories || []).map((c) => c.name).slice(0, 1).join("") || "Featured"}
                          </p>
                        </div>
                        <span className="shrink-0 text-sm font-bold text-slate-950">
                          {formatCurrency(item.price)}
                        </span>
                      </Link>
                    </li>
                  ))}
                  <li>
                    <button
                      type="button"
                      onClick={handleSearchSubmit}
                      className="block w-full bg-slate-50 px-4 py-2.5 text-center text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                    >
                      View all results for &ldquo;{searchText.trim()}&rdquo; →
                    </button>
                  </li>
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Desktop Links + Actions */}
        <div className="hidden items-center gap-1 lg:flex">
          {navLinks.map((link) => {
            const isActive =
              pathname === link.href || (link.href !== "/" && pathname.startsWith(link.href));
            return (
              <Link
                key={link.href}
                href={link.href}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-950",
                  isActive && "bg-slate-100 font-semibold text-slate-950"
                )}
              >
                {link.icon && <MessageCircle className="h-4 w-4 text-emerald-600" />}
                {link.label}
              </Link>
            );
          })}
          {!loading && user && user.is_admin && (
            <Link
              href="/admin/dashboard"
              className={cn(
                "rounded-full px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-950",
                pathname.startsWith("/admin") && "bg-slate-100 font-semibold text-slate-950"
              )}
            >
              Admin
            </Link>
          )}
        </div>

        {/* Right Icon Actions */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setWishlistOpen(true)}
            aria-label="Open saved items"
            className="relative flex h-10 w-10 items-center justify-center rounded-full text-slate-700 transition hover:bg-slate-100"
          >
            <Heart className="h-[19px] w-[19px]" />
            {wishlist.length > 0 && (
              <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                {wishlist.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={openCartDrawer}
            aria-label="Open shopping bag"
            className="relative flex h-10 w-10 items-center justify-center rounded-full text-slate-700 transition hover:bg-slate-100"
          >
            <ShoppingBag className="h-[19px] w-[19px]" />
            {cartCount > 0 && (
              <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-emerald-600 px-1 text-[10px] font-bold text-white">
                {cartCount}
              </span>
            )}
          </button>

          <div className="hidden items-center gap-1.5 pl-1 md:flex">
            {loading ? (
              <div className="h-9 w-20 animate-pulse rounded-full bg-slate-100" />
            ) : user ? (
              <>
                <Link
                  href={accountHref}
                  className="inline-flex h-9 items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 transition hover:bg-slate-50"
                >
                  <User className="h-3.5 w-3.5" />
                  {user.is_admin ? "Dashboard" : "Account"}
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-full px-3 py-2 text-xs font-semibold text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
                >
                  Sign out
                </button>
              </>
            ) : (
              <Button href="/login" size="sm" className="rounded-full px-4">
                Sign in
              </Button>
            )}
          </div>

          <button
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-slate-200 text-slate-700 lg:hidden"
            aria-label="Open navigation menu"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((v) => !v)}
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </nav>

      {/* Mobile Menu */}
      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 lg:hidden">
          <form onSubmit={handleSearchSubmit} className="relative mb-3 md:hidden">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search products..."
              className="h-10 w-full rounded-full border border-slate-200 bg-slate-100 pl-9 pr-4 text-sm focus:bg-white focus:outline-none"
            />
          </form>
          <div className="flex flex-col gap-1">
            {navLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                {link.label}
              </Link>
            ))}
            {user && (
              <Link
                href={accountHref}
                className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                {user.is_admin ? "Admin Console" : "My Account"}
              </Link>
            )}
          </div>
          <div className="mt-4 flex gap-2">
            {user ? (
              <Button type="button" variant="secondary" className="w-full" onClick={handleLogout}>
                Sign out
              </Button>
            ) : (
              <>
                <Button href="/login" variant="secondary" className="flex-1">
                  Sign in
                </Button>
                <Button href="/register" className="flex-1">
                  Register
                </Button>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
