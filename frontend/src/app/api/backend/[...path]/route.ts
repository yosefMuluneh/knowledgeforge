const backendUrl = () => (process.env.KNOWLEDGEFORGE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

type RouteContext = { params: Promise<{ path: string[] }> };

async function forward(request: Request, context: RouteContext) {
  const { path } = await context.params;
  const incoming = new URL(request.url);
  const target = `${backendUrl()}/${path.map(encodeURIComponent).join("/")}${incoming.search}`;
  const method = request.method;
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const origin = request.headers.get("origin");
  if (origin) headers.set("origin", origin);

  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();
  try {
    const upstream = await fetch(target, {
      method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(300_000),
    });
    const responseHeaders = new Headers();
    for (const name of ["content-type", "content-disposition", "cache-control", "x-content-type-options", "location"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    for (const value of upstream.headers.getSetCookie()) responseHeaders.append("set-cookie", value);
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "TimeoutError";
    return Response.json(
      {
        detail: timedOut
          ? "The KnowledgeForge API did not finish this request within 5 minutes. Check the FastAPI and Ollama logs; model inference may be stalled or too slow."
          : "KnowledgeForge API is unavailable. Confirm that FastAPI is running at the configured API URL.",
      },
      { status: timedOut ? 504 : 502 },
    );
  }
}

export const dynamic = "force-dynamic";
export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
