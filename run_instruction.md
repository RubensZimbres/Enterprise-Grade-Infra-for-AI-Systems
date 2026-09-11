# Run Instructions — Enterprise AI Platform

A RAG chat platform on Google Cloud: FastAPI backend with a LangGraph agent,
Next.js frontend, Cloud SQL + pgvector, Memorystore, Firebase auth, Stripe
subscriptions, and Terraform for the whole estate.

---

## 1. Layout

```
backend-agent/       FastAPI + LangGraph agent, guardrails, DLP, tracing
frontend-nextjs/     Next.js 14 app router, Firebase auth, Stripe checkout
functions/pdf-ingest/  Cloud Function: GCS trigger → chunk → pgvector
terraform/           VPC, Cloud SQL, Redis, Cloud Run, LB, CI/CD, monitoring
cloudbuild-*.yaml    Cloud Build pipelines for each service
```

---

## 2. Prerequisites

- **Python 3.11+**, **Node 20+**, **Terraform 1.5+**
- A Google Cloud project with billing, and these APIs enabled: Cloud Run,
  Cloud SQL Admin, Secret Manager, Vertex AI, DLP, Memorystore, Cloud Build,
  Artifact Registry, Cloud Trace, Firestore
- A Firebase project (same GCP project is fine) with Email/Password auth enabled
- A Stripe account

```bash
gcloud auth application-default login
gcloud config set project YOUR-PROJECT
```

---

## 3. Infrastructure first

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # then edit
terraform init
terraform plan
terraform apply
```

`terraform.tfvars` needs `project_id`, `region`, `domain_name`,
`billing_account`, `notification_email`, `github_owner`, `github_repo_name`.
**It is gitignored** (`*.tfvars`) — keep it that way.

Terraform creates the Cloud SQL instance (private IP only, SSL required,
`deletion_protection`, PITR with 7-day WAL retention), Memorystore, the two
service accounts with least-privilege roles, the buckets
(`public_access_prevention = "enforced"`), and the load balancer.

Sanity-check before applying:

```bash
terraform validate
terraform fmt -check -recursive
```

---

## 4. Secrets

Created by Terraform where possible; the rest you add:

| Secret ID | Consumer |
|---|---|
| `${project_id}-cloudsql-password` | backend `DB_PASSWORD` (Terraform generates it) |
| `REDIS_PASSWORD` | backend |
| `STRIPE_SECRET_KEY` | backend `STRIPE_API_KEY`, frontend `getStripe()` |
| `STRIPE_WEBHOOK_SECRET` | backend webhook signature verification |
| `STRIPE_PUBLISHABLE_KEY` | frontend |

`backend-agent/config.py` validates that `STRIPE_API_KEY`,
`STRIPE_WEBHOOK_SECRET` and `REDIS_PASSWORD` are present whenever
`DEBUG != "true"`, and **raises at import** if any is missing. Database
reachability is checked separately by the lifespan handler in `main.py`, which
fails fast.

---

## 5. Backend

```bash
cd backend-agent
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

export DEBUG=true                    # skips the production secret validation
export PROJECT_ID=your-project
export REGION=us-central1
export DB_HOST=127.0.0.1 DB_USER=postgres DB_NAME=postgres DB_PASSWORD=...
export REDIS_HOST=127.0.0.1 REDIS_PASSWORD=...
export FRONTEND_URL=http://localhost:3000

uvicorn main:app --reload --port 8080
```

Reach Cloud SQL locally with the proxy:

```bash
cloud-sql-proxy --port 5432 YOUR-PROJECT:us-central1:YOUR-PROJECT-db
```

### Ingest the knowledge base

```bash
mkdir -p data && cp /path/to/*.pdf data/
python ingest.py
```

`ingest.py` uses `aadd_documents` — the **async** vector-store API. Awaiting the
synchronous `add_documents` raises
`TypeError: object list can't be used in 'await' expression`, which is what
previously stopped any document reaching pgvector.

### Tests

```bash
pytest -q          # 83 tests
```

No credentials or network needed: `tests/conftest.py` sets `DEBUG=true` plus
placeholder secrets **before** importing anything, because `config.Settings()`
raises on import otherwise — without that the whole suite fails at collection.

```bash
flake8 . --exclude=tests --select=E9,F63,F7,F82   # must be clean
```

---

## 6. Frontend

```bash
cd frontend-nextjs
npm install
cp ../.env.example .env.local     # then edit
npm run dev
```

Open <http://localhost:3000>.

```bash
npx tsc --noEmit   # must be clean — `next build` type-checks too
npx jest           # 25 tests
npm run build
npx playwright test   # e2e
```

> `@types/opossum` is a required devDependency. Without it `next build` fails
> with `TS7016` on the `CircuitBreaker` import in `app/api/chat/route.ts`.
>
> `eslint-config-next` must track the `next` major (both 14.x here). A 16.x
> config against Next 14 resolves rules for a different major version.

---

## 7. Cloud Function

```bash
cd functions/pdf-ingest
pytest -q          # 3 tests
```

Deployed by Terraform (`modules/function`). It triggers on GCS object finalize,
chunks the PDF and writes to pgvector with ids of the form
`<bucket>/<object>::<n>`. Those ids matter: Cloud Storage triggers are
**at-least-once**, so without stable ids a retried event appends a second copy
of every chunk and the duplicates crowd out other documents in the retriever's
top-k.

---

## 8. Request path

```
Browser
  → /api/chat (Next.js route)            circuit breaker (opossum), OIDC token
  → POST /stream (Cloud Run, internal)   Firebase token + subscription check
      → check_security()                 regex pre-filter, then an LLM judge
      → deidentify_content()             Cloud DLP on the way in
      → LangGraph: triage → rag | general
      → deidentify_content()             Cloud DLP on the way out
```

Both `/chat` and `/stream` de-identify **output** as well as input. The frontend
proxy sends every message to `/stream`, so that parity matters — it was
previously the one path with no output DLP.

`get_real_ip()` reads the client IP from the **right** of `X-Forwarded-For`,
`TRUSTED_PROXY_HOPS` entries in (default 2, matching Google Cloud LB, which
appends `<client IP>, <GFE IP>`). Everything to the left of those is
caller-supplied. If you add another proxy in front of the LB, raise
`TRUSTED_PROXY_HOPS` or the limiter keys on a spoofable value.

---

## 9. Deploy

```bash
gcloud builds submit --config cloudbuild-backend.yaml
gcloud builds submit --config cloudbuild-frontend.yaml
```

The backend runs with `INGRESS_TRAFFIC_INTERNAL_ONLY`; only the frontend service
account holds `roles/run.invoker` on it. The frontend is
`INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER` behind the global LB.

---

## 10. Gemini context caching is currently inactive

`cache_manager.py` builds a Vertex **explicit context cache** for the system
instruction. Vertex enforces a per-model minimum token count for cached content
(1,024 for Flash-class models); the shipped `SYSTEM_INSTRUCTION_TEXT` is roughly
240 tokens, so the cache cannot be created.

`get_or_create_cache()` detects this up front, logs a warning and returns `None`,
and `rag_chain.py` takes the standard prompt path. Previously the create call was
issued, rejected, and the error swallowed — so the optimisation silently never
engaged and nothing indicated that.

To activate it, grow the instruction past `GEMINI_CACHE_MIN_TOKENS`
(env-overridable). **`CACHE_MODEL` must equal the model in `chains/rag_chain.py`**
or Vertex rejects the cached content at request time.

---

## 11. Troubleshooting

| Symptom | Cause |
|---|---|
| `ValueError: CRITICAL: Missing production secrets` on import | `DEBUG` is not `true` and a secret is absent. For local work export `DEBUG=true` |
| Whole pytest suite fails at collection | Same cause — `tests/conftest.py` handles it, so check it is being picked up |
| `next build` fails with `TS7016` on opossum | `@types/opossum` missing from devDependencies |
| Chat returns 403 | Firebase token valid but no `is_active` subscription row in Cloud SQL |
| Chat returns 503 "Service authentication unavailable" | The proxy could not mint a service-to-service OIDC token for the private backend |
| Backend 500s on the first request after idle | Cloud SQL dropped the pooled connection; `pool_pre_ping=True` should prevent this |
| Rate limit never triggers | `TRUSTED_PROXY_HOPS` does not match your actual proxy chain |
| Guardrail blocks a legitimate question | Expected. The regex stage is deliberately conservative and `tests/test_guardrails.py` pins that, including false positives on "DROP TABLE" in prose. The LLM judge is the context-aware stage |

---

## 12. Before you change anything

- **Generated SQL is not a thing here** — the agent queries pgvector, not raw SQL.
- **`validate_token_count` (`main.py`) keeps its counting outside the
  try/except.** With the `raise` inside a block guarded by `except Exception`,
  the exact tiktoken check caught its own rejection and fell through to the
  `len(text) // 4` estimate, so a 4,300-token payload passed the 2,000-token cap.
- **The guardrail regex list is pinned by tests.** `self.corrected_patterns` are
  additions; three of the original obfuscation patterns cannot match the attack
  they target, and the corrected versions sit alongside rather than replacing
  them, so the filter can only get stricter.
- **The per-process state is per-process.** The cache handle in `cache_manager.py`
  and the rate-limiter buckets live in the worker's memory, so a second Cloud Run
  instance has its own. Redis is already provisioned if you need to share them.
