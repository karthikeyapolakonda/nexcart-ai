"use client";

import { useEffect, useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import Badge from "@/components/ui/Badge";
import { useAuth } from "@/context/AuthContext";
import { addressService, orderService, paymentService } from "@/lib/services";
import { formatCurrency, formatDateTime, getErrorMessage } from "@/lib/utils";
import { useToast } from "@/components/providers/ToastProvider";

export default function Dashboard() {
  const { user } = useAuth();
  const toast = useToast();
  const [orders, setOrders] = useState([]);
  const [addresses, setAddresses] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function fetchOverview() {
      setLoading(true);
      try {
        const [ordersRes, addressesRes, paymentsRes] = await Promise.all([
          orderService.listMine(),
          addressService.list(),
          paymentService.listMine(),
        ]);
        if (!cancelled) {
          setOrders(ordersRes.data || []);
          setAddresses(addressesRes.data || []);
          setPayments(paymentsRes.data || []);
        }
      } catch (error) {
        toast.error("Could not load account", getErrorMessage(error));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    fetchOverview();
    return () => {
      cancelled = true;
    };
  }, [toast]);

  const latestOrder = orders[orders.length - 1];
  const paidPayments = payments.filter((payment) => payment.is_paid);

  return (
    <div>
      <PageHeader
        eyebrow="Customer account"
        title="Overview"
        description={`Signed in as ${user?.email || "your account"}. Track orders, addresses, payments, and account security from here.`}
        actions={user?.is_admin && <Button href="/admin/dashboard" variant="secondary">Admin workspace</Button>}
      />

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-32 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Card>
              <CardContent>
                <p className="text-sm font-medium text-slate-500">Orders</p>
                <p className="mt-2 text-3xl font-black text-slate-950">{orders.length}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent>
                <p className="text-sm font-medium text-slate-500">Saved addresses</p>
                <p className="mt-2 text-3xl font-black text-slate-950">{addresses.length}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent>
                <p className="text-sm font-medium text-slate-500">Successful payments</p>
                <p className="mt-2 text-3xl font-black text-slate-950">{paidPayments.length}</p>
              </CardContent>
            </Card>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
            {latestOrder ? (
              <Card>
                <CardContent>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="text-sm font-medium text-slate-500">Latest order</p>
                      <h2 className="mt-1 text-xl font-bold text-slate-950">Order #{latestOrder.id}</h2>
                      <p className="mt-1 text-sm text-slate-500">{formatDateTime(latestOrder.created_at)}</p>
                    </div>
                    <Badge status={latestOrder.shipping_status?.status || latestOrder.status} />
                  </div>
                  <p className="mt-4 text-2xl font-black text-slate-950">{formatCurrency(latestOrder.total_price)}</p>
                  <Button href={`/user/order/${latestOrder.id}`} className="mt-5">
                    View order
                  </Button>
                </CardContent>
              </Card>
            ) : (
              <EmptyState
                title="No orders yet"
                description="Your first order will appear here after checkout."
                actionHref="/product"
                actionLabel="Start shopping"
              />
            )}

            <Card>
              <CardContent className="space-y-3">
                <h2 className="text-lg font-bold text-slate-950">Quick actions</h2>
                <Button href="/user/address/create" variant="secondary" className="w-full">Add address</Button>
                <Button href="/user/order" variant="secondary" className="w-full">Order history</Button>
                <Button href="/user/security" variant="secondary" className="w-full">Security settings</Button>
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
