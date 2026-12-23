// Used by Kubernetes probes and load balancer health checks.
export const dynamic = "force-dynamic";

export function GET() {
  return Response.json({ status: "ok" });
}
