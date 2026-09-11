import Stripe from "stripe";
import { getSecret } from "./secrets";

let stripeInstance: Stripe | null = null;

export async function getStripe() {
  if (stripeInstance) return stripeInstance;

  const secretKey = await getSecret("STRIPE_SECRET_KEY");

  if (!secretKey) {
    throw new Error("STRIPE_SECRET_KEY not found");
  }

  // Pin to the API version this SDK major was built against. The previous
  // literal ("2023-10-16") is not assignable to the installed SDK's type and
  // broke `next build`.
  stripeInstance = new Stripe(secretKey, {
    apiVersion: "2025-12-15.clover",
  });

  return stripeInstance;
}
