"use client";

import { useEffect, useState } from "react";
import Badge from "@/components/ui/Badge";
import Card, { CardContent } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { paymentService } from "@/lib/services";
import { formatCurrency, getErrorMessage, toTitleCase } from "@/lib/utils";

export default function PaymentsPage() {
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  useEffect(() => {
    let cancelled = false;
    async function fetchPayments() {
      setLoading(true);
      try {
        const res = await paymentService.listMine();
        if (!cancelled) setPayments(res.data || []);
      } catch (error) {
        toast.error("Could not load payments", getErrorMessage(error));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    fetchPayments();
    return () => {
      cancelled = true;
    };
  }, [toast]);

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Payments"
        description="Review simulated payment records created by checkout."
      />

      {loading ? (
        <div className="space-y-4">
          {[1, 2].map((item) => (
            <div key={item} className="h-32 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : payments.length === 0 ? (
        <EmptyState
          title="No payments yet"
          description="Payments will appear here after checkout."
          actionHref="/product"
          actionLabel="Shop products"
        />
      ) : (
        <div className="space-y-4">
          {payments.map((payment) => (
            <Card key={payment.id}>
              <CardContent className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-bold text-slate-950">
                    Payment #{payment.id}
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">Order #{payment.order_id}</p>
                  <p className="mt-2 text-sm text-slate-600">Gateway: {toTitleCase(payment.payment_gateway)}</p>
                </div>
                <div className="sm:text-right">
                  <Badge status={payment.status} />
                  <p className="mt-3 text-2xl font-black text-slate-950">{formatCurrency(payment.amount)}</p>
                  <p className="mt-1 text-sm text-slate-500">{payment.is_paid ? "Paid" : "Not paid"}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
