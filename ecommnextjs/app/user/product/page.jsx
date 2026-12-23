import { redirect } from "next/navigation";

export default function LegacyUserProductPage() {
  redirect("/admin/product");
}
