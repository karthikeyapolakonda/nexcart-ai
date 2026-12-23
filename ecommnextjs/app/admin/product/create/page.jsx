"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import ProductForm from "@/components/forms/ProductForm";
import Card, { CardContent } from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { adminProductService, catalogService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function ProductCreatePage() {
  const router = useRouter();
  const toast = useToast();
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function fetchCategories() {
      try {
        const res = await catalogService.listCategories();
        setCategories(res.data || []);
      } catch (err) {
        toast.error("Could not load categories", getErrorMessage(err));
      }
    }
    fetchCategories();
  }, [toast]);

  const handleSubmit = async (payload) => {
    setLoading(true);
    setError("");
    try {
      await adminProductService.create(payload);
      toast.success("Product created");
      router.push("/admin/product");
    } catch (err) {
      const message = getErrorMessage(err, "Failed to create product");
      setError(message);
      toast.error("Could not create product", message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader title="Add product" description="Create a catalog item using the existing multipart product endpoint." />
      <Card>
        <CardContent>
          <ProductForm categories={categories} onSubmit={handleSubmit} loading={loading} error={error} submitLabel="Create product" />
        </CardContent>
      </Card>
    </div>
  );
}
