"use client";

import Button from "@/components/ui/Button";
import FormField, { inputClasses } from "@/components/ui/FormField";

const fields = [
  ["name", "Recipient name", true],
  ["address_line1", "Address line 1", true],
  ["address_line2", "Address line 2", false],
  ["city", "City", true],
  ["state", "State", true],
  ["pin_code", "Pin code", true],
  ["country", "Country", true],
];

export default function AddressForm({ form, setForm, onSubmit, loading, submitLabel, error }) {
  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  };

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map(([name, label, required]) => (
          <FormField
            key={name}
            id={name}
            label={label}
            className={name.startsWith("address") ? "sm:col-span-2" : ""}
          >
            <input
              id={name}
              name={name}
              value={form[name] || ""}
              onChange={handleChange}
              className={inputClasses()}
              required={required}
            />
          </FormField>
        ))}
      </div>
      {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={loading}>
          {loading ? "Saving..." : submitLabel}
        </Button>
        <Button href="/user/address" variant="secondary">
          Cancel
        </Button>
      </div>
    </form>
  );
}
