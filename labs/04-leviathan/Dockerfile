# ==============================================================================
# Lab 04: Leviathan (Difficulty: Expert)
# Focus: Linux Capabilities, Core Dump Forensics, K8s Secrets & Privileged Escape
# ==============================================================================
FROM declusor-lab-base

LABEL maintainer="Declusor" \
      description="Lab 04 - Leviathan: Capabilities, Crash Dumps & Privileged Breakout" \
      level="expert"

RUN apk add --no-cache \
    openssh-client \
    python3 \
    procps \
    util-linux \
    coreutils \
    binutils \
    tar \
    libcap

COPY seeds/ /tmp/seeds/
RUN /usr/local/lib/declusor/apply-seeds.sh /tmp/seeds && rm -rf /tmp/seeds

COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 22

ENTRYPOINT ["/entrypoint.sh"]
