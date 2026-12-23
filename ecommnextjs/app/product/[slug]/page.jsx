"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  CheckCircle2,
  Heart,
  MessageCircle,
  Minus,
  Plus,
  RotateCcw,
  ShieldCheck,
  ShoppingBag,
  Star,
  Truck,
} from "lucide-react";
import ProductCard from "@/components/ProductCard";
import { useChatUI } from "@/components/ai/ChatContext";
import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { useStorefront } from "@/context/StorefrontContext";
import { aiService } from "@/lib/ai";
import { catalogService } from "@/lib/services";
import { getEstimatedDelivery, getProductMeta } from "@/lib/storefront";
import { cn, formatCurrency, getErrorMessage, getProductImageUrl } from "@/lib/utils";

export default function ProductDetailPage() {
  const { slug } = useParams();
  const [product, setProduct] = useState(null);
  const [similar, setSimilar] = useState([]);
  const [loading, setLoading] = useState(true);
  const [quantity, setQuantity] = useState(1);
  const [adding, setAdding] = useState(false);

  const { user } = useAuth();
  const { openAssistant } = useChatUI();
  const { quickAddToCart, toggleWishlist, isWishlisted, recordViewed, recentlyViewed } =
    useStorefront();
  const router = useRouter();
  const toast = useToast();

  useEffect(() => {
    let cancelled = false;
    async function fetchProduct() {
      setLoading(true);
      try {
        const res = await catalogService.getProduct(slug);
        if (!cancelled) {
          setProduct(res.data);
          recordViewed(res.data);
        }
        try {
          const simRes = await aiService.similarProducts(slug, 4);
          if (!cancelled) setSimilar(simRes.data?.items || []);
        } catch {
          if (!cancelled) setSimilar([]);
        }
      } catch (error) {
        toast.error("Could not load product", getErrorMessage(error, "Product not found."));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    if (slug) fetchProduct();
    return () => {
      cancelled = true;
    };
  }, [slug, toast, recordViewed]);

  const meta = useMemo(() => (product ? getProductMeta(product) : null), [product]);
  const deliveryWindow = useMemo(() => getEstimatedDelivery(), []);
  const saved = product ? isWishlisted(product.id) : false;

  const handleAddToCart = async () => {
    if (!user) {
      router.push(`/login?redirect=/product/${product.slug}`);
      return;
    }
    setAdding(true);
    try {
      await quickAddToCart(product, quantity);
    } catch (error) {
      toast.error("Could not add to bag", getErrorMessage(error));
    } finally {
      setAdding(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="grid gap-10 lg:grid-cols-2">
          <div className="aspect-[4/3] animate-pulse rounded-3xl bg-slate-200" />
          <div className="space-y-4">
            <div className="h-5 w-32 animate-pulse rounded bg-slate-200" />
            <div className="h-10 w-3/4 animate-pulse rounded bg-slate-200" />
            <div className="h-24 animate-pulse rounded bg-slate-200" />
            <div className="h-12 w-48 animate-pulse rounded bg-slate-200" />
          </div>
        </div>
      </div>
    );
  }

  if (!product) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          title="Product not found"
          description="This item may have been removed from the catalog."
          actionHref="/product"
          actionLabel="Back to shop"
        />
      </div>
    );
  }

  const stock = Number(product.stock_quantity || 0);
  const otherRecent = recentlyViewed.filter((p) => p.id !== product.id).slice(0, 4);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="mb-6 flex items-center gap-2 text-xs text-slate-500">
        <Link href="/" className="hover:text-slate-900">Home</Link>
        <span>/</span>
        <Link href="/product" className="hover:text-slate-900">Shop</Link>
        {product.categories?.[0] && (
          <>
            <span>/</span>
            <Link
              href={`/product?category=${encodeURIComponent(product.categories[0].name)}`}
              className="hover:text-slate-900"
            >
              {product.categories[0].name}
            </Link>
          </>
        )}
        <span>/</span>
        <span className="truncate font-medium text-slate-900">{product.title}</span>
      </nav>

      {/* Main Split */}
      <div className="grid gap-10 lg:grid-cols-[1.1fr_0.9fr]">
        {/* Studio Gallery Frame */}
        <div className="overflow-hidden rounded-3xl border border-slate-200/80 bg-[#f3f4f6] shadow-xs">
          <img
            src={getProductImageUrl(product.image_url)}
            alt={product.title}
            className="aspect-[4/3] w-full object-cover"
          />
        </div>

        {/* Buy Box */}
        <div className="flex flex-col space-y-6">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              {(product.categories || []).map((cat) => (
                <span
                  key={cat.id}
                  className="rounded-full bg-slate-100 px-3 py-1 text-[11px] font-semibold text-slate-700"
                >
                  {cat.name}
                </span>
              ))}
              {stock <= 0 ? (
                <span className="rounded-full bg-rose-100 px-3 py-1 text-[11px] font-bold text-rose-700">
                  Sold out
                </span>
              ) : stock <= 5 ? (
                <span className="rounded-full bg-amber-100 px-3 py-1 text-[11px] font-bold text-amber-800">
                  Only {stock} left in stock
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-semibold text-emerald-800">
                  <CheckCircle2 className="h-3.5 w-3.5" /> In stock ({stock} ready)
                </span>
              )}
            </div>

            <h1 className="text-3xl font-black tracking-tight text-slate-950 sm:text-4xl">
              {product.title}
            </h1>

            <div className="mt-3 flex items-center gap-2 text-sm">
              <div className="flex items-center gap-0.5 text-amber-400">
                {[1, 2, 3, 4, 5].map((s) => (
                  <Star key={s} className="h-4 w-4 fill-amber-400" />
                ))}
              </div>
              <span className="font-bold text-slate-900">{meta?.rating}</span>
              <span className="text-slate-400">({meta?.reviewCount} verified reviews)</span>
            </div>

            <div className="mt-5 flex items-baseline gap-3">
              <span className="text-3xl font-black text-slate-950">
                {formatCurrency(product.price)}
              </span>
              {meta?.mrp && (
                <>
                  <span className="text-lg text-slate-400 line-through">
                    {formatCurrency(meta.mrp)}
                  </span>
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                    Save {meta.discountPct}%
                  </span>
                </>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-500">Inclusive of all taxes</p>

            <p className="mt-5 text-[15px] leading-7 text-slate-600">{product.description}</p>
          </div>

          {/* Quantity + Actions */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-slate-900">Quantity</span>
              <div className="inline-flex items-center rounded-xl border border-slate-200 bg-slate-50">
                <button
                  type="button"
                  onClick={() => setQuantity((v) => Math.max(1, v - 1))}
                  disabled={quantity <= 1}
                  aria-label="Decrease quantity"
                  className="flex h-10 w-10 items-center justify-center text-slate-700 hover:text-slate-950 disabled:opacity-40"
                >
                  <Minus className="h-4 w-4" />
                </button>
                <span className="min-w-10 text-center text-sm font-bold">{quantity}</span>
                <button
                  type="button"
                  onClick={() => setQuantity((v) => Math.min(stock || v + 1, v + 1))}
                  disabled={stock > 0 && quantity >= stock}
                  aria-label="Increase quantity"
                  className="flex h-10 w-10 items-center justify-center text-slate-700 hover:text-slate-950 disabled:opacity-40"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex gap-2.5">
              <Button
                type="button"
                variant="accent"
                size="lg"
                className="flex-1 rounded-xl"
                onClick={handleAddToCart}
                disabled={adding || stock <= 0}
              >
                <ShoppingBag className="h-4 w-4" />
                {adding ? "Adding..." : stock <= 0 ? "Out of stock" : "Add to bag"}
              </Button>
              <button
                type="button"
                onClick={() => toggleWishlist(product)}
                aria-label="Save product"
                className={cn(
                  "flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border transition",
                  saved
                    ? "border-rose-200 bg-rose-50 text-rose-600"
                    : "border-slate-200 bg-white text-slate-600 hover:border-slate-400"
                )}
              >
                <Heart className={cn("h-5 w-5", saved && "fill-rose-500")} />
              </button>
            </div>

            <Button
              type="button"
              variant="secondary"
              className="w-full rounded-xl"
              onClick={() =>
                openAssistant({
                  productSlug: product.slug,
                  prompt: `Tell me whether ${product.title} is right for me, compare it with a similar alternative, and share its warranty policy.`,
                })
              }
            >
              <MessageCircle className="h-4 w-4 text-emerald-600" />
              Ask Assistant about this product
            </Button>
          </div>

          {/* Delivery & Protection Guarantees */}
          <div className="grid gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700 sm:grid-cols-3">
            <div className="flex items-start gap-2">
              <Truck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <p className="font-bold text-slate-900">Delivery by {deliveryWindow}</p>
                <p className="text-slate-500">{product.price >= 999 ? "Free express shipping" : "₹99 flat shipping"}</p>
              </div>
            </div>
            <div className="flex items-start gap-2">
              <RotateCcw className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <p className="font-bold text-slate-900">14-day returns</p>
                <p className="text-slate-500">Easy pickup & refund</p>
              </div>
            </div>
            <div className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <p className="font-bold text-slate-900">Brand warranty</p>
                <p className="text-slate-500">Digital invoice included</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* You Might Also Like */}
      {similar.length > 0 && (
        <section className="mt-16 border-t border-slate-200 pt-12">
          <div className="mb-6">
            <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
              Recommended for you
            </p>
            <h2 className="mt-1 text-2xl font-black tracking-tight text-slate-950">
              Similar products
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {similar.map((item) => (
              <ProductCard key={item.id} product={item} compact />
            ))}
          </div>
        </section>
      )}

      {/* Recently Viewed */}
      {otherRecent.length > 0 && (
        <section className="mt-14 border-t border-slate-200 pt-10">
          <h2 className="mb-6 text-xl font-black tracking-tight text-slate-950">
            Recently viewed
          </h2>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {otherRecent.map((item) => (
              <ProductCard key={item.id} product={item} compact />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
