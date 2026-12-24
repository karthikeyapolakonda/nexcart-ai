export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 120;

export async function POST(request) {
  const backendBase = (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    "http://127.0.0.1:8001"
  ).replace(/\/$/, "");

  const body = await request.text();
  if (body.length > 32768) {
    return new Response(JSON.stringify({ detail: "Request payload too large" }), {
      status: 413,
      headers: { "Content-Type": "application/json" },
    });
  }
  const cookieHeader = request.headers.get("cookie") || "";

  let upstream;
  try {
    upstream = await fetch(`${backendBase}/api/ai/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        ...(cookieHeader ? { cookie: cookieHeader } : {}),
      },
      body,
      cache: "no-store",
      signal: request.signal,
    });
  } catch (err) {
    return new Response(
      `event: error\ndata: ${JSON.stringify({ message: "Backend AI service is unreachable." })}\n\n`,
      {
        status: 502,
        headers: {
          "Content-Type": "text/event-stream; charset=utf-8",
          "Cache-Control": "no-cache, no-transform",
        },
      }
    );
  }

  if (!upstream.ok || !upstream.body) {
    const errText = await upstream.text().catch(() => "Request failed");
    return new Response(errText || JSON.stringify({ detail: "Stream failed" }), {
      status: upstream.status || 500,
      headers: {
        "Content-Type": upstream.headers.get("content-type") || "application/json",
      },
    });
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
