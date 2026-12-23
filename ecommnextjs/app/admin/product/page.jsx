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
import { adminProductService, catalogService } from "@/lib/services";
import { formatCurrency, getErrorMessage, getProductImageUrl } from "@/lib/utils";

const limit = 8;

export default function AdminProductPage() {
  const toast = useToast();
  const [products, setProducts] = useState([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const fetchProducts = async (targetPage = page) => {
    setLoading(true);
    try {
      const res = await catalogService.listProducts({ limit, page: targetPage });
      setProducts(res.data?.items || []);
      setTotalPages(Math.max(1, Math.ceil((res.data?.total || 0) / (res.data?.limit || limit))));
    } catch (error) {
      toast.error("Could not load products", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProducts(page);
  }, [page]);

  const filteredProducts = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return products;
    return products.filter((product) => product.title.toLowerCase().includes(term));
  }, [products, search]);

  const handleDelete = async (id) => {
    try {
      await adminProductService.remove(id);
      toast.success("Product deleted");
      await fetchProducts(page);
    } catch (error) {
      toast.error("Could not delete product", getErrorMessage(error));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Admin"
        title="Products"
        description="Manage catalog inventory using the backend product endpoints."
        actions={<Button href="/admin/product/create">Add product</Button>}
      />

      <div className="mb-5 max-w-md">
        <FormField id="admin-product-search" label="Search current page">
          <input
            id="admin-product-search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className={inputClasses()}
            placeholder="Filter loaded products"
          />
        </FormField>
      </div>

      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-36 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : filteredProducts.length === 0 ? (
        <EmptyState
          title="No products found"
          description="Create a product or adjust the current-page search."
          actionHref="/admin/product/create"
          actionLabel="Add product"
        />
      ) : (
        <div className="space-y-4">
          {filteredProducts.map((product) => (
            <Card key={product.id}>
              <CardContent className="grid gap-4 sm:grid-cols-[120px_1fr_auto] sm:items-center">
                <img
                  src={getProductImageUrl(product.image_url)}
                  alt={product.title}
                  className="aspect-square w-full rounded-md object-cover sm:w-[120px]"
                />
                <div>
                  <h2 className="text-lg font-bold text-slate-950">{product.title}</h2>
                  <p className="mt-1 line-clamp-2 text-sm text-slate-500">{product.description}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Badge status={Number(product.stock_quantity) === 0 ? "failed" : Number(product.stock_quantity) <= 5 ? "pending" : "success"}>
                      Stock {product.stock_quantity}
                    </Badge>
                    {(product.categories || []).map((category) => (
                      <Badge key={category.id}>{category.name}</Badge>
                    ))}
                  </div>
                  <p className="mt-3 text-lg font-black text-slate-950">{formatCurrency(product.price)}</p>
                </div>
                <div className="flex flex-wrap gap-2 sm:flex-col">
                  <Button href={`/admin/product/edit/${product.slug}`} variant="secondary" size="sm">
                    Edit
                  </Button>
                  <ConfirmButton
                    confirmTitle="Delete product?"
                    confirmDescription="This removes the product from the catalog."
                    onConfirm={() => handleDelete(product.id)}
                  >
                    Delete
                  </ConfirmButton>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {products.length > 0 && (
        <div className="mt-6 flex items-center justify-between rounded-lg border border-slate-200 bg-white p-4">
          <Button type="button" variant="secondary" disabled={page === 1 || loading} onClick={() => setPage((value) => Math.max(1, value - 1))}>
            Previous
          </Button>
          <p className="text-sm font-semibold text-slate-600">Page {page} of {totalPages}</p>
          <Button type="button" variant="secondary" disabled={page === totalPages || loading} onClick={() => setPage((value) => Math.min(totalPages, value + 1))}>
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
