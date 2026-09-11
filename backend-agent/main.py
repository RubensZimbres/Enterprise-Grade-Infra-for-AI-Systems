import logging
import os
from contextlib import asynccontextmanager

import stripe
import tiktoken
from fastapi import FastAPI, HTTPException, Depends, Request, Header
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from chains.agent_graph import protected_graph_invoke, protected_graph_stream
from dependencies import get_current_user
from database import engine, get_db
from config import settings
import models
import crud

# Tracing
from opentelemetry import trace
from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.langchain import LangChainInstrumentor
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.cloud_trace_propagator import (
    CloudTraceFormatPropagator,
)
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# Rate Limiting
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Number of proxies that append to X-Forwarded-For in front of this service.
# Google Cloud Load Balancer appends "<client IP>, <GFE IP>", so the client IP
# is the second entry from the right.
TRUSTED_PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", "2"))


def get_real_ip(request: Request):
    """Client IP for rate limiting, counted from the right of X-Forwarded-For.

    X-Forwarded-For is append-only and anything to the LEFT of the entries our
    own infrastructure added is attacker-controlled. Reading element [0] meant a
    caller could send a fresh X-Forwarded-For per request and never hit the
    10/minute limit.
    """
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= TRUSTED_PROXY_HOPS:
            return parts[-TRUSTED_PROXY_HOPS]
        # Fewer hops than expected: the request did not traverse the expected
        # proxy chain, so fall back to the socket peer rather than trusting it.
    return get_remote_address(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup connectivity checks. Replaces the deprecated @app.on_event."""
    logger.info("Starting up Backend Agent...")

    try:
        with engine.connect() as connection:
            from sqlalchemy import text

            connection.execute(text("SELECT 1"))
        logger.info("Database connection successful.")
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        raise RuntimeError("Database connection failed") from e  # Fail Fast

    try:
        import redis

        logger.info(f"Connecting to Redis at {settings.REDIS_HOST}...")
        r = redis.Redis(
            host=settings.REDIS_HOST,
            port=6379,
            password=settings.REDIS_PASSWORD,
            socket_connect_timeout=3,
        )
        r.ping()
        logger.info("Redis connection successful.")
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise RuntimeError("Redis connection failed") from e  # Fail Fast

    logger.info(f"Config: DB_HOST={settings.DB_HOST}, REDIS_HOST={settings.REDIS_HOST}")
    yield


limiter = Limiter(key_func=get_real_ip)
app = FastAPI(title="Enterprise AI Agent", version="1.0.0", lifespan=lifespan)


# Request Logging Middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    import time

    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000
    formatted_process_time = "{0:.2f}".format(process_time)
    logger.info(
        f"path={request.url.path} method={request.method} status={response.status_code} duration={formatted_process_time}ms"
    )
    return response


# Initialize DB
models.Base.metadata.create_all(bind=engine)

# Stripe Setup
stripe.api_key = settings.STRIPE_API_KEY
STRIPE_WEBHOOK_SECRET = settings.STRIPE_WEBHOOK_SECRET

# --- Setup Tracing ---
set_global_textmap(CloudTraceFormatPropagator())
tracer_provider = TracerProvider()
cloud_trace_exporter = CloudTraceSpanExporter()
tracer_provider.add_span_processor(BatchSpanProcessor(cloud_trace_exporter))
trace.set_tracer_provider(tracer_provider)

# Instrument FastAPI
FastAPIInstrumentor.instrument_app(app)
LangChainInstrumentor().instrument()

# Add CORS Middleware
origins = ["http://localhost:3000"]
if settings.FRONTEND_URL:
    origins.append(settings.FRONTEND_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(..., max_length=10000)  # Limit to 10k chars (DoS Protection)


class ChatResponse(BaseModel):
    response: str


def _count_tokens(text: str) -> tuple:
    """Return (token_count, exact). Falls back to a char estimate if tiktoken fails."""
    try:
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text)), True
    except Exception as e:
        logger.warning(f"Tiktoken unavailable ({e}); using character approximation.")
        return len(text) // 4, False


def validate_token_count(text: str, limit: int = 2000):
    """Reject messages above the token limit.

    Counting is kept OUT of the try/except that guards tiktoken itself.
    Previously the `raise HTTPException` lived inside the try and was caught by
    a bare `except Exception`, so the exact check was dead and the real limit
    was len(text)/4 -- a 4,300-token payload passed a 2,000-token cap.
    """
    num_tokens, exact = _count_tokens(text)
    if num_tokens > limit:
        suffix = "" if exact else " (estimated)"
        raise HTTPException(
            status_code=400,
            detail=f"Message too long{suffix}. Tokens: {num_tokens}, Limit: {limit}",
        )


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None),
    db: Session = Depends(get_db),
):
    """
    Handle Stripe Webhooks to update user subscription status.
    """
    # Validate stripe_signature is present
    if not stripe_signature:
        logger.error("Missing Stripe signature header")
        raise HTTPException(status_code=400, detail="Missing Stripe signature")

    payload = await request.body()
    if not payload:
        logger.error("Empty request payload")
        raise HTTPException(status_code=400, detail="Empty payload")

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, STRIPE_WEBHOOK_SECRET
        )
    except ValueError:
        logger.error("Invalid payload")
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.SignatureVerificationError:
        logger.error("Invalid signature")
        raise HTTPException(status_code=400, detail="Invalid signature")

    logger.info(f"Received Stripe event: {event['type']}")

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        customer_email = (
            session.get("customer_email")
            or (session.get("customer_details") or {}).get("email")
            or (session.get("metadata") or {}).get("customer_email")
        )
        customer_id = session.get("customer")

        if not customer_email:
            # Do not fail silently: the customer has paid and would get nothing.
            logger.error(
                "checkout.session.completed with no resolvable email "
                "(customer_id=%s, session=%s); subscription NOT activated.",
                customer_id, session.get("id"),
            )

        if customer_email:
            crud.update_user_subscription(db, customer_email, "active", customer_id)
            # Log customer_id instead of email for privacy
            logger.info(f"Activated subscription for customer_id: {customer_id}")

    elif event["type"] == "invoice.payment_succeeded":
        invoice = event["data"]["object"]
        customer_email = invoice.get("customer_email")
        customer_id = invoice.get("customer")

        if customer_email:
            crud.update_user_subscription(db, customer_email, "active", customer_id)
            logger.info(f"Renewed subscription for customer_id: {customer_id}")

    elif event["type"] == "customer.subscription.deleted":
        subscription = event["data"]["object"]
        customer_id = subscription.get("customer")

        if customer_id:
            updated_user = crud.update_subscription_by_stripe_id(
                db, customer_id, "canceled"
            )
            if updated_user:
                logger.info(f"Canceled subscription for customer_id: {customer_id}")
            else:
                logger.warning(
                    f"Received cancellation for unknown customer_id: {customer_id}"
                )
        else:
            logger.warning("Received cancellation event without customer_id")

    return {"status": "success"}


@app.post("/chat", response_model=ChatResponse)
@limiter.limit("10/minute")
async def chat_endpoint(
    chat_request: ChatRequest,
    request: Request,
    user_email: str = Depends(get_current_user),
):
    """
    Main entry point for the Frontend Agent.
    Handles RAG, Memory, and DLP.
    """
    try:
        # Enforce Token Limits
        validate_token_count(chat_request.message, limit=2000)

        # FIX (IDOR): Scope the session_id to the authenticated user
        secure_session_id = f"{user_email}:{chat_request.session_id}"

        # Invoke the chain with guardrails asynchronously
        response_text = await protected_graph_invoke(
            chat_request.message, secure_session_id
        )

        return ChatResponse(response=response_text)

    except HTTPException as e:
        raise e
    except Exception:
        # Log the stack trace securely (Hidden from user)
        logger.error("Error processing request", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal Processing Error")


@app.post("/stream")
@limiter.limit("10/minute")
async def stream_endpoint(
    chat_request: ChatRequest,
    request: Request,
    user_email: str = Depends(get_current_user),
):
    """
    Streaming version of the chat endpoint.
    """
    try:
        # Enforce Token Limits
        validate_token_count(chat_request.message, limit=2000)

        secure_session_id = f"{user_email}:{chat_request.session_id}"

        return StreamingResponse(
            protected_graph_stream(chat_request.message, secure_session_id),
            media_type="text/event-stream",
        )
    except HTTPException as e:
        raise e
    except Exception:
        logger.error("Error in streaming response", exc_info=True)
        raise HTTPException(status_code=500, detail="Streaming Error")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)
