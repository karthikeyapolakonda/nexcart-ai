import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <EmptyState
        title="Page not found"
        description="The page you opened does not exist or has moved."
        action={
          <div className="mt-5 flex justify-center gap-2">
            <Button href="/product" variant="secondary">Browse products</Button>
            <Button href="/">Home</Button>
          </div>
        }
      />
    </div>
  );
}
