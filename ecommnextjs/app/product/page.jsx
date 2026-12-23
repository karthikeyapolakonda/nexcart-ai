"use client";

import { useEffect, useMemo, useState } from "react";
import { Search, SlidersHorizontal, Sparkles } from "lucide-react";
import ProductCard from "@/components/ProductCard";
import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";
import { ProductGridSkeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/providers/ToastProvider";
import { aiService } from "@/lib/ai";
import { catalogService } from "@/lib/services";
import { getProductMeta } from "@/lib/storefront";
import { cn, getErrorMessage } from "@/lib/utils";

const PAGE_LIMIT = 12;

export default function ProductPage() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [smartSearch, setSmartSearch] = useState(true);
  const [category, setCategory] = useState("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [inStockOnly, setInStockOnly] = useState(false);
  const [sortBy, setSortBy] = useState("featured");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  useEffect(() => {
    let cancelled = false;
    catalogService
      .listCategories()
      .then((res) => {
        if (!cancelled) setCategories(res.data || []);
      })
      .catch((error) => toast.error("Could not load categories", getErrorMessage(error)));
    return () => {
      cancelled = true;
    };
  }, [toast]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const catParam = params.get("category");
    const qParam = params.get("q");
    if (catParam) setCategory(catParam);
    if (qParam) setSearchTerm(qParam);
  }, []);

  useEffect(() => {
    const handle = window.setTimeout(async () => {
      setLoading(true);
      try {
        if (smartSearch && searchTerm.trim().length > 0) {
          const res = await aiService.search({
            q: searchTerm.trim(),
            category: category || undefined,
            min_price: minPrice || undefined,
            max_price: maxPrice || undefined,
            in_stock_only: inStockOnly || undefined,
            mode: "hybrid",
            limit: 24,
          });
          setProducts(res.data?.items || []);
          setTotalPages(1);
        } else {
          const res = await catalogService.searchProducts({
            title: searchTerm.trim() || undefined,
            categories: category || undefined,
            min_price: minPrice || undefined,
            max_price: maxPrice || undefined,
            page,
            limit: PAGE_LIMIT,
          });
          const items = res.data?.items || [];
          setProducts(inStockOnly ? items.filter((p) => Number(p.stock_quantity) > 0) : items);
          setTotalPages(Math.max(1, Math.ceil((res.data?.total || 0) / PAGE_LIMIT)));
        }
      } catch (error) {
        toast.error("Could not load products", getErrorMessage(error));
      } finally {
        setLoading(false);
      }
    }, 280);

    return () => window.clearTimeout(handle);
  }, [smartSearch, searchTerm, category, minPrice, maxPrice, inStockOnly, page, toast]);

  const sortedProducts = useMemo(() => {
    const arr = [...products];
    if (sortBy === "price_asc") arr.sort((a, b) => a.price - b.price);
    else if (sortBy === "price_desc") arr.sort((a, b) => b.price - a.price);
    else if (sortBy === "rating") {
      arr.sort((a, b) => getProductMeta(b).rating - getProductMeta(a).rating);
    }
    return arr;
  }, [products, sortBy]);

  const resetFilters = () => {
    setSearchTerm("");
    setCategory("");
    setMinPrice("");
    setMaxPrice("");
    setInStockOnly(false);
    setSortBy("featured");
    setPage(1);
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
            NexCart Catalog
          </p>
          <h1 className="mt-1 text-3xl font-black tracking-tight text-slate-950">
            {category || "All Products"}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {loading ? "Updating catalog..." : `Showing ${sortedProducts.length} product${sortedProducts.length === 1 ? "" : "s"}`}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setSmartSearch((v) => !v)}
          className={cn(
            "inline-flex w-fit items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition",
            smartSearch
              ? "border-emerald-300 bg-emerald-50 text-emerald-800"
              : "border-slate-200 bg-white text-slate-600"
          )}
        >
          <Sparkles className="h-3.5 w-3.5" />
          Smart Search: {smartSearch ? "ON" : "OFF"}
        </button>
      </div>

      {/* Category Filter Pills */}
      <div className="no-scrollbar mb-5 flex gap-2 overflow-x-auto pb-1">
        <button
          type="button"
          onClick={() => {
            setCategory("");
            setPage(1);
          }}
          className={cn(
            "shrink-0 rounded-full border px-4 py-1.5 text-xs font-semibold transition",
            !category
              ? "border-slate-950 bg-slate-950 text-white"
              : "border-slate-200 bg-white text-slate-600 hover:border-slate-400"
          )}
        >
          All
        </button>
        {categories.map((cat) => (
          <button
            key={cat.id}
            type="button"
            onClick={() => {
              setCategory(cat.name);
              setPage(1);
            }}
            className={cn(
              "shrink-0 rounded-full border px-4 py-1.5 text-xs font-semibold transition",
              category === cat.name
                ? "border-slate-950 bg-slate-950 text-white"
                : "border-slate-200 bg-white text-slate-600 hover:border-slate-400"
            )}
          >
            {cat.name}
          </button>
        ))}
      </div>

      {/* Search & Controls Bar */}
      <div className="mb-8 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="grid gap-3 md:grid-cols-[1.6fr_0.65fr_0.65fr_0.85fr_auto] md:items-center">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(1);
              }}
              placeholder={
                smartSearch
                  ? "Describe what you need (e.g. quiet headphones for travel)..."
                  : "Search product titles..."
              }
              className="h-10 w-full rounded-xl border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-600/15"
            />
          </div>

          <input
            type="number"
            min="0"
            value={minPrice}
            onChange={(e) => {
              setMinPrice(e.target.value);
              setPage(1);
            }}
            placeholder="Min ₹"
            aria-label="Minimum price"
            className="h-10 rounded-xl border border-slate-200 bg-slate-50 px-3 text-sm text-slate-900 focus:border-emerald-600 focus:bg-white focus:outline-none"
          />

          <input
            type="number"
            min="0"
            value={maxPrice}
            onChange={(e) => {
              setMaxPrice(e.target.value);
              setPage(1);
            }}
            placeholder="Max ₹"
            aria-label="Maximum price"
            className="h-10 rounded-xl border border-slate-200 bg-slate-50 px-3 text-sm text-slate-900 focus:border-emerald-600 focus:bg-white focus:outline-none"
          />

          <div className="relative">
            <SlidersHorizontal className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              aria-label="Sort products"
              className="h-10 w-full rounded-xl border border-slate-200 bg-slate-50 pl-8 pr-3 text-sm font-medium text-slate-800 focus:border-emerald-600 focus:bg-white focus:outline-none"
            >
              <option value="featured">Sort: Featured</option>
              <option value="price_asc">Price: Low to High</option>
              <option value="price_desc">Price: High to Low</option>
              <option value="rating">Top Rated</option>
            </select>
          </div>

          <Button type="button" variant="secondary" size="sm" onClick={resetFilters} className="h-10 rounded-xl">
            Reset
          </Button>
        </div>

        <label className="mt-3 inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-600">
          <input
            type="checkbox"
            checked={inStockOnly}
            onChange={(e) => setInStockOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
          />
          In stock only
        </label>
      </div>

      {/* Product Grid */}
      {loading ? (
        <ProductGridSkeleton count={12} />
      ) : sortedProducts.length === 0 ? (
        <EmptyState
          title="No products match those filters"
          description="Try widening your price range, clearing the category, or searching with a different phrase."
          action={
            <Button type="button" className="mt-5 rounded-full" variant="secondary" onClick={resetFilters}>
              Clear filters
            </Button>
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {sortedProducts.map((product) => (
              <ProductCard
                key={product.id}
                product={product}
                badgeText={
                  smartSearch && searchTerm.trim() && product.match_pct
                    ? `${product.match_pct}% match`
                    : null
                }
              />
            ))}
          </div>

          {!(smartSearch && searchTerm.trim()) && totalPages > 1 && (
            <div className="mt-10 flex items-center justify-center gap-3">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="rounded-full px-5"
                disabled={page === 1 || loading}
                onClick={() => setPage((c) => Math.max(1, c - 1))}
              >
                Previous
              </Button>
              <span className="text-sm font-medium text-slate-600">
                Page {page} of {totalPages}
              </span>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="rounded-full px-5"
                disabled={page === totalPages || loading}
                onClick={() => setPage((c) => Math.min(totalPages, c + 1))}
              >
                Next
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
