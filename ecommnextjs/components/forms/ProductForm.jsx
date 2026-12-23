"use client";

import { useMemo, useState } from "react";
import Button from "@/components/ui/Button";
import FormField, { inputClasses } from "@/components/ui/FormField";
import { getProductImageUrl } from "@/lib/utils";

export default function ProductForm({
  initialProduct,
  categories,
  onSubmit,
  loading,
  submitLabel,
  error,
}) {
  const [form, setForm] = useState({
    title: initialProduct?.title || "",
    description: initialProduct?.description || "",
    price: initialProduct?.price || "",
    stock_quantity: initialProduct?.stock_quantity || "",
    category_ids: initialProduct?.categories?.map((category) => category.id) || [],
    image: null,
  });

  const imagePreview = useMemo(() => {
    if (form.image) return URL.createObjectURL(form.image);
    if (initialProduct?.image_url) return getProductImageUrl(initialProduct.image_url);
    return null;
  }, [form.image, initialProduct]);

  const handleChange = (event) => {
    const { name, value, files, type } = event.target;
    if (type === "file") {
      setForm((current) => ({ ...current, image: files?.[0] || null }));
    } else {
      setForm((current) => ({ ...current, [name]: value }));
    }
  };

  const toggleCategory = (id) => {
    setForm((current) => ({
      ...current,
      category_ids: current.category_ids.includes(id)
        ? current.category_ids.filter((categoryId) => categoryId !== id)
        : [...current.category_ids, id],
    }));
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const payload = new FormData();
    payload.append("title", form.title);
    payload.append("description", form.description);
    payload.append("price", Number(form.price));
    payload.append("stock_quantity", Number(form.stock_quantity));
    form.category_ids.forEach((id) => payload.append("category_ids", id));
    if (form.image) payload.append("image_url", form.image);
    onSubmit(payload);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
        <div className="space-y-4">
          <FormField id="title" label="Product title">
            <input
              id="title"
              name="title"
              value={form.title}
              onChange={handleChange}
              className={inputClasses()}
              required
            />
          </FormField>
          <FormField id="description" label="Description">
            <textarea
              id="description"
              name="description"
              value={form.description}
              onChange={handleChange}
              rows={5}
              className={inputClasses("resize-none")}
              required
            />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="price" label="Price">
              <input
                id="price"
                name="price"
                type="number"
                min="0"
                step="0.01"
                value={form.price}
                onChange={handleChange}
                className={inputClasses()}
                required
              />
            </FormField>
            <FormField id="stock_quantity" label="Stock quantity">
              <input
                id="stock_quantity"
                name="stock_quantity"
                type="number"
                min="0"
                value={form.stock_quantity}
                onChange={handleChange}
                className={inputClasses()}
                required
              />
            </FormField>
          </div>
          <fieldset className="rounded-lg border border-slate-200 p-4">
            <legend className="px-1 text-sm font-semibold text-slate-800">Categories</legend>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {categories.map((category) => (
                <label key={category.id} className="flex items-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-sm">
                  <input
                    type="checkbox"
                    checked={form.category_ids.includes(category.id)}
                    onChange={() => toggleCategory(category.id)}
                  />
                  {category.name}
                </label>
              ))}
            </div>
          </fieldset>
        </div>

        <div className="space-y-4">
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
            {imagePreview ? (
              <img src={imagePreview} alt="Product preview" className="aspect-square w-full object-cover" />
            ) : (
              <div className="grid aspect-square place-items-center text-sm text-slate-500">No image selected</div>
            )}
          </div>
          <FormField id="image" label="Product image" hint="Single image upload supported by the backend.">
            <input
              id="image"
              name="image"
              type="file"
              accept="image/*"
              onChange={handleChange}
              className={inputClasses()}
            />
          </FormField>
        </div>
      </div>

      {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={loading}>
          {loading ? "Saving..." : submitLabel}
        </Button>
        <Button href="/admin/product" variant="secondary">
          Cancel
        </Button>
      </div>
    </form>
  );
}
