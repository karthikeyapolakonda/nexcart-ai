"use client";

import { useEffect, useMemo, useState } from "react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import ConfirmButton from "@/components/ui/ConfirmButton";
import EmptyState from "@/components/ui/EmptyState";
import FormField, { inputClasses } from "@/components/ui/FormField";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { orderService } from "@/lib/services";
import { formatCurrency, formatDateTime, getErrorMessage } from "@/lib/utils";

export default function OrdersPage() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const toast = useToast();

  const fetchOrders = async () => {
    setLoading(true);
    try {
      const res = await orderService.listMine();
      setOrders(res.data || []);
    } catch (error) {
      toast.error("Could not load orders", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrders();
  }, []);

  const filteredOrders = useMemo(() => {
    return orders
      .filter((order) => !statusFilter || order.status === statusFilter || order.shipping_status?.status === statusFilter)
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }, [orders, statusFilter]);

  const cancelOrder = async (id) => {
    try {
      await orderService.cancel(id);
      toast.success("Order cancelled", `Order #${id} has been cancelled.`);
      await fetchOrders();
    } catch (error) {
      toast.error("Could not cancel order", getErrorMessage(error, "Only pending shipments can be cancelled."));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Orders"
        description="Review order history, shipping progress, and cancellable pending shipments."
      />

      <div className="mb-5 max-w-xs">
        <FormField id="order-status" label="Filter by status">
          <select
            id="order-status"
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className={inputClasses()}
          >
            <option value="">All statuses</option>
            <option value="confirmed">Confirmed</option>
            <option value="pending">Shipping pending</option>
            <option value="processing">Processing</option>
            <option value="shipped">Shipped</option>
            <option value="delivered">Delivered</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </FormField>
      </div>

      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-48 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : filteredOrders.length === 0 ? (
        <EmptyState
          title="No orders found"
          description={orders.length ? "No orders match this filter." : "Place your first order from the product catalog."}
          actionHref="/product"
          actionLabel="Shop products"
        />
      ) : (
        <div className="space-y-4">
          {filteredOrders.map((order) => (
            <Card key={order.id}>
              <CardContent>
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 className="text-xl font-bold text-slate-950">Order #{order.id}</h2>
                    <p className="mt-1 text-sm text-slate-500">{formatDateTime(order.created_at)}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Badge status={order.status} />
                    <Badge status={order.shipping_status?.status}>{order.shipping_status?.status || "Shipping unknown"}</Badge>
                  </div>
                </div>

                <div className="mt-5 grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
                  <div className="space-y-2 text-sm text-slate-600">
                    <p className="font-semibold text-slate-950">Ships to {order.shipping_address?.name}</p>
                    <p>
                      {order.shipping_address?.address_line1}
                      {order.shipping_address?.address_line2 ? `, ${order.shipping_address.address_line2}` : ""}
                    </p>
                    <p>
                      {order.shipping_address?.city}, {order.shipping_address?.state} - {order.shipping_address?.pin_code}
                    </p>
                  </div>
                  <div className="text-left md:text-right">
                    <p className="text-sm text-slate-500">Total</p>
                    <p className="text-2xl font-black text-slate-950">{formatCurrency(order.total_price)}</p>
                  </div>
                </div>

                <div className="mt-5 flex flex-wrap gap-2">
                  <Button href={`/user/order/${order.id}`} variant="secondary" size="sm">
                    View details
                  </Button>
                  {order.shipping_status?.status === "pending" && (
                    <ConfirmButton
                      confirmTitle="Cancel order?"
                      confirmDescription="Only pending shipments can be cancelled. This action cannot be undone."
                      onConfirm={() => cancelOrder(order.id)}
                    >
                      Cancel order
                    </ConfirmButton>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
