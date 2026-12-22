# ==============================================================================
# Declusor Labs — Shared Base Image
# Provides Alpine 3.20, OpenSSH, bash, low-privileged 'player' account,
# and the generic categorized seed runner (/usr/local/lib/declusor/apply-seeds.sh).
# ==============================================================================
FROM alpine:3.20

LABEL maintainer="Declusor" \
      description="Declusor Labs Shared Base Image"

RUN apk add --no-cache \
    openssh-server \
    bash

# Ensure OpenSSH loads drop-in configs from /etc/ssh/sshd_config.d/*.conf
RUN mkdir -p /etc/ssh/sshd_config.d \
    && grep -q '^Include /etc/ssh/sshd_config.d/\*\.conf' /etc/ssh/sshd_config \
       || printf '\nInclude /etc/ssh/sshd_config.d/*.conf\n' >> /etc/ssh/sshd_config \
    && ssh-keygen -A

# Create default low-privileged competitor account
RUN adduser -D -s /bin/bash player \
    && echo "player:declusor" | chpasswd

COPY rootfs/etc/ssh/sshd_config.d/10-declusor.conf /etc/ssh/sshd_config.d/10-declusor.conf
COPY scripts/apply-seeds.sh /usr/local/lib/declusor/apply-seeds.sh
RUN chmod 644 /etc/ssh/sshd_config.d/10-declusor.conf \
    && chmod 755 /usr/local/lib/declusor/apply-seeds.sh

WORKDIR /home/player
EXPOSE 22
