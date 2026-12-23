"use client";

import { useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent, CardHeader } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import PageHeader from "@/components/ui/PageHeader";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { accountService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function SecurityPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [passwordForm, setPasswordForm] = useState({ old_password: "", new_password: "" });
  const [savingPassword, setSavingPassword] = useState(false);
  const [sendingVerification, setSendingVerification] = useState(false);

  const changePassword = async (event) => {
    event.preventDefault();
    setSavingPassword(true);
    try {
      await accountService.changePassword(passwordForm.old_password, passwordForm.new_password);
      setPasswordForm({ old_password: "", new_password: "" });
      toast.success("Password changed", "Use the new password next time you sign in.");
    } catch (error) {
      toast.error("Could not change password", getErrorMessage(error));
    } finally {
      setSavingPassword(false);
    }
  };

  const sendVerification = async () => {
    setSendingVerification(true);
    try {
      await accountService.requestVerificationEmail();
      toast.success("Verification email sent", "Check your inbox for the verification link.");
    } catch (error) {
      toast.error("Could not send verification email", getErrorMessage(error));
    } finally {
      setSendingVerification(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account"
        title="Security"
        description="Manage password changes and email verification with the existing backend account endpoints."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <h2 className="text-lg font-bold text-slate-950">Email verification</h2>
            <p className="mt-1 text-sm text-slate-500">Current status: {user?.is_verified ? "Verified" : "Not verified"}</p>
          </CardHeader>
          <CardContent>
            <Button type="button" variant="secondary" onClick={sendVerification} disabled={sendingVerification || user?.is_verified}>
              {sendingVerification ? "Sending..." : user?.is_verified ? "Email verified" : "Send verification email"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-lg font-bold text-slate-950">Change password</h2>
            <p className="mt-1 text-sm text-slate-500">Password rules are enforced by the backend.</p>
          </CardHeader>
          <CardContent>
            <form onSubmit={changePassword} className="space-y-4">
              <FormField id="old-password" label="Current password">
                <input
                  id="old-password"
                  type="password"
                  value={passwordForm.old_password}
                  onChange={(event) => setPasswordForm((current) => ({ ...current, old_password: event.target.value }))}
                  className={inputClasses()}
                  required
                />
              </FormField>
              <FormField id="new-password" label="New password" hint="Use at least 8 characters with upper/lowercase and a digit.">
                <input
                  id="new-password"
                  type="password"
                  value={passwordForm.new_password}
                  onChange={(event) => setPasswordForm((current) => ({ ...current, new_password: event.target.value }))}
                  className={inputClasses()}
                  minLength={8}
                  required
                />
              </FormField>
              <Button type="submit" disabled={savingPassword}>
                {savingPassword ? "Saving..." : "Change password"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
