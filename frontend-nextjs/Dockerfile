# Dockerfile

# 1. Install dependencies
FROM node:20-slim AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci

# 2. Build the app
FROM node:20-slim AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Declare build-time arguments (must be explicitly passed)
ARG NEXT_PUBLIC_FIREBASE_API_KEY
ARG NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ARG NEXT_PUBLIC_FIREBASE_PROJECT_ID
ARG NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ARG NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ARG NEXT_PUBLIC_FIREBASE_APP_ID

# Build-time validation: Fail-fast if any required build-time secrets are empty or missing
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_API_KEY" ] || [ "$NEXT_PUBLIC_FIREBASE_API_KEY" = "PLACEHOLDER_KEY" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_PROJECT_ID" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_APP_ID" ]; then \
         echo "ERROR: Missing or default placeholder build-time secrets/arguments." && exit 1; \
       fi

# Set ENV variables from build arguments
ENV NEXT_PUBLIC_FIREBASE_API_KEY=$NEXT_PUBLIC_FIREBASE_API_KEY
ENV NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ENV NEXT_PUBLIC_FIREBASE_PROJECT_ID=$NEXT_PUBLIC_FIREBASE_PROJECT_ID
ENV NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ENV NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ENV NEXT_PUBLIC_FIREBASE_APP_ID=$NEXT_PUBLIC_FIREBASE_APP_ID

RUN npm run build

# 3. Run the app
FROM node:20-slim AS runner
WORKDIR /app
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./package.json

# Expose the port and start the app
EXPOSE 3000
CMD ["npm", "start"]
