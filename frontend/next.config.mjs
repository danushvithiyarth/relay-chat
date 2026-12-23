// BACKEND_URL is only used for local development: it lets the Next.js server forward
// /api/* calls to the backend. It is read at BUILD time. In Kubernetes the load balancer
// sends /api to the backend, so this setting is not used there.
const backend = process.env.BACKEND_URL || "http://localhost:8000";

export default {
  output: "standalone", // smaller output for building a container image
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};
