##@ Declusor Labs

.PHONY: labs-build labs-run labs-stop labs-clean labs-status labs-lint \
        build-% run-% stop-% clean-% ssh-%

labs-build: ## Build all challenge container images
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) build

labs-run: ## Start all lab containers in background
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) run

labs-stop: ## Stop all running lab containers
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) stop

labs-clean: ## Stop and remove all lab containers and images
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) clean

labs-status: ## Display running state and ports of all lab containers
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) status

labs-lint: ## Lint lab shell scripts with shellcheck
	@$(MAKE) -C labs lint

build-% run-% stop-% clean-% ssh-%:
	@$(MAKE) -C labs CONTAINER_ENGINE=$(CONTAINER_ENGINE) $@
