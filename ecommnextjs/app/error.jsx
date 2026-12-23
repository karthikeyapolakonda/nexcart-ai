"use client";

import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";

export default function Error({ reset }) {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <EmptyState
        title="Something went wrong"
        description="The page hit an unexpected error. You can retry without losing your session."
        action={
          <div className="mt-5 flex justify-center gap-2">
            <Button type="button" variant="secondary" onClick={reset}>Try again</Button>
            <Button href="/product">Browse products</Button>
          </div>
        }
      />
    </div>
  );
}
