import { redirect } from "next/navigation";

export default function LegacyUserProductCreatePage() {
  redirect("/admin/product/create");
}
