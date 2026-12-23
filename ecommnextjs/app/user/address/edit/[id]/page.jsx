"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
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

const EditAddress = () => {
  const router = useRouter();
  const params = useParams();
  const toast = useToast();
  const [form, setForm] = useState(initialAddress);
  const [loading, setLoading] = useState(false);
  const [pageLoading, setPageLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function fetchAddress() {
      setPageLoading(true);
      try {
        const res = await addressService.get(params.id);
        if (!cancelled) setForm(res.data);
      } catch (err) {
        const message = getErrorMessage(err, "Failed to load address");
        setError(message);
        toast.error("Could not load address", message);
      } finally {
        if (!cancelled) setPageLoading(false);
      }
    }
    fetchAddress();
    return () => {
      cancelled = true;
    };
  }, [params.id, toast]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      await addressService.update(params.id, form);
      toast.success("Address updated");
      router.push("/user/address");
    } catch (err) {
      const message = getErrorMessage(err, "Failed to update address");
      setError(message);
      toast.error("Could not update address", message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader title="Edit address" description="Update the delivery details for this saved address." />
      <Card>
        <CardContent>
          {pageLoading ? (
            <div className="h-72 animate-pulse rounded-lg bg-slate-200" />
          ) : (
            <AddressForm
              form={form}
              setForm={setForm}
              onSubmit={handleSubmit}
              loading={loading}
              error={error}
              submitLabel="Update address"
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default EditAddress;
