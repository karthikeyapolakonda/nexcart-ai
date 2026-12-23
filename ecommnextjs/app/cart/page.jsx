"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { cartService } from "@/lib/services";
import { formatCurrency, getErrorMessage } from "@/lib/utils";

const CartPage = () => {
  const [cart, setCart] = useState(null);
  const [loading, setLoading] = useState(true);
  const [updatingItemId, setUpdatingItemId] = useState(null);
  const router = useRouter();
  const toast = useToast();
  const { user, loading: authLoading } = useAuth();

  const fetchCart = async () => {
    setLoading(true);
    try {
      const res = await cartService.getCart();
      setCart(res.data);
    } catch (error) {
      toast.error("Could not load cart", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!authLoading) {
      if (!user) {
        router.push("/login?redirect=/cart");
      } else {
        fetchCart();
      }
    }
  }, [authLoading, user]);

  const updateCart = async (itemId, action) => {
    setUpdatingItemId(itemId);
    try {
      await action();
      await fetchCart();
    } catch (error) {
      toast.error("Cart update failed", getErrorMessage(error));
    } finally {
      setUpdatingItemId(null);
    }
  };

  if (loading || authLoading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="h-8 w-48 animate-pulse rounded bg-slate-200" />
        <div className="mt-6 space-y-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-28 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      </div>
    );
  }

  if (!cart || cart.items.length === 0) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          title="Your cart is empty"
          description="Add a few products from the catalog and they will appear here for review."
          actionHref="/product"
          actionLabel="Shop products"
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <PageHeader
        eyebrow="Checkout preparation"
        title="Cart"
        description="Review items, update quantities, and continue to checkout when everything looks right."
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          {cart.items.map((item) => (
            <Card key={item.id}>
              <CardContent className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-base font-semibold text-slate-950">{item.product_title}</h2>
                  <p className="mt-1 text-sm text-slate-500">
                    {formatCurrency(item.price)} x {item.quantity}
                  </p>
                  <p className="mt-2 text-sm font-semibold text-slate-900">
                    Line total: {formatCurrency(item.total)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <div className="inline-flex items-center rounded-md border border-slate-200">
                    <button
                      type="button"
                      onClick={() => updateCart(item.id, () => cartService.decrease(item.product_id))}
                      className="h-10 w-10 text-lg font-semibold text-slate-700 hover:bg-slate-50"
                      disabled={Boolean(updatingItemId)}
                      aria-label={`Decrease ${item.product_title}`}
                    >
                      -
                    </button>
                    <span className="min-w-10 text-center text-sm font-semibold">{item.quantity}</span>
                    <button
                      type="button"
                      onClick={() => updateCart(item.id, () => cartService.increase(item.product_id))}
                      className="h-10 w-10 text-lg font-semibold text-slate-700 hover:bg-slate-50"
                      disabled={Boolean(updatingItemId)}
                      aria-label={`Increase ${item.product_title}`}
                    >
                      +
                    </button>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => updateCart(item.id, () => cartService.remove(item.id))}
                    disabled={Boolean(updatingItemId)}
                  >
                    Remove
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <aside className="h-fit rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold text-slate-950">Order summary</h2>
          <div className="mt-4 space-y-3 text-sm text-slate-600">
            <div className="flex justify-between">
              <span>Items</span>
              <span>{cart.total_quantity}</span>
            </div>
            <div className="flex justify-between border-t border-slate-100 pt-3 text-base font-bold text-slate-950">
              <span>Total</span>
              <span>{formatCurrency(cart.total_price)}</span>
            </div>
          </div>
          <Button type="button" className="mt-5 w-full" onClick={() => router.push("/checkout")}>
            Continue to checkout
          </Button>
          <Button href="/product" variant="secondary" className="mt-3 w-full">
            Keep shopping
          </Button>
        </aside>
      </div>
    </div>
  );
};

export default CartPage;
