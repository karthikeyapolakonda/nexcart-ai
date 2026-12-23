import { getApiBaseUrl } from "@/lib/utils";

export default async function sitemap() {
  const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000";
  const staticRoutes = ["", "/product", "/login", "/register"].map((route) => ({
    url: `${siteUrl}${route}`,
    lastModified: new Date(),
  }));

  const apiBaseUrl = getApiBaseUrl();
  if (!apiBaseUrl) return staticRoutes;

  try {
    const response = await fetch(`${apiBaseUrl}/api/products?limit=100&page=1`, {
      next: { revalidate: 3600 },
    });
    if (!response.ok) return staticRoutes;
    const data = await response.json();
    const productRoutes = (data.items || []).map((product) => ({
      url: `${siteUrl}/product/${product.slug}`,
      lastModified: new Date(),
    }));
    return [...staticRoutes, ...productRoutes];
  } catch {
    return staticRoutes;
  }
}
