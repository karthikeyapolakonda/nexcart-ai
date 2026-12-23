import { redirect } from "next/navigation";

export default function LegacyUserCategoryPage() {
  redirect("/admin/category");
}
