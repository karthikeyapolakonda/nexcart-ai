import { redirect } from "next/navigation";

export default function LegacyUserShippingStatusPage() {
  redirect("/admin/shippingstatus");
}
