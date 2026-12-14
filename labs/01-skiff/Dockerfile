# ==============================================================================
# Lab 01: Skiff (Difficulty: Easy)
# Focus: Web/Dev hygiene, sensitive developer artifacts, and multi-path PrivEsc
# ==============================================================================
FROM declusor-lab-base

LABEL maintainer="Declusor" \
      description="Lab 01 - Skiff: Legacy Web Node & Multi-path Local PrivEsc" \
      level="easy"

RUN apk add --no-cache \
    nginx \
    sudo \
    curl \
    git \
    findutils \
    coreutils \
    less \
    gawk \
    tar

COPY seeds/ /tmp/seeds/
RUN /usr/local/lib/declusor/apply-seeds.sh /tmp/seeds && rm -rf /tmp/seeds

COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 22 8081

ENTRYPOINT ["/entrypoint.sh"]
