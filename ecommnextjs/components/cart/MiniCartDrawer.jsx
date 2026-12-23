"use client";

import Link from "next/link";
import { useEffect } from "react";
import { CheckCircle2, Heart, Minus, Plus, ShoppingBag, Trash2, Truck, X } from "lucide-react";
import Button from "@/components/ui/Button";
import { useAuth } from "@/context/AuthContext";
import { useStorefront } from "@/context/StorefrontContext";
import { cartService } from "@/lib/services";
import { cn, formatCurrency, getProductImageUrl } from "@/lib/utils";

const FREE_SHIPPING_THRESHOLD = 999;

export default function MiniCartDrawer() {
  const { user } = useAuth();
  const {
    cart,
    cartLoading,
    cartDrawerOpen,
    closeCartDrawer,
    updateCartItem,
    wishlist,
    wishlistOpen,
    setWishlistOpen,
    toggleWishlist,
    quickAddToCart,
  } = useStorefront();

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") {
        closeCartDrawer();
        setWishlistOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [closeCartDrawer, setWishlistOpen]);

  const subtotal = Number(cart?.total_price || 0);
  const remaining = Math.max(0, FREE_SHIPPING_THRESHOLD - subtotal);
  const progressPct = Math.min(100, (subtotal / FREE_SHIPPING_THRESHOLD) * 100);
  const isOpen = cartDrawerOpen || wishlistOpen;

  return (
    <>
      {/* Backdrop */}
      <div
        onClick={() => {
          closeCartDrawer();
          setWishlistOpen(false);
        }}
        className={cn(
          "fixed inset-0 z-[80] bg-slate-950/40 backdrop-blur-[2px] transition-opacity duration-300",
          isOpen ? "opacity-100" : "pointer-events-none opacity-0"
        )}
      />

      {/* Cart Drawer */}
      <aside
        aria-label="Shopping bag"
        className={cn(
          "fixed inset-y-0 right-0 z-[85] flex w-full max-w-[420px] flex-col bg-white shadow-2xl transition-transform duration-300 ease-out",
          cartDrawerOpen ? "translate-x-0" : "pointer-events-none translate-x-full"
        )}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <ShoppingBag className="h-5 w-5 text-slate-900" />
            <h2 className="text-base font-bold text-slate-950">
              Your Bag <span className="font-medium text-slate-500">({cart?.total_quantity || 0})</span>
            </h2>
          </div>
          <button
            type="button"
            onClick={closeCartDrawer}
            aria-label="Close bag"
            className="rounded-full p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Free Shipping Live Progress */}
        {user && (
          <div className="border-b border-slate-100 bg-slate-50 px-5 py-3">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-700">
              {remaining <= 0 ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span className="text-emerald-800">You&apos;ve unlocked <strong>Free Express Shipping</strong></span>
                </>
              ) : (
                <>
                  <Truck className="h-4 w-4 text-slate-500" />
                  <span>Add <strong>{formatCurrency(remaining)}</strong> more for Free Express Shipping</span>
                </>
              )}
            </div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-500"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {!user ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
                <ShoppingBag className="h-5 w-5" />
              </div>
              <p className="text-sm font-semibold text-slate-900">Sign in to view your bag</p>
              <p className="mt-1 max-w-xs text-xs text-slate-500">
                Your saved cart syncs across desktop and mobile automatically.
              </p>
              <Button href="/login?redirect=/cart" className="mt-4" size="sm" onClick={closeCartDrawer}>
                Sign in
              </Button>
            </div>
          ) : cartLoading && (!cart.items || cart.items.length === 0) ? (
            <div className="space-y-3">
              {[1, 2].map((i) => (
                <div key={i} className="h-20 animate-pulse rounded-xl bg-slate-100" />
              ))}
            </div>
          ) : !cart.items || cart.items.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                <ShoppingBag className="h-5 w-5" />
              </div>
              <p className="text-sm font-semibold text-slate-900">Your bag is empty</p>
              <p className="mt-1 max-w-xs text-xs text-slate-500">
                Explore curated audio, workspace gear, smart home essentials, and more.
              </p>
              <Button href="/product" className="mt-4" size="sm" onClick={closeCartDrawer}>
                Shop catalog
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              {cart.items.map((item) => (
                <div key={item.id} className="flex gap-3 rounded-xl border border-slate-100 bg-white p-3 shadow-xs">
                  <div className="flex-1 min-w-0">
                    <p className="line-clamp-1 text-sm font-semibold text-slate-950">{item.product_title}</p>
                    <p className="mt-0.5 text-xs text-slate-500">{formatCurrency(item.price)} each</p>
                    <div className="mt-2.5 flex items-center gap-2">
                      <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50">
                        <button
                          type="button"
                          onClick={() => updateCartItem(() => cartService.decrease(item.product_id))}
                          aria-label={`Decrease ${item.product_title}`}
                          className="flex h-7 w-7 items-center justify-center text-slate-600 hover:text-slate-950"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="min-w-6 text-center text-xs font-bold text-slate-950">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          onClick={() => updateCartItem(() => cartService.increase(item.product_id))}
                          aria-label={`Increase ${item.product_title}`}
                          className="flex h-7 w-7 items-center justify-center text-slate-600 hover:text-slate-950"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={() => updateCartItem(() => cartService.remove(item.id))}
                        aria-label={`Remove ${item.product_title}`}
                        className="rounded p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="shrink-0 text-sm font-bold text-slate-950">
                    {formatCurrency(item.total)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>

        {user && cart.items && cart.items.length > 0 && (
          <div className="border-t border-slate-100 bg-white px-5 py-4 space-y-3">
            <div className="flex items-center justify-between text-sm">
              <span className="text-slate-600">Subtotal</span>
              <span className="text-lg font-black text-slate-950">{formatCurrency(subtotal)}</span>
            </div>
            <p className="text-[11px] text-slate-400">Taxes included · Dispatch within 24 business hours</p>
            <div className="grid grid-cols-2 gap-2">
              <Button href="/cart" variant="secondary" onClick={closeCartDrawer}>
                Full bag
              </Button>
              <Button href="/checkout" variant="accent" onClick={closeCartDrawer}>
                Checkout
              </Button>
            </div>
          </div>
        )}
      </aside>

      {/* Wishlist Drawer */}
      <aside
        aria-label="Saved items"
        className={cn(
          "fixed inset-y-0 right-0 z-[85] flex w-full max-w-[400px] flex-col bg-white shadow-2xl transition-transform duration-300 ease-out",
          wishlistOpen ? "translate-x-0" : "pointer-events-none translate-x-full"
        )}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Heart className="h-5 w-5 text-rose-500" />
            <h2 className="text-base font-bold text-slate-950">
              Saved Items <span className="font-medium text-slate-500">({wishlist.length})</span>
            </h2>
          </div>
          <button
            type="button"
            onClick={() => setWishlistOpen(false)}
            aria-label="Close saved items"
            className="rounded-full p-1.5 text-slate-500 transition hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {wishlist.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <Heart className="mb-3 h-8 w-8 text-slate-300" />
              <p className="text-sm font-semibold text-slate-900">Nothing saved yet</p>
              <p className="mt-1 text-xs text-slate-500">Tap the heart on any product to bookmark it here.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {wishlist.map((item) => (
                <div key={item.id} className="flex gap-3 rounded-xl border border-slate-100 p-2.5">
                  <Link
                    href={`/product/${item.slug}`}
                    onClick={() => setWishlistOpen(false)}
                    className="h-16 w-20 shrink-0 overflow-hidden rounded-lg bg-slate-100"
                  >
                    <img src={getProductImageUrl(item.image_url)} alt={item.title} className="h-full w-full object-cover" />
                  </Link>
                  <div className="min-w-0 flex-1">
                    <Link
                      href={`/product/${item.slug}`}
                      onClick={() => setWishlistOpen(false)}
                      className="line-clamp-1 text-xs font-bold text-slate-950 hover:text-emerald-700"
                    >
                      {item.title}
                    </Link>
                    <p className="mt-0.5 text-xs font-extrabold text-slate-900">{formatCurrency(item.price)}</p>
                    <div className="mt-2 flex gap-2">
                      <button
                        type="button"
                        disabled={item.stock_quantity <= 0 || !user}
                        onClick={() => {
                          setWishlistOpen(false);
                          quickAddToCart(item, 1);
                        }}
                        className="rounded-md bg-slate-950 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700 disabled:bg-slate-200 disabled:text-slate-500"
                      >
                        {item.stock_quantity <= 0 ? "Sold out" : user ? "Move to bag" : "Sign in to add"}
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleWishlist(item)}
                        className="rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
