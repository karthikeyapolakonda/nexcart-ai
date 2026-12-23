"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight, MessageCircle, Sparkles } from "lucide-react";
import Hero from "@/components/Hero";
import ProductCard from "@/components/ProductCard";
import { useChatUI } from "@/components/ai/ChatContext";
import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";
import { ProductGridSkeleton } from "@/components/ui/Skeleton";
import { useStorefront } from "@/context/StorefrontContext";
import { catalogService } from "@/lib/services";
import { CATEGORY_STYLE } from "@/lib/storefront";
import { cn, getErrorMessage, getProductImageUrl } from "@/lib/utils";
import { useToast } from "@/components/providers/ToastProvider";

const CONCIERGE_PROMPTS = [
  "Build a WFH desk setup under ₹15,000",
  "Quiet headphones for flights & coding",
  "Compare mechanical keyboard vs vertical mouse",
];

export default function Home() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [activeCat, setActiveCat] = useState("All");
  const [loading, setLoading] = useState(true);
  const { openAssistant } = useChatUI();
  const { recentlyViewed } = useStorefront();
  const toast = useToast();

  useEffect(() => {
    let cancelled = false;
    async function fetchHomeData() {
      setLoading(true);
      try {
        const [catRes, prodRes] = await Promise.all([
          catalogService.listCategories(),
          catalogService.listProducts({ limit: 100, page: 1 }),
        ]);
        if (!cancelled) {
          setCategories(catRes.data || []);
          setProducts(prodRes.data?.items || []);
        }
      } catch (error) {
        toast.error("Could not load storefront", getErrorMessage(error, "Please refresh the page."));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    fetchHomeData();
    return () => {
      cancelled = true;
    };
  }, [toast]);

  const categoryCards = useMemo(() => {
    return categories.map((cat) => {
      const sample = products.find((p) =>
        (p.categories || []).some((c) => c.name === cat.name)
      );
      const count = products.filter((p) =>
        (p.categories || []).some((c) => c.name === cat.name)
      ).length;
      return { ...cat, sampleImage: sample?.image_url, count };
    });
  }, [categories, products]);

  const filteredTrending = useMemo(() => {
    const list =
      activeCat === "All"
        ? products
        : products.filter((p) => (p.categories || []).some((c) => c.name === activeCat));
    return list.slice(0, 8);
  }, [products, activeCat]);

  const newArrivals = useMemo(() => products.slice(-8).reverse(), [products]);

  return (
    <div>
      <Hero />

      {/* Shop by Category Tiles */}
      {categoryCards.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
                Browse Departments
              </p>
              <h2 className="mt-1 text-2xl font-black tracking-tight text-slate-950 sm:text-3xl">
                Shop by category
              </h2>
            </div>
            <Link
              href="/product"
              className="inline-flex items-center gap-1 text-sm font-semibold text-slate-700 hover:text-emerald-700"
            >
              All {products.length} items <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-5 lg:gap-4">
            {categoryCards.slice(0, 10).map((cat) => {
              const style = CATEGORY_STYLE[cat.name] || {
                subtitle: "Curated picks",
                accent: "from-slate-900 to-slate-800",
              };
              return (
                <Link
                  key={cat.id}
                  href={`/product?category=${encodeURIComponent(cat.name)}`}
                  className="group relative overflow-hidden rounded-2xl border border-slate-200 bg-white p-3 transition hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-lg"
                >
                  <div className="aspect-[16/10] overflow-hidden rounded-xl bg-[#f3f4f6]">
                    {cat.sampleImage && (
                      <img
                        src={getProductImageUrl(cat.sampleImage)}
                        alt={cat.name}
                        loading="lazy"
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                      />
                    )}
                  </div>
                  <div className="mt-3 flex items-center justify-between gap-2 px-0.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-slate-950">{cat.name}</p>
                      <p className="truncate text-[11px] text-slate-500">{style.subtitle}</p>
                    </div>
                    <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                      {cat.count}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
      )}

      {/* Trending Collection with Live Category Pills */}
      <section className="border-t border-slate-200/80 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
                Handpicked Essentials
              </p>
              <h2 className="mt-1 text-2xl font-black tracking-tight text-slate-950 sm:text-3xl">
                Trending right now
              </h2>
            </div>

            <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
              {["All", ...categories.map((c) => c.name)].map((name) => (
                <button
                  key={name}
                  type="button"
                  onClick={() => setActiveCat(name)}
                  className={cn(
                    "shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition",
                    activeCat === name
                      ? "border-slate-950 bg-slate-950 text-white"
                      : "border-slate-200 bg-white text-slate-600 hover:border-slate-400 hover:text-slate-950"
                  )}
                >
                  {name}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <ProductGridSkeleton count={8} />
          ) : filteredTrending.length === 0 ? (
            <EmptyState
              title="No products found"
              description="Try choosing another category or view the complete catalog."
              actionHref="/product"
              actionLabel="Browse catalog"
            />
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {filteredTrending.map((product) => (
                <ProductCard key={product.id} product={product} />
              ))}
            </div>
          )}

          <div className="mt-10 text-center">
            <Button href="/product" variant="secondary" size="lg" className="rounded-full px-8">
              View all {products.length} products
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </section>

      {/* Personal Shopping Assistant Promo Band */}
      <section className="bg-slate-950 text-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-8 px-4 py-14 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-8">
          <div className="max-w-xl">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-300">
              <Sparkles className="h-3.5 w-3.5" /> Personal Shopping Concierge
            </span>
            <h2 className="mt-4 text-3xl font-black tracking-tight sm:text-4xl">
              Not sure what fits your budget?
            </h2>
            <p className="mt-3 text-sm leading-6 text-slate-300 sm:text-base">
              Describe what you need in plain English — our shopping assistant compares specs, builds multi-item bundles under your budget, checks delivery policies, and tracks your orders live.
            </p>
          </div>

          <div className="flex w-full max-w-md flex-col gap-2.5">
            {CONCIERGE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => openAssistant({ prompt })}
                className="flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-left text-sm font-medium text-white backdrop-blur transition hover:border-emerald-400/50 hover:bg-white/10"
              >
                <span className="inline-flex items-center gap-2.5">
                  <MessageCircle className="h-4 w-4 shrink-0 text-emerald-400" />
                  {prompt}
                </span>
                <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Recently Viewed Strip (Real-time browsing history) */}
      {recentlyViewed.length > 0 && (
        <section className="border-b border-slate-200 bg-slate-50">
          <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
            <div className="mb-6 flex items-end justify-between">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Continue Exploring
                </p>
                <h2 className="mt-1 text-2xl font-black tracking-tight text-slate-950">
                  Recently viewed
                </h2>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {recentlyViewed.slice(0, 4).map((product) => (
                <ProductCard key={product.id} product={product} compact />
              ))}
            </div>
          </div>
        </section>
      )}

      {/* New Arrivals */}
      {!loading && newArrivals.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
                Fresh Drops
              </p>
              <h2 className="mt-1 text-2xl font-black tracking-tight text-slate-950 sm:text-3xl">
                New arrivals
              </h2>
            </div>
            <Link
              href="/product"
              className="inline-flex items-center gap-1 text-sm font-semibold text-slate-700 hover:text-emerald-700"
            >
              See more <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {newArrivals.map((product) => (
              <ProductCard key={product.id} product={product} compact />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
