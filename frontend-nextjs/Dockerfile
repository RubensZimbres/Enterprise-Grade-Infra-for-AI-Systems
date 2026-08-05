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

# Declare ARGs for build-time environment variables
ARG NEXT_PUBLIC_FIREBASE_API_KEY
ARG NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ARG NEXT_PUBLIC_FIREBASE_PROJECT_ID
ARG NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ARG NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ARG NEXT_PUBLIC_FIREBASE_APP_ID

# Enforce fail-fast policy for build-time secrets/arguments
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_API_KEY" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_PROJECT_ID" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID" ] || \
       [ -z "$NEXT_PUBLIC_FIREBASE_APP_ID" ]; then \
         echo "ERROR: Missing required Firebase build arguments!" && exit 1; \
    fi

# Set ENV variables from ARGs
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
