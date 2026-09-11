import { NextResponse } from "next/server";
import { getStripe } from "@/lib/stripe";
import { cookies } from "next/headers";

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url);
  const sessionId = searchParams.get("session_id");

  if (!sessionId) {
    return NextResponse.json(
      { error: "Session ID is required" },
      { status: 400 },
    );
  }

  try {
    const stripe = await getStripe();
    const session = await stripe.checkout.sessions.retrieve(sessionId);

    if (session.status === "complete" && session.payment_status === "paid") {
      // Payment successful

      // Short-lived UI hint only. Authorisation is decided by the backend from
      // the Firebase token plus the subscription row in Cloud SQL; this cookie
      // is not, and must not become, a grant. It previously lasted 30 days and
      // was issued to anyone presenting any completed Stripe session id.
      cookies().set("payment_checkout_seen", "true", {
        httpOnly: true,
        secure: true,
        sameSite: "strict",
        path: "/",
        maxAge: 60 * 10, // 10 minutes, just enough to survive the redirect
      });

      return NextResponse.json({
        status: "success",
        customer_email: session.customer_email,
        order_id: session.client_reference_id,
      });
    } else if (session.status === "open") {
      return NextResponse.json({ status: "pending" });
    } else {
      return NextResponse.json({ status: "failed" });
    }
  } catch (error: any) {
    console.error("Error checking payment status:", error);
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 },
    );
  }
}
