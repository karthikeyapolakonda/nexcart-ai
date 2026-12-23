"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import AddressForm from "@/components/forms/AddressForm";
import Card, { CardContent } from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { addressService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

const initialAddress = {
  name: "",
  address_line1: "",
  address_line2: "",
  city: "",
  state: "",
  pin_code: "",
  country: "",
};

const CreateAddress = () => {
  const [form, setForm] = useState(initialAddress);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const router = useRouter();
  const toast = useToast();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      await addressService.create(form);
      toast.success("Address saved");
      router.push("/user/address");
    } catch (err) {
      const message = getErrorMessage(err, "Failed to save address");
      setError(message);
      toast.error("Could not save address", message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader title="Add address" description="Save a delivery address for checkout." />
      <Card>
        <CardContent>
          <AddressForm
            form={form}
            setForm={setForm}
            onSubmit={handleSubmit}
            loading={loading}
            error={error}
            submitLabel="Save address"
          />
        </CardContent>
      </Card>
    </div>
  );
};

export default CreateAddress;
