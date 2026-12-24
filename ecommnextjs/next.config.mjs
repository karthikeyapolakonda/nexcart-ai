/** @type {import('next').NextConfig} */
const backendUrl = (
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8001"
).replace(/\/$/, "");

const nextConfig = {
  skipTrailingSlashRedirect: true,
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "**",
      },
      {
        protocol: "http",
        hostname: "**",
      },
    ],
  },
  async rewrites() {
    // App Router handlers (e.g. /api/ai/chat/stream) run before afterFiles rewrites,
    // so SSE stays unbuffered while all other backend calls proxy same-origin to Render.
    return {
      beforeFiles: [],
      afterFiles: [
        {
          source: "/api/products-category",
          destination: `${backendUrl}/api/products-category/`,
        },
        {
          source: "/api/:path*",
          destination: `${backendUrl}/api/:path*`,
        },
        {
          source: "/media/:path*",
          destination: `${backendUrl}/media/:path*`,
        },
        {
          source: "/health",
          destination: `${backendUrl}/health`,
        },
        {
          source: "/docs",
          destination: `${backendUrl}/docs`,
        },
        {
          source: "/docs/:path*",
          destination: `${backendUrl}/docs/:path*`,
        },
        {
          source: "/openapi.json",
          destination: `${backendUrl}/openapi.json`,
        },
        {
          source: "/redoc",
          destination: `${backendUrl}/redoc`,
        },
        {
          source: "/redoc/:path*",
          destination: `${backendUrl}/redoc/:path*`,
        },
      ],
      fallback: [],
    };
  },
};

export default nextConfig;
