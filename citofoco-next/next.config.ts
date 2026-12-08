import type { NextConfig } from "next"

const apiOrigin = process.env.CITOFOCO_API_ORIGIN ?? "http://127.0.0.1:8765"

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: apiOrigin + "/api/:path*" }]
  },
}

export default nextConfig
