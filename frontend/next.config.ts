import type { NextConfig } from "next";

const config: NextConfig = {
  devIndicators: false,
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination:
          (process.env.ACCOUNT_API_ORIGIN || "http://127.0.0.1:8000") +
          "/api/v1/:path*",
      },
    ];
  },
  async redirects() {
    const aliases: Record<string, string> = {
      "/login": "/login.html",
      "/workspace": "/vasha-user.html",
      "/density": "/vasha-user.html?view=map",
      "/admin/accounts": "/vasha-admin.html?view=accounts",
      "/vasha-home/index.html": "/",
      "/dashboard": "/vasha-user.html?view=analysis",
    };
    for (const section of ["trends", "regions", "operations", "quality"]) {
      aliases["/dashboard/" + section] =
        "/vasha-user.html?view=analysis&section=" + section;
    }
    return Object.entries(aliases).map(([source, destination]) => ({
      source,
      destination,
      permanent: false,
    }));
  },
};
export default config;
