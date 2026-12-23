"use client";

import Link from "next/link";
import { useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import { useToast } from "@/components/providers/ToastProvider";
import { accountService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const toast = useToast();

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    try {
      await accountService.requestPasswordReset(email);
      setSent(true);
      toast.success("Reset email sent", "Check your inbox for the reset link.");
    } catch (error) {
      toast.error("Could not send reset email", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto grid min-h-[calc(100vh-8rem)] max-w-7xl place-items-center px-4 py-12 sm:px-6 lg:px-8">
      <Card className="w-full max-w-md">
        <CardContent className="p-6 sm:p-8">
          <h1 className="text-3xl font-black tracking-tight text-slate-950">Reset password</h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            Enter your email and the backend will send a reset token using the existing account service.
          </p>
          {sent ? (
            <div className="mt-6 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm leading-6 text-emerald-900">
              A reset email has been requested for {email}. Open the link from your inbox to set a new password.
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <FormField id="reset-email" label="Email">
                <input
                  id="reset-email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className={inputClasses()}
                  required
                />
              </FormField>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Sending..." : "Send reset link"}
              </Button>
            </form>
          )}
          <p className="mt-5 text-center text-sm text-slate-600">
            Remembered it?{" "}
            <Link href="/login" className="font-semibold text-slate-950 hover:underline">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
