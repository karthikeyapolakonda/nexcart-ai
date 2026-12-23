"use client";

import { useEffect, useMemo, useState } from "react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import FormField, { inputClasses } from "@/components/ui/FormField";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { orderService, shippingService } from "@/lib/services";
import { formatCurrency, formatDateTime, getErrorMessage, toTitleCase } from "@/lib/utils";

const shippingOptions = ["pending", "processing", "shipped", "delivered", "cancelled"];
const pageSize = 8;

export default function AdminShippingUpdateStatusPage() {
  const toast = useToast();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState("");
  const [searchUserId, setSearchUserId] = useState("");
  const [page, setPage] = useState(1);

  const fetchOrders = async () => {
    setLoading(true);
    try {
      const res = await orderService.listAdmin({
        shipping_status: filterStatus || undefined,
        user_id: searchUserId || undefined,
      });
      setOrders(res.data || []);
      setPage(1);
    } catch (error) {
      toast.error("Could not load orders", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrders();
  }, []);

  const pageCount = Math.max(1, Math.ceil(orders.length / pageSize));
  const visibleOrders = useMemo(() => {
    const start = (page - 1) * pageSize;
    return [...orders]
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
      .slice(start, start + pageSize);
  }, [orders, page]);

  const handleUpdateStatus = async (orderId, newStatus) => {
    try {
      await shippingService.updateStatus(orderId, newStatus);
      setOrders((prev) =>
        prev.map((order) =>
          order.id === orderId
            ? {
                ...order,
                shipping_status: {
                  ...order.shipping_status,
                  status: newStatus,
                },
              }
            : order
        )
      );
      toast.success("Shipping updated", `Order #${orderId} is now ${toTitleCase(newStatus)}.`);
    } catch (error) {
      toast.error("Could not update shipping", getErrorMessage(error));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Admin"
        title="Orders and shipping"
        description="Filter confirmed orders and update shipping state with the admin-only backend endpoint."
      />

      <Card className="mb-6">
        <CardContent>
          <div className="grid gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
            <FormField id="shipping-status" label="Shipping status">
              <select
                id="shipping-status"
                value={filterStatus}
                onChange={(event) => setFilterStatus(event.target.value)}
                className={inputClasses()}
              >
                <option value="">All statuses</option>
                {shippingOptions.map((status) => (
                  <option key={status} value={status}>
                    {toTitleCase(status)}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField id="user-id" label="User ID">
              <input
                id="user-id"
                type="number"
                value={searchUserId}
                onChange={(event) => setSearchUserId(event.target.value)}
                className={inputClasses()}
                placeholder="Optional"
              />
            </FormField>
            <Button type="button" onClick={fetchOrders}>
              Apply filters
            </Button>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-56 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : visibleOrders.length === 0 ? (
        <EmptyState title="No orders found" description="No confirmed orders match the selected filters." />
      ) : (
        <div className="space-y-4">
          {visibleOrders.map((order) => (
            <Card key={order.id}>
              <CardContent>
                <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <h2 className="text-xl font-bold text-slate-950">Order #{order.id}</h2>
                    <p className="mt-1 text-sm text-slate-500">
                      User #{order.user_id} - {formatDateTime(order.created_at)}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Badge status={order.status} />
                      <Badge status={order.shipping_status?.status} />
                    </div>
                  </div>
                  <div className="min-w-48">
                    <FormField id={`status-${order.id}`} label="Update shipping">
                      <select
                        id={`status-${order.id}`}
                        className={inputClasses()}
                        value={order.shipping_status?.status || ""}
                        onChange={(event) => handleUpdateStatus(order.id, event.target.value)}
                      >
                        {shippingOptions.map((status) => (
                          <option key={status} value={status}>
                            {toTitleCase(status)}
                          </option>
                        ))}
                      </select>
                    </FormField>
                  </div>
                </div>

                <div className="mt-5 grid gap-4 lg:grid-cols-[1fr_1.2fr_auto]">
                  <div className="text-sm leading-6 text-slate-600">
                    <p className="font-semibold text-slate-950">Shipping address</p>
                    <p>{order.shipping_address?.address_line1}</p>
                    {order.shipping_address?.address_line2 && <p>{order.shipping_address.address_line2}</p>}
                    <p>{order.shipping_address?.city}, {order.shipping_address?.state} - {order.shipping_address?.pin_code}</p>
                    <p>{order.shipping_address?.country}</p>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[420px] text-left text-sm">
                      <thead className="text-xs uppercase text-slate-500">
                        <tr>
                          <th className="py-2">Product</th>
                          <th className="py-2">Qty</th>
                          <th className="py-2 text-right">Subtotal</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {order.orderitems?.map((item) => (
                          <tr key={item.id}>
                            <td className="py-2">{item.product?.title || `Product #${item.product_id}`}</td>
                            <td className="py-2">{item.quantity}</td>
                            <td className="py-2 text-right">{formatCurrency(item.price * item.quantity)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="text-left lg:text-right">
                    <p className="text-sm text-slate-500">Total</p>
                    <p className="text-2xl font-black text-slate-950">{formatCurrency(order.total_price)}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {orders.length > pageSize && (
        <div className="mt-6 flex items-center justify-between rounded-lg border border-slate-200 bg-white p-4">
          <Button type="button" variant="secondary" disabled={page === 1} onClick={() => setPage((value) => Math.max(1, value - 1))}>
            Previous
          </Button>
          <p className="text-sm font-semibold text-slate-600">Page {page} of {pageCount}</p>
          <Button type="button" variant="secondary" disabled={page === pageCount} onClick={() => setPage((value) => Math.min(pageCount, value + 1))}>
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
