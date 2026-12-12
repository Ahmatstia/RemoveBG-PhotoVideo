import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.MYTOOLS_STATIC_EXPORT === "1" ? "export" : "standalone",
  trailingSlash: true,
  skipTrailingSlashRedirect: true,
  images: { unoptimized: true },
  ...(process.env.MYTOOLS_STATIC_EXPORT === "1" ? {} : {
    async rewrites() {
      return [{ source: "/api/:path*", destination: "http://127.0.0.1:7860/api/:path*" }];
    },
  }),
};

export default nextConfig;
