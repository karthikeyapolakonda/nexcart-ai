"use client";

import { useEffect, useMemo, useState } from "react";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card, { CardContent, CardHeader } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { catalogService, orderService } from "@/lib/services";
import { formatCurrency, formatDateTime, getErrorMessage, toTitleCase } from "@/lib/utils";

export default function AdminDashboard() {
  const toast = useToast();
  const [orders, setOrders] = useState([]);
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function fetchDashboard() {
      setLoading(true);
      try {
        const [ordersRes, productsRes, categoriesRes] = await Promise.all([
          orderService.listAdmin(),
          catalogService.listProducts({ limit: 100, page: 1 }),
          catalogService.listCategories(),
        ]);
        if (!cancelled) {
          setOrders(ordersRes.data || []);
          setProducts(productsRes.data?.items || []);
          setCategories(categoriesRes.data || []);
        }
      } catch (error) {
        toast.error("Could not load admin dashboard", getErrorMessage(error));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    fetchDashboard();
    return () => {
      cancelled = true;
    };
  }, [toast]);

  const metrics = useMemo(() => {
    const revenue = orders.reduce((sum, order) => sum + Number(order.total_price || 0), 0);
    const pendingShipments = orders.filter((order) => order.shipping_status?.status === "pending").length;
    const lowStock = products.filter((product) => Number(product.stock_quantity) <= 5);
    const statusCounts = orders.reduce((acc, order) => {
      const status = order.shipping_status?.status || "unknown";
      acc[status] = (acc[status] || 0) + 1;
      return acc;
    }, {});
    const recentOrders = [...orders].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)).slice(0, 5);
    return { revenue, pendingShipments, lowStock, statusCounts, recentOrders };
  }, [orders, products]);

  return (
    <div>
      <PageHeader
        eyebrow="Back office"
        title="Admin dashboard"
        description="Operational metrics derived from existing product, category, and order endpoints."
        actions={<Button href="/admin/product/create">Add product</Button>}
      />

      {loading ? (
        <div className="grid gap-4 md:grid-cols-4">
          {[1, 2, 3, 4].map((item) => (
            <div key={item} className="h-32 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Metric label="Revenue" value={formatCurrency(metrics.revenue)} />
            <Metric label="Confirmed orders" value={orders.length} />
            <Metric label="Products" value={products.length} />
            <Metric label="Pending shipments" value={metrics.pendingShipments} />
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
            <Card>
              <CardHeader>
                <h2 className="text-lg font-bold text-slate-950">Shipping distribution</h2>
                <p className="mt-1 text-sm text-slate-500">Grouped client-side from admin order data.</p>
              </CardHeader>
              <CardContent>
                {Object.keys(metrics.statusCounts).length === 0 ? (
                  <EmptyState title="No confirmed orders yet" description="Order analytics will appear after checkout activity." />
                ) : (
                  <div className="space-y-4">
                    {Object.entries(metrics.statusCounts).map(([status, count]) => {
                      const width = orders.length ? `${Math.max(8, (count / orders.length) * 100)}%` : "0%";
                      return (
                        <div key={status}>
                          <div className="mb-1 flex justify-between text-sm">
                            <span className="font-semibold text-slate-700">{toTitleCase(status)}</span>
                            <span className="text-slate-500">{count}</span>
                          </div>
                          <div className="h-3 overflow-hidden rounded-full bg-slate-100">
                            <div className="h-full rounded-full bg-emerald-600" style={{ width }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <h2 className="text-lg font-bold text-slate-950">Low stock</h2>
                <p className="mt-1 text-sm text-slate-500">Approximation from the first 100 catalog items.</p>
              </CardHeader>
              <CardContent>
                {metrics.lowStock.length === 0 ? (
                  <p className="text-sm text-slate-500">No low-stock products in the loaded catalog page.</p>
                ) : (
                  <div className="space-y-3">
                    {metrics.lowStock.slice(0, 6).map((product) => (
                      <div key={product.id} className="flex items-center justify-between gap-3">
                        <p className="truncate text-sm font-semibold text-slate-800">{product.title}</p>
                        <Badge status={Number(product.stock_quantity) === 0 ? "failed" : "pending"}>
                          {product.stock_quantity} left
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card className="mt-6">
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-950">Recent orders</h2>
                <p className="mt-1 text-sm text-slate-500">Latest confirmed orders from the admin endpoint.</p>
              </div>
              <Button href="/admin/shippingstatus" variant="secondary" size="sm">Manage orders</Button>
            </CardHeader>
            <CardContent>
              {metrics.recentOrders.length === 0 ? (
                <p className="text-sm text-slate-500">No orders yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-sm">
                    <thead className="text-xs uppercase text-slate-500">
                      <tr>
                        <th className="py-2">Order</th>
                        <th className="py-2">User</th>
                        <th className="py-2">Date</th>
                        <th className="py-2">Shipping</th>
                        <th className="py-2 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {metrics.recentOrders.map((order) => (
                        <tr key={order.id}>
                          <td className="py-3 font-semibold text-slate-950">#{order.id}</td>
                          <td className="py-3">{order.user_id}</td>
                          <td className="py-3">{formatDateTime(order.created_at)}</td>
                          <td className="py-3"><Badge status={order.shipping_status?.status} /></td>
                          <td className="py-3 text-right font-semibold">{formatCurrency(order.total_price)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

function Metric({ label, value }) {
  return (
    <Card>
      <CardContent>
        <p className="text-sm font-medium text-slate-500">{label}</p>
        <p className="mt-2 text-2xl font-black text-slate-950">{value}</p>
      </CardContent>
    </Card>
  );
}
