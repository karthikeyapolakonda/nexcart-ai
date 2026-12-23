"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent, CardHeader } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { addressService, cartService, orderService } from "@/lib/services";
import { cn, formatCurrency, getErrorMessage } from "@/lib/utils";

const CheckoutPage = () => {
  const [cart, setCart] = useState(null);
  const [addresses, setAddresses] = useState([]);
  const [selectedAddressId, setSelectedAddressId] = useState(null);
  const [simulateSuccess, setSimulateSuccess] = useState(true);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const { user, loading: authLoading } = useAuth();
  const router = useRouter();
  const toast = useToast();

  const fetchCartAndAddresses = async () => {
    setLoading(true);
    try {
      const [cartRes, addrRes] = await Promise.all([
        cartService.getCart(),
        addressService.list(),
      ]);
      setCart(cartRes.data);
      setAddresses(addrRes.data || []);
      if ((addrRes.data || []).length > 0) setSelectedAddressId(addrRes.data[0].id);
    } catch (error) {
      toast.error("Could not load checkout", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  const handleCheckout = async () => {
    if (!selectedAddressId) {
      toast.error("Choose a shipping address", "Add or select an address before placing the order.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await orderService.checkout({
        amount: cart.total_price,
        shipping_address_id: selectedAddressId,
        gateway: "mock",
        simulate_success: simulateSuccess,
      });
      toast.success("Order placed", `Order #${res.data.id} is confirmed.`);
      router.push(`/user/order/${res.data.id}?placed=1`);
    } catch (error) {
      toast.error("Checkout failed", getErrorMessage(error, "Please review your cart and try again."));
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    if (!authLoading) {
      if (!user) {
        router.push("/login?redirect=/checkout");
      } else {
        fetchCartAndAddresses();
      }
    }
  }, [authLoading, user]);

  if (loading || authLoading) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="h-8 w-56 animate-pulse rounded bg-slate-200" />
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="h-80 animate-pulse rounded-lg bg-slate-200" />
          <div className="h-80 animate-pulse rounded-lg bg-slate-200" />
        </div>
      </div>
    );
  }

  if (!cart || cart.items.length === 0) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          title="Your cart is empty"
          description="Add products before opening checkout."
          actionHref="/product"
          actionLabel="Shop products"
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
      <PageHeader
        eyebrow="Secure checkout"
        title="Checkout"
        description="Select a saved shipping address and complete the simulated payment flow supported by the backend."
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_420px]">
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-950">Shipping address</h2>
                <p className="mt-1 text-sm text-slate-500">Choose where this order should be delivered.</p>
              </div>
              <Button href="/user/address/create" variant="secondary" size="sm">
                Add address
              </Button>
            </CardHeader>
            <CardContent>
              {addresses.length === 0 ? (
                <EmptyState
                  title="No saved addresses"
                  description="Add a shipping address to continue checkout."
                  actionHref="/user/address/create"
                  actionLabel="Add address"
                />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {addresses.map((addr) => (
                    <label
                      key={addr.id}
                      className={cn(
                        "relative block rounded-lg border bg-white p-4 transition focus-within:ring-2 focus-within:ring-slate-400",
                        selectedAddressId === addr.id
                          ? "border-slate-950 ring-1 ring-slate-950"
                          : "border-slate-200 hover:border-slate-300"
                      )}
                    >
                      <input
                        type="radio"
                        name="shipping"
                        value={addr.id}
                        checked={selectedAddressId === addr.id}
                        onChange={() => setSelectedAddressId(addr.id)}
                        className="sr-only"
                      />
                      <span className="flex items-start justify-between gap-3">
                        <span className="space-y-1 text-sm text-slate-600">
                          <span className="block font-semibold text-slate-950">{addr.name}</span>
                          <span className="block">{addr.address_line1}</span>
                          {addr.address_line2 && <span className="block">{addr.address_line2}</span>}
                          <span className="block">
                            {addr.city}, {addr.state} - {addr.pin_code}
                          </span>
                          <span className="block">{addr.country}</span>
                        </span>
                        {selectedAddressId === addr.id && <Badge status="success">Selected</Badge>}
                      </span>
                    </label>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <h2 className="text-lg font-bold text-slate-950">Payment</h2>
              <p className="mt-1 text-sm text-slate-500">Complete payment through the available simulator.</p>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
                <input
                  type="radio"
                  name="gateway"
                  checked
                  readOnly
                  className="mt-1"
                />
                <span>
                  <span className="block text-sm font-semibold text-emerald-950">Mock payment gateway</span>
                  <span className="mt-1 block text-sm leading-6 text-emerald-800">
                    Uses the existing backend payment simulator.
                  </span>
                </span>
              </label>
              <label className="flex items-center gap-3 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={!simulateSuccess}
                  onChange={(event) => setSimulateSuccess(!event.target.checked)}
                  className="h-4 w-4 rounded border-slate-300"
                />
                Test failed-payment error handling
              </label>
            </CardContent>
          </Card>
        </div>

        <aside className="h-fit rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold text-slate-950">Order summary</h2>
          <div className="mt-4 divide-y divide-slate-100">
            {cart.items.map((item) => (
              <div key={item.id} className="flex gap-3 py-3">
                <div className="flex-1">
                  <p className="text-sm font-semibold text-slate-950">{item.product_title}</p>
                  <p className="mt-1 text-sm text-slate-500">
                    {formatCurrency(item.price)} x {item.quantity}
                  </p>
                </div>
                <p className="text-sm font-semibold text-slate-950">{formatCurrency(item.total)}</p>
              </div>
            ))}
          </div>

          <div className="mt-4 border-t border-slate-100 pt-4">
            <div className="flex justify-between text-base font-bold text-slate-950">
              <span>Total</span>
              <span>{formatCurrency(cart.total_price)}</span>
            </div>
          </div>

          <Button
            type="button"
            className="mt-5 w-full"
            onClick={handleCheckout}
            disabled={submitting || addresses.length === 0}
          >
            {submitting ? "Placing order..." : "Place order"}
          </Button>
          <p className="mt-3 text-center text-xs text-slate-500">
            Need to adjust items? <Link className="font-semibold text-slate-900 hover:underline" href="/cart">Return to cart</Link>
          </p>
        </aside>
      </div>
    </div>
  );
};

export default CheckoutPage;
