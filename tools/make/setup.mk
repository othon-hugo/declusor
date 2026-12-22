##@ Setup & Packaging

.PHONY: install install-shellcheck install-hooks uninstall-hooks new-implant new-transport package clean \
        _install-declusor _install-implants _install-transports \
        _package-declusor _package-implants _package-transports

install: ## Install the selected TARGET (default: declusor)
ifeq ($(TARGET),declusor)
	$(MAKE) _install-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _install-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _install-transports
else ifeq ($(TARGET),all)
	$(MAKE) _install-declusor _install-implants _install-transports
else
	$(error TARGET=$(TARGET) does not support install)
endif

_install-declusor:
ifneq ($(strip $(UV)),)
	$(UV) sync --link-mode=$(UV_LINK_MODE)
else ifneq ($(wildcard $(VENV)),)
	$(EXEC)python -m pip install -e ".[dev,testing]"
else
	@echo "Notice: uv not found and $(VENV) does not exist; create $(VENV) or install uv."
endif

_install-implants:
	@set -e; \
		if [ -n "$(IMPLANT)" ]; then \
			$(PIP_EDIT) "plugins/implants/$(IMPLANT)"; \
		else \
			for dir in $(IMPLANT_DIRS); do \
				echo "==> Installing implant $$dir..."; \
				$(PIP_EDIT) "$$dir"; \
			done; \
		fi

_install-transports:
	@set -e; \
		if [ -n "$(TRANSPORT)" ]; then \
			$(PIP_EDIT) "plugins/transports/$(TRANSPORT)"; \
		else \
			for dir in $(TRANSPORT_DIRS); do \
				echo "==> Installing transport $$dir..."; \
				$(PIP_EDIT) "$$dir"; \
			done; \
		fi

install-shellcheck: ## Install shellcheck via apt-get (for CI/Linux environments)
	sudo apt-get update && sudo apt-get install --yes shellcheck

install-hooks: ## Enable repository git pre-commit hooks (.githooks)
	git config core.hooksPath .githooks
	@echo "Git hooks enabled (core.hooksPath=.githooks). Run 'make uninstall-hooks' to disable."

uninstall-hooks: ## Disable repository git pre-commit hooks
	git config --unset core.hooksPath || true
	@echo "Git hooks disabled."

new-implant: ## Scaffold a new implant plugin (usage: make new-implant NAME=<name> [OUT_DIR=<dir>])
	@test -n "$(NAME)" || { echo "Usage: make new-implant NAME=<snake_case_name> [OUT_DIR=<dir>]"; exit 1; }
	$(SCAFFOLD_EXEC) implant --name "$(NAME)" $(if $(OUT_DIR),--out-dir "$(OUT_DIR)",)

new-transport: ## Scaffold a new transport plugin (usage: make new-transport NAME=<name> [OUT_DIR=<dir>])
	@test -n "$(NAME)" || { echo "Usage: make new-transport NAME=<snake_case_name> [OUT_DIR=<dir>]"; exit 1; }
	$(SCAFFOLD_EXEC) transport --name "$(NAME)" $(if $(OUT_DIR),--out-dir "$(OUT_DIR)",)

package: ## Build packages for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _package-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _package-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _package-transports
else ifeq ($(TARGET),all)
	$(MAKE) _package-declusor _package-implants _package-transports
else
	$(error TARGET=$(TARGET) does not support package)
endif

_package-declusor:
	$(call BUILD_CMD,.,)

_package-implants:
	@set -e; \
		if [ -n "$(IMPLANT)" ]; then \
			echo "==> Building implant plugins/implants/$(IMPLANT)..."; \
			$(call BUILD_CMD,"plugins/implants/$(IMPLANT)","plugins/implants/$(IMPLANT)/dist"); \
		else \
			for dir in $(IMPLANT_DIRS); do \
				echo "==> Building implant $$dir..."; \
				$(call BUILD_CMD,"$$dir","$$dir/dist"); \
			done; \
		fi

_package-transports:
	@set -e; \
		if [ -n "$(TRANSPORT)" ]; then \
			echo "==> Building transport plugins/transports/$(TRANSPORT)..."; \
			$(call BUILD_CMD,"plugins/transports/$(TRANSPORT)","plugins/transports/$(TRANSPORT)/dist"); \
		else \
			for dir in $(TRANSPORT_DIRS); do \
				echo "==> Building transport $$dir..."; \
				$(call BUILD_CMD,"$$dir","$$dir/dist"); \
			done; \
		fi

clean: ## Remove build artifacts and tool caches
	rm -rf build/ dist/ $(RELEASE_DIR)/ $(CI_VENV)/ .pytest_cache/ .mypy_cache/ .ruff_cache/
	find . -type d \( -name "__pycache__" -o -name "*.egg-info" \) -prune -exec rm -rf {} + 2>/dev/null || true
	find plugins/implants plugins/transports -mindepth 2 -maxdepth 3 -type d \( -name "dist" -o -name ".pytest_cache" -o -name ".mypy_cache" -o -name ".ruff_cache" \) -prune -exec rm -rf {} + 2>/dev/null || true
