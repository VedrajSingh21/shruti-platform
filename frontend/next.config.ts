import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  ...(process.env.SHRUTI_STANDALONE === "1" ? {output:"standalone"} : {}),
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: "http://127.0.0.1:8000/api/v1/:path*" }];
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
