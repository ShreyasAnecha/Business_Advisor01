/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export default {
  reactStrictMode: true,
  output: "standalone",
  experimental: {
    // Small hosts can take longer than the default 30 s to fit forecasts for a new upload.
    proxyTimeout: 180_000,
    middlewareClientMaxBodySize: "45mb",
  },
  // The browser only ever talks to Next.js (same origin); /api/* is proxied to the Python
  // backend. This keeps the HttpOnly session cookie first-party and avoids CORS.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};
