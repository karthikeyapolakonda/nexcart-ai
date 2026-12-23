import { redirect } from "next/navigation";

export default async function LegacyUserProductEditPage({ params }) {
  const { slug } = await params;
  redirect(`/admin/product/edit/${slug}`);
}
