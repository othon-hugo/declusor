# ==============================================================================
# Declusor Labs — Standalone Container Orchestration Makefile
# Can be run directly inside labs/ (e.g. `make build`, `make run`, `make ssh-01`)
# or delegated from the repository root (`make labs-build`, `make labs-run`).
# ==============================================================================
.DEFAULT_GOAL := help

CONTAINER_ENGINE ?= podman
BASE_IMAGE       := declusor-lab-base
LABS             := 01 02 03 04

.PHONY: help build-base build run stop clean status lint

help: ## Show available lab targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

build-base: ## Build shared base image (Alpine + OpenSSH + player + seed runner)
	@echo "[*] Building base image $(BASE_IMAGE)..."
	$(CONTAINER_ENGINE) build -f base/Containerfile -t $(BASE_IMAGE) base

define LAB_RULES
.PHONY: build-$(1) run-$(1) stop-$(1) clean-$(1) ssh-$(1)

build-$(1): build-base ## Build Lab $(1) ($(2)) image
	@echo "[*] Building image declusor-$(1)-$(2)..."
	$$(CONTAINER_ENGINE) build -f $(1)-$(2)/Containerfile -t declusor-$(1)-$(2) $(1)-$(2)

run-$(1): ## Start Lab $(1) ($(2)) container (SSH: $(3))
	@echo "[*] Starting declusor-$(1)-$(2) (SSH: $(3))..."
	$$(CONTAINER_ENGINE) run -d --rm \
		--name declusor-$(1)-$(2) \
		--hostname $(2) \
		--add-host=host.containers.internal:host-gateway \
		-p $(3):22 \
		$(4) \
		declusor-$(1)-$(2)

stop-$(1): ## Stop Lab $(1) ($(2)) container
	@echo "[*] Stopping declusor-$(1)-$(2)..."
	@$$(CONTAINER_ENGINE) stop declusor-$(1)-$(2) 2>/dev/null || true

clean-$(1): stop-$(1) ## Remove Lab $(1) ($(2)) container and image
	@echo "[*] Removing container and image declusor-$(1)-$(2)..."
	@$$(CONTAINER_ENGINE) rm -f declusor-$(1)-$(2) 2>/dev/null || true
	@$$(CONTAINER_ENGINE) rmi -f declusor-$(1)-$(2) 2>/dev/null || true

ssh-$(1): ## Connect via SSH to Lab $(1) ($(2)) on port $(3)
	ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null player@127.0.0.1 -p $(3)
endef

$(eval $(call LAB_RULES,01,skiff,2201,-p 8081:8081))
$(eval $(call LAB_RULES,02,draftsman,2202,-p 8082:8082))
$(eval $(call LAB_RULES,03,dockside,2203,-v /var/run/docker.sock:/var/run/docker.sock))
$(eval $(call LAB_RULES,04,leviathan,2204,--privileged))

build: $(addprefix build-,$(LABS)) ## Build all challenge container images

run: $(addprefix run-,$(LABS)) ## Start all lab containers in background

stop: $(addprefix stop-,$(LABS)) ## Stop all running lab containers

clean: $(addprefix clean-,$(LABS)) ## Stop and remove all lab containers and images
	@$(CONTAINER_ENGINE) rmi -f $(BASE_IMAGE) 2>/dev/null || true
	@echo "[+] Declusor labs environment completely wiped."

status: ## Display running state and ports of all lab containers
	@$(CONTAINER_ENGINE) ps -a --filter "name=declusor-" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

lint: ## Lint all lab shell scripts with shellcheck
	@command -v shellcheck >/dev/null || { echo "shellcheck is required for lab linting"; exit 1; }
	@find . -type f -name '*.sh' -exec shellcheck {} +
	@echo "[+] All lab shell scripts passed shellcheck."
