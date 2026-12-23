"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { adminCategoryService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function CreateCategoryPage() {
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const toast = useToast();

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    try {
      await adminCategoryService.create({ name });
      toast.success("Category created");
      router.push("/admin/category");
    } catch (error) {
      toast.error("Could not create category", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader title="Add category" description="Create a category using the existing backend endpoint." />
      <Card className="max-w-xl">
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <FormField id="category-name" label="Category name">
              <input
                id="category-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                className={inputClasses()}
                required
              />
            </FormField>
            <div className="flex gap-2">
              <Button type="submit" disabled={loading}>
                {loading ? "Creating..." : "Create category"}
              </Button>
              <Button href="/admin/category" variant="secondary">
                Cancel
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
