import Button from "@/components/ui/Button";
import EmptyState from "@/components/ui/EmptyState";

const Unauthorized = () => {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <EmptyState
        title="You do not have access to this page"
        description="Use an admin account for back-office tools, or return to your account area."
        action={
          <div className="mt-5 flex justify-center gap-2">
            <Button href="/user/dashboard" variant="secondary">Account</Button>
            <Button href="/product">Shop products</Button>
          </div>
        }
      />
    </div>
  );
};

export default Unauthorized;
