import { NextRequest, NextResponse } from "next/server";
import { GoogleAuth } from "google-auth-library";
import CircuitBreaker from "opossum";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const auth = new GoogleAuth();

// --- Circuit Breaker Configuration ---
const breakerOptions = {
  timeout: 60000, // Timeout after 60 seconds to allow for slow RAG/LLM responses
  errorThresholdPercentage: 50, // Trip if 50% of requests fail
  resetTimeout: 10000, // Wait 10 seconds before trying again (Half-Open)
};

// Function to wrap with Circuit Breaker
async function fetchBackend(url: string, options: RequestInit) {
  const response = await fetch(url, options);
  if (!response.ok) {
    // Throwing error triggers the failure count in Opossum
    throw new Error(`Backend Error: ${response.status} ${response.statusText}`);
  }
  return response;
}

// Initialize Breaker (Global scope to persist across warm invocations)
const breaker = new CircuitBreaker(fetchBackend, breakerOptions);

breaker.fallback(() => {
  return new Response(
    JSON.stringify({
      error: "Service Unavailable (Circuit Open). Please try again later.",
    }),
    { status: 503, headers: { "Content-Type": "application/json" } },
  );
});

// Logging for visibility
breaker.on("open", () =>
  console.warn("🔴 Circuit Breaker OPEN: Backend is failing"),
);
breaker.on("halfOpen", () =>
  console.log("🟡 Circuit Breaker HALF-OPEN: Testing backend"),
);
breaker.on("close", () =>
  console.log("🟢 Circuit Breaker CLOSED: Backend is healthy"),
);

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();

    // Use server-side only env var (not NEXT_PUBLIC_)
    const backendUrl = process.env.BACKEND_URL;

    if (!backendUrl) {
      console.error("BACKEND_URL environment variable is not configured");
      return NextResponse.json(
        { error: "Backend URL not configured." },
        { status: 500 },
      );
    }

    // Validate request body
    if (!body.message || typeof body.message !== "string") {
      return NextResponse.json(
        { error: "Invalid request: message is required" },
        { status: 400 },
      );
    }

    // Extract User Identity Token (Firebase) from Client Request
    const userAuthToken = req.headers.get("Authorization");
    if (!userAuthToken) {
      return NextResponse.json(
        { error: "Unauthorized: Missing User Token" },
        { status: 401 },
      );
    }

    // Payment validation is now handled by the backend-agent
    // using the X-Firebase-Token and Cloud SQL check.

    const firebaseToken = userAuthToken.replace("Bearer ", "");

    console.log(`[Proxy] Forwarding request to: ${backendUrl}/stream`);

    // Get Service-to-Service OIDC auth headers
    let serviceAuthHeaders = {};
    if (!backendUrl.includes("localhost")) {
      try {
        const client = await auth.getIdTokenClient(backendUrl);
        serviceAuthHeaders = await client.getRequestHeaders();
        console.log("[Proxy] Generated Service-to-Service OIDC token");
      } catch (err) {
        console.error("[Proxy] Failed to get service-to-service ID token:", err);
        // Continuing would send an unauthenticated request to a private Cloud
        // Run service and surface as an opaque 403.
        return NextResponse.json(
          { error: "Service authentication unavailable. Please try again." },
          { status: 503 },
        );
      }
    }

    const fetchOptions: RequestInit = {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...serviceAuthHeaders,
        "X-Firebase-Token": firebaseToken,
      },
      body: JSON.stringify(body),
    };

    // --- Execute with Circuit Breaker ---
    try {
      const startTime = Date.now();
      const response = await breaker.fire(`${backendUrl}/stream`, fetchOptions);
      const duration = Date.now() - startTime;

      console.log(
        `[Proxy] Backend responded: Status=${response.status} Duration=${duration}ms`,
      );

      // The fallback returns a real Response WITH a body, so it must be
      // detected by status alone. Checking `!response.body` never matched and
      // the "Circuit Open" JSON was streamed back as a 200 OK chat reply.
      if (!response.ok) {
        return response;
      }

      if (!response.body) {
        return NextResponse.json(
          { error: "Empty response from backend" },
          { status: 502 },
        );
      }

      // Proxy the stream back to the client
      return new Response(response.body, {
        status: 200,
        headers: {
          "Content-Type": "text/event-stream",
          "Cache-Control": "no-cache, no-transform",
          Connection: "keep-alive",
          "X-Accel-Buffering": "no",
        },
      });
    } catch (err: any) {
      console.error("Circuit Breaker Error:", err);
      if (err.code === "EOPEN") {
        return NextResponse.json(
          { error: "Service Unavailable (Circuit Breaker Open)" },
          { status: 503 },
        );
      }
      // Do not reflect upstream error text to the browser
      return NextResponse.json(
        { error: "Backend request failed. Please try again." },
        { status: 502 },
      );
    }
  } catch (error) {
    console.error("Proxy error:", error);
    return NextResponse.json(
      { error: "Internal Server Error" },
      { status: 500 },
    );
  }
}

// Handle OPTIONS for CORS preflight
export async function OPTIONS() {
  // This route is same-origin only; it previously advertised
  // Access-Control-Allow-Origin: * on an authenticated endpoint.
  return new Response(null, { status: 204 });
}
