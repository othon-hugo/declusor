# ==============================================================================
# Lab 03: Dockside (Difficulty: Hard)
# Focus: IaC/CI-CD credential harvesting -> devops pivot -> Docker socket escape
# ==============================================================================
FROM declusor-lab-base

LABEL maintainer="Declusor" \
      description="Lab 03 - Dockside: IaC Artifacts & Docker Socket Container Escape" \
      level="hard"

RUN apk add --no-cache \
    openssh-client \
    python3 \
    jq \
    docker-cli

COPY seeds/ /tmp/seeds/
RUN /usr/local/lib/declusor/apply-seeds.sh /tmp/seeds && rm -rf /tmp/seeds

COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 22

ENTRYPOINT ["/entrypoint.sh"]
