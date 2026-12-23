"use client";

import { useEffect, useMemo, useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import ConfirmButton from "@/components/ui/ConfirmButton";
import EmptyState from "@/components/ui/EmptyState";
import FormField, { inputClasses } from "@/components/ui/FormField";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { adminCategoryService, catalogService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function CategoryPage() {
  const toast = useToast();
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const fetchCategories = async () => {
    setLoading(true);
    try {
      const res = await catalogService.listCategories();
      setCategories(res.data || []);
    } catch (error) {
      toast.error("Could not load categories", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCategories();
  }, []);

  const filteredCategories = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return categories;
    return categories.filter((category) => category.name.toLowerCase().includes(term));
  }, [categories, search]);

  const handleDelete = async (id) => {
    try {
      await adminCategoryService.remove(id);
      setCategories((current) => current.filter((category) => category.id !== id));
      toast.success("Category deleted");
    } catch (error) {
      toast.error("Could not delete category", getErrorMessage(error));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Admin"
        title="Categories"
        description="Create and remove categories. Category editing is not available in the backend contract."
        actions={<Button href="/admin/category/create">Add category</Button>}
      />

      <div className="mb-5 max-w-md">
        <FormField id="category-search" label="Search categories">
          <input
            id="category-search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className={inputClasses()}
            placeholder="Filter categories"
          />
        </FormField>
      </div>

      {loading ? (
        <div className="h-64 animate-pulse rounded-lg bg-slate-200" />
      ) : filteredCategories.length === 0 ? (
        <EmptyState
          title="No categories found"
          description="Create the first category to start organizing products."
          actionHref="/admin/category/create"
          actionLabel="Add category"
        />
      ) : (
        <Card>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[480px] text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-2">Name</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredCategories.map((category) => (
                    <tr key={category.id}>
                      <td className="py-3 font-semibold text-slate-950">{category.name}</td>
                      <td className="py-3 text-right">
                        <ConfirmButton
                          confirmTitle="Delete category?"
                          confirmDescription="Products using this category may lose that association depending on backend rules."
                          onConfirm={() => handleDelete(category.id)}
                        >
                          Delete
                        </ConfirmButton>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
