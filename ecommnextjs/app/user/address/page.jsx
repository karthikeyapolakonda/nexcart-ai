"use client";

import { useEffect, useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import ConfirmButton from "@/components/ui/ConfirmButton";
import EmptyState from "@/components/ui/EmptyState";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { addressService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function AddressPage() {
  const [addresses, setAddresses] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  const fetchAddresses = async () => {
    setLoading(true);
    try {
      const res = await addressService.list();
      setAddresses(res.data || []);
    } catch (error) {
      toast.error("Could not load addresses", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAddresses();
  }, []);

  const handleDelete = async (id) => {
    try {
      await addressService.remove(id);
      setAddresses((current) => current.filter((addr) => addr.id !== id));
      toast.success("Address deleted");
    } catch (error) {
      toast.error("Could not delete address", getErrorMessage(error));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Shipping addresses"
        description="Manage the saved addresses used during checkout."
        actions={<Button href="/user/address/create">Add address</Button>}
      />

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[1, 2].map((item) => (
            <div key={item} className="h-48 animate-pulse rounded-lg bg-slate-200" />
          ))}
        </div>
      ) : addresses.length === 0 ? (
        <EmptyState
          title="No saved addresses"
          description="Add an address now so checkout is faster later."
          actionHref="/user/address/create"
          actionLabel="Add address"
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {addresses.map((addr) => (
            <Card key={addr.id}>
              <CardContent>
                <h2 className="font-bold text-slate-950">{addr.name}</h2>
                <div className="mt-3 space-y-1 text-sm leading-6 text-slate-600">
                  <p>{addr.address_line1}</p>
                  {addr.address_line2 && <p>{addr.address_line2}</p>}
                  <p>{addr.city}, {addr.state} - {addr.pin_code}</p>
                  <p>{addr.country}</p>
                </div>
                <div className="mt-5 flex gap-2">
                  <Button href={`/user/address/edit/${addr.id}`} variant="secondary" size="sm">
                    Edit
                  </Button>
                  <ConfirmButton
                    confirmTitle="Delete address?"
                    confirmDescription="This address will be removed from your account."
                    onConfirm={() => handleDelete(addr.id)}
                  >
                    Delete
                  </ConfirmButton>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
