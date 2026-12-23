"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import ProductForm from "@/components/forms/ProductForm";
import Card, { CardContent } from "@/components/ui/Card";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { adminProductService, catalogService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function ProductEditPage() {
  const { slug } = useParams();
  const router = useRouter();
  const toast = useToast();
  const [product, setProduct] = useState(null);
  const [categories, setCategories] = useState([]);
  const [pageLoading, setPageLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function fetchData() {
      setPageLoading(true);
      try {
        const [productRes, categoriesRes] = await Promise.all([
          catalogService.getProduct(slug),
          catalogService.listCategories(),
        ]);
        if (!cancelled) {
          setProduct(productRes.data);
          setCategories(categoriesRes.data || []);
        }
      } catch (err) {
        toast.error("Could not load product", getErrorMessage(err));
      } finally {
        if (!cancelled) setPageLoading(false);
      }
    }
    fetchData();
    return () => {
      cancelled = true;
    };
  }, [slug, toast]);

  const handleSubmit = async (payload) => {
    setSaving(true);
    setError("");
    try {
      await adminProductService.update(product.id, payload);
      toast.success("Product updated");
      router.push("/admin/product");
    } catch (err) {
      const message = getErrorMessage(err, "Failed to update product");
      setError(message);
      toast.error("Could not update product", message);
    } finally {
      setSaving(false);
    }
  };

  if (pageLoading) return <div className="h-96 animate-pulse rounded-lg bg-slate-200" />;
  if (!product) {
    return (
      <EmptyState
        title="Product not found"
        description="This product could not be loaded."
        actionHref="/admin/product"
        actionLabel="Back to products"
      />
    );
  }

  return (
    <div>
      <PageHeader title="Edit product" description="Update catalog details without changing the backend contract." />
      <Card>
        <CardContent>
          <ProductForm
            initialProduct={product}
            categories={categories}
            onSubmit={handleSubmit}
            loading={saving}
            error={error}
            submitLabel="Update product"
          />
        </CardContent>
      </Card>
    </div>
  );
}
