"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent, CardHeader } from "@/components/ui/Card";
import ConfirmButton from "@/components/ui/ConfirmButton";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { orderService } from "@/lib/services";
import { formatCurrency, formatDateTime, getErrorMessage } from "@/lib/utils";

export default function OrderDetailPage() {
  const params = useParams();
  const [placed, setPlaced] = useState(false);
  const toast = useToast();
  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchOrder = async () => {
    setLoading(true);
    try {
      const res = await orderService.getMine(params.id);
      setOrder(res.data);
    } catch (error) {
      toast.error("Could not load order", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrder();
  }, [params.id]);

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    setPlaced(query.get("placed") === "1");
  }, []);

  const cancelOrder = async () => {
    try {
      await orderService.cancel(order.id);
      toast.success("Order cancelled", `Order #${order.id} has been cancelled.`);
      await fetchOrder();
    } catch (error) {
      toast.error("Could not cancel order", getErrorMessage(error, "Only pending shipments can be cancelled."));
    }
  };

  if (loading) {
    return <div className="h-96 animate-pulse rounded-lg bg-slate-200" />;
  }

  if (!order) {
    return (
      <EmptyState
        title="Order not found"
        description="This order could not be loaded for your account."
        actionHref="/user/order"
        actionLabel="Back to orders"
      />
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow={placed ? "Order confirmed" : "Order detail"}
        title={`Order #${order.id}`}
        description={`Placed ${formatDateTime(order.created_at)}`}
        actions={<Button href="/user/order" variant="secondary">Back to orders</Button>}
      />

      {placed && (
        <div className="mb-6 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm leading-6 text-emerald-900">
          Thank you. Your order has been placed and the shipping status starts as pending.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-950">Items</h2>
              <p className="mt-1 text-sm text-slate-500">{order.orderitems?.length || 0} line items</p>
            </div>
            <div className="flex gap-2">
              <Badge status={order.status} />
              <Badge status={order.shipping_status?.status} />
            </div>
          </CardHeader>
          <CardContent>
            <div className="divide-y divide-slate-100">
              {(order.orderitems || []).map((item) => (
                <div key={item.id} className="grid gap-2 py-4 sm:grid-cols-[1fr_auto]">
                  <div>
                    <p className="font-semibold text-slate-950">{item.product?.title || `Product #${item.product_id}`}</p>
                    {item.product?.description && <p className="mt-1 text-sm text-slate-500">{item.product.description}</p>}
                  </div>
                  <div className="text-sm sm:text-right">
                    <p className="font-semibold text-slate-950">{formatCurrency(item.price)} x {item.quantity}</p>
                    <p className="text-slate-500">{formatCurrency(item.price * item.quantity)}</p>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <aside className="space-y-6">
          <Card>
            <CardContent>
              <h2 className="text-lg font-bold text-slate-950">Summary</h2>
              <div className="mt-4 flex justify-between text-base font-bold">
                <span>Total</span>
                <span>{formatCurrency(order.total_price)}</span>
              </div>
              {order.shipping_status?.status === "pending" && (
                <ConfirmButton
                  className="mt-5 w-full"
                  confirmTitle="Cancel order?"
                  confirmDescription="Only pending shipments can be cancelled."
                  onConfirm={cancelOrder}
                >
                  Cancel order
                </ConfirmButton>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardContent>
              <h2 className="text-lg font-bold text-slate-950">Shipping address</h2>
              <div className="mt-3 space-y-1 text-sm leading-6 text-slate-600">
                <p className="font-semibold text-slate-950">{order.shipping_address?.name}</p>
                <p>{order.shipping_address?.address_line1}</p>
                {order.shipping_address?.address_line2 && <p>{order.shipping_address.address_line2}</p>}
                <p>{order.shipping_address?.city}, {order.shipping_address?.state} - {order.shipping_address?.pin_code}</p>
                <p>{order.shipping_address?.country}</p>
              </div>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
