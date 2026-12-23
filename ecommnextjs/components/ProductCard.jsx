"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Heart, Plus, Star } from "lucide-react";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { useStorefront } from "@/context/StorefrontContext";
import { getProductMeta } from "@/lib/storefront";
import { cn, formatCurrency, getErrorMessage, getProductImageUrl } from "@/lib/utils";

const ProductCard = ({ product, compact = false, badgeText = null }) => {
  const { user } = useAuth();
  const { quickAddToCart, toggleWishlist, isWishlisted } = useStorefront();
  const router = useRouter();
  const toast = useToast();
  const [adding, setAdding] = useState(false);

  const meta = getProductMeta(product);
  const saved = isWishlisted(product.id);
  const stock = Number(product.stock_quantity || 0);
  const isSoldOut = stock <= 0;
  const isLowStock = stock > 0 && stock <= 5;
  const categoryName = product.categories?.[0]?.name || "Featured";

  const handleAdd = async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (!user) {
      router.push(`/login?redirect=/product/${product.slug}`);
      return;
    }
    setAdding(true);
    try {
      await quickAddToCart(product, 1);
    } catch (error) {
      toast.error("Could not add item", getErrorMessage(error, "Please try again."));
    } finally {
      setAdding(false);
    }
  };

  const handleWish = (event) => {
    event.preventDefault();
    event.stopPropagation();
    toggleWishlist(product);
  };

  return (
    <article className="group flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white transition duration-300 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-xl hover:shadow-slate-900/5">
      <Link href={`/product/${product.slug}`} className="flex flex-1 flex-col">
        {/* Studio Image Frame */}
        <div className="relative aspect-[4/3] overflow-hidden bg-[#f3f4f6]">
          <img
            className="h-full w-full object-cover transition duration-500 ease-out group-hover:scale-105"
            src={getProductImageUrl(product.image_url)}
            alt={product.title}
            loading="lazy"
          />

          {/* Top-Left Status / Offer Badge */}
          <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
            {isSoldOut ? (
              <span className="rounded-full bg-slate-900/90 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-white">
                Sold out
              </span>
            ) : badgeText ? (
              <span className="rounded-full bg-slate-950/90 px-2.5 py-1 text-[10px] font-bold text-emerald-300 backdrop-blur">
                {badgeText}
              </span>
            ) : isLowStock ? (
              <span className="rounded-full bg-amber-500 px-2.5 py-1 text-[10px] font-bold text-white">
                Only {stock} left
              </span>
            ) : meta.discountPct >= 14 ? (
              <span className="rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-bold text-white">
                {meta.discountPct}% OFF
              </span>
            ) : meta.isBestseller ? (
              <span className="rounded-full bg-slate-950/85 px-2.5 py-1 text-[10px] font-bold text-white">
                Bestseller
              </span>
            ) : null}
          </div>

          {/* Wishlist Heart */}
          <button
            type="button"
            onClick={handleWish}
            aria-label={saved ? `Remove ${product.title} from saved` : `Save ${product.title}`}
            className={cn(
              "absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-white/90 shadow-sm backdrop-blur transition hover:scale-110",
              saved ? "text-rose-500" : "text-slate-500 hover:text-rose-500"
            )}
          >
            <Heart className={cn("h-4 w-4", saved && "fill-rose-500")} />
          </button>

          {/* Subtle Quick-Add Pill on Hover */}
          {!isSoldOut && (
            <button
              type="button"
              onClick={handleAdd}
              disabled={adding}
              aria-label={`Quick add ${product.title}`}
              className="absolute bottom-3 left-3 right-3 flex h-9 translate-y-2 items-center justify-center gap-1.5 rounded-xl bg-slate-950/90 text-xs font-semibold text-white opacity-0 shadow-lg backdrop-blur transition-all duration-200 hover:bg-emerald-700 group-hover:translate-y-0 group-hover:opacity-100 disabled:opacity-60"
            >
              <Plus className="h-3.5 w-3.5" />
              {adding ? "Adding..." : "Quick add"}
            </button>
          )}
        </div>

        {/* Content */}
        <div className={cn("flex flex-1 flex-col p-4", compact && "p-3.5")}>
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              {categoryName}
            </span>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700">
              <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
              {meta.rating}
              <span className="font-normal text-slate-400">({meta.reviewCount})</span>
            </span>
          </div>

          <h2 className="mt-1.5 line-clamp-2 text-[15px] font-semibold leading-snug text-slate-950 transition group-hover:text-emerald-800">
            {product.title}
          </h2>

          {!compact && (
            <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
              {product.description}
            </p>
          )}

          <div className="mt-auto flex items-end justify-between gap-2 pt-3">
            <div>
              <div className="flex items-baseline gap-2">
                <span className="text-lg font-extrabold tracking-tight text-slate-950">
                  {formatCurrency(product.price)}
                </span>
                {meta.mrp && (
                  <span className="text-xs text-slate-400 line-through">
                    {formatCurrency(meta.mrp)}
                  </span>
                )}
              </div>
              {meta.freeShipping && !isSoldOut && (
                <p className="text-[11px] font-medium text-emerald-700">Free express delivery</p>
              )}
            </div>

            <button
              type="button"
              onClick={handleAdd}
              disabled={adding || isSoldOut}
              aria-label={`Add ${product.title} to bag`}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-900 transition hover:border-slate-950 hover:bg-slate-950 hover:text-white disabled:opacity-40 sm:hidden"
            >
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </div>
      </Link>
    </article>
  );
};

export default ProductCard;
