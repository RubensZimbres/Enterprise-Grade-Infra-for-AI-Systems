import { NextResponse } from "next/server";
import { getStripe } from "@/lib/stripe";
import { headers } from "next/headers";
import { randomBytes } from "crypto";
import { getAuth } from "firebase-admin/auth";
import { getApps, initializeApp } from "firebase-admin/app";

function adminAuth() {
  if (getApps().length === 0) {
    // Application Default Credentials on Cloud Run
    initializeApp();
  }
  return getAuth();
}

export async function POST(req: Request) {
  try {
    // The email used to come from the request body, unauthenticated. The
    // backend webhook grants the subscription to whatever address the Stripe
    // session carries, so a caller could aim a purchase at an account they do
    // not own. Take the address from the verified Firebase token instead.
    const authHeader = (await headers()).get("authorization");
    if (!authHeader?.startsWith("Bearer ")) {
      return NextResponse.json(
        { error: "Unauthorized: sign in before starting a checkout" },
        { status: 401 },
      );
    }

    let email: string | undefined;
    try {
      const decoded = await adminAuth().verifyIdToken(
        authHeader.slice("Bearer ".length),
      );
      email = decoded.email;
    } catch {
      return NextResponse.json(
        { error: "Unauthorized: invalid session" },
        { status: 401 },
      );
    }

    if (!email) {
      return NextResponse.json(
        { error: "Your account has no email address" },
        { status: 400 },
      );
    }

    const stripe = await getStripe();
    const headersList = await headers();
    const origin = headersList.get("origin") || headersList.get("host") || "";
    // Ensure protocol is present
    const protocol = process.env.NODE_ENV === "development" ? "http" : "https";
    const host = origin.includes("http") ? origin : `${protocol}://${origin}`;

    const orderRef = `order-${randomBytes(10).toString("hex")}`;

    const session = await stripe.checkout.sessions.create({
      ui_mode: "embedded",
      payment_method_types: ["card"],
      customer_email: email,
      line_items: [
        {
          price_data: {
            currency: "usd",
            product_data: {
              name: "Sample Product",
            },
            unit_amount: 3600, // $36.00
          },
          quantity: 1,
        },
      ],
      mode: "payment",
      return_url: `${host}/payment-success?session_id={CHECKOUT_SESSION_ID}`,
      client_reference_id: orderRef,
      metadata: {
        customer_email: email,
        product: "ai_access",
      },
    });

    return NextResponse.json({
      id: session.id,
      client_secret: session.client_secret,
    });
  } catch (error: any) {
    console.error("Stripe error:", error);
    return NextResponse.json(
      { error: "Could not start checkout. Please try again." },
      { status: 500 },
    );
  }
}
