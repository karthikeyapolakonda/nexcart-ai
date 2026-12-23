"use client";

import { useEffect, useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import { useToast } from "@/components/providers/ToastProvider";
import { accountService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function VerifyEmailPage() {
  const [token, setToken] = useState("");
  const [status, setStatus] = useState("checking");
  const toast = useToast();

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const nextToken = query.get("token") || "";
    setToken(nextToken);
    if (!nextToken) setStatus("missing");
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function verify() {
      try {
        await accountService.verifyEmail(token);
        if (!cancelled) setStatus("verified");
        toast.success("Email verified", "Your account email is now verified.");
      } catch (error) {
        if (!cancelled) setStatus("failed");
        toast.error("Verification failed", getErrorMessage(error));
      }
    }
    if (token) verify();
    return () => {
      cancelled = true;
    };
  }, [token, toast]);

  return (
    <div className="mx-auto grid min-h-[calc(100vh-8rem)] max-w-7xl place-items-center px-4 py-12 sm:px-6 lg:px-8">
      <Card className="w-full max-w-md">
        <CardContent className="p-6 text-center sm:p-8">
          <h1 className="text-3xl font-black tracking-tight text-slate-950">Email verification</h1>
          <p className="mt-3 text-sm leading-6 text-slate-600">
            {status === "checking" && "Checking your verification token..."}
            {status === "verified" && "Your email is verified. You can continue using your account."}
            {status === "failed" && "This verification link could not be confirmed."}
            {status === "missing" && "This link is missing a verification token."}
          </p>
          <div className="mt-6 flex justify-center gap-2">
            <Button href="/user/dashboard" variant="secondary">Account</Button>
            <Button href="/product">Shop products</Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
