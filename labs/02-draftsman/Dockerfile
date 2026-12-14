# ==============================================================================
# Lab 02: Draftsman (Difficulty: Medium)
# Focus: /proc runtime leaks, Redis/SQLite data exposure, and SUID PATH hijack
# ==============================================================================

# --- Stage 1: Compile SUID binary ---
FROM alpine:3.20 AS builder

RUN apk add --no-cache gcc musl-dev
COPY src/healthcheck.c /tmp/healthcheck.c
RUN gcc -O2 -Wall /tmp/healthcheck.c -o /tmp/healthcheck

# --- Stage 2: Runtime image ---
FROM declusor-lab-base

LABEL maintainer="Declusor" \
      description="Lab 02 - Draftsman: Runtime /proc Leaks, Redis & SUID PATH Hijacking" \
      level="medium"

RUN apk add --no-cache \
    python3 \
    redis \
    sqlite \
    procps

COPY --from=builder /tmp/healthcheck /usr/local/bin/healthcheck

COPY seeds/ /tmp/seeds/
RUN /usr/local/lib/declusor/apply-seeds.sh /tmp/seeds && rm -rf /tmp/seeds

COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 22 8082

ENTRYPOINT ["/entrypoint.sh"]
