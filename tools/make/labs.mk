##@ Declusor Labs

include docker/01-skiff/skiff.mk
include docker/02-draftsman/draftsman.mk
include docker/03-dockside/dockside.mk
include docker/04-leviathan/leviathan.mk

LABS := 01 02 03 04

.PHONY: labs-build labs-run labs-stop labs-clean labs-status

labs-build: $(addprefix build-,$(LABS)) ## Build all challenge container images
labs-run: $(addprefix run-,$(LABS)) ## Start all lab containers in background
labs-stop: $(addprefix stop-,$(LABS)) ## Stop all running lab containers
labs-clean: $(addprefix clean-,$(LABS)) ## Stop and remove all lab containers and images
	@echo "[+] Declusor environment completely wiped."
labs-status: ## Display running state and ports of all lab containers
	@$(CONTAINER_ENGINE) ps -a --filter "name=declusor-" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
