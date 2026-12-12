import type { NextConfig } from "next";
const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: [
      {key:"X-Content-Type-Options", value:"nosniff"},
      {key:"Referrer-Policy", value:"strict-origin-when-cross-origin"},
      {key:"Content-Security-Policy", value:"frame-ancestors 'none'; object-src 'none'; base-uri 'self'; frame-src https://www.google.com"},
      {key:"Permissions-Policy", value:"camera=(), microphone=(), geolocation=()"},
    ]}];
  },
  async rewrites() { return [{ source: '/api/:path*', destination: `${process.env.API_INTERNAL_URL || 'http://127.0.0.1:8000'}/api/:path*` }]; },
};
export default nextConfig;
