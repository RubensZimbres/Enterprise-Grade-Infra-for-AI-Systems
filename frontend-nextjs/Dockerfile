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

# Declare build-time arguments
ARG NEXT_PUBLIC_FIREBASE_API_KEY
ARG NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
ARG NEXT_PUBLIC_FIREBASE_PROJECT_ID
ARG NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET
ARG NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID
ARG NEXT_PUBLIC_FIREBASE_APP_ID

# Enforce explicit container build-time secrets and prevent empty or default fallbacks
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_API_KEY" ] || [ "$NEXT_PUBLIC_FIREBASE_API_KEY" = "PLACEHOLDER_KEY" ] || [ "$NEXT_PUBLIC_FIREBASE_API_KEY" = "" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_API_KEY must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN" ] || [ "$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN" = "" ] || [ "$NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN" = "your-project.firebaseapp.com" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_PROJECT_ID" ] || [ "$NEXT_PUBLIC_FIREBASE_PROJECT_ID" = "" ] || [ "$NEXT_PUBLIC_FIREBASE_PROJECT_ID" = "your-project-id" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_PROJECT_ID must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET" ] || [ "$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET" = "" ] || [ "$NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET" = "your-project.appspot.com" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID" ] || [ "$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID" = "" ] || [ "$NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID" = "1234567890" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi
RUN if [ -z "$NEXT_PUBLIC_FIREBASE_APP_ID" ] || [ "$NEXT_PUBLIC_FIREBASE_APP_ID" = "" ] || [ "$NEXT_PUBLIC_FIREBASE_APP_ID" = "1:1234567890:web:abcdef123456" ]; then \
      echo "ERROR: NEXT_PUBLIC_FIREBASE_APP_ID must be provided at build time and cannot be empty or placeholder!" && exit 1; \
    fi

# Set ENV variables for build context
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
