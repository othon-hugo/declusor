##@ Setup & Packaging

.PHONY: install install-shellcheck package clean \
        _install-declusor _install-plugins _package-declusor _package-plugins

install: ## Install the selected TARGET (default: declusor)
ifeq ($(TARGET),declusor)
	$(MAKE) _install-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _install-plugins
else ifeq ($(TARGET),all)
	$(MAKE) _install-declusor _install-plugins
else
	$(error TARGET=$(TARGET) does not support install)
endif

_install-declusor:
ifneq ($(strip $(UV)),)
	$(UV) sync --link-mode=$(UV_LINK_MODE) $(if $(CI),--frozen,)
else ifneq ($(wildcard $(VENV)),)
	$(EXEC)python -m pip install -e ".[dev,testing]"
else
	@echo "Notice: uv not found and $(VENV) does not exist; create $(VENV) or install uv."
endif

_install-plugins:
	@set -e; \
		if [ -n "$(PLUGIN)" ]; then \
			$(PIP_EDIT) "plugins/$(PLUGIN)"; \
		else \
			for dir in $(PLUGIN_DIRS); do \
				echo "==> Installing plugin $$dir..."; \
				$(PIP_EDIT) "$$dir"; \
			done; \
		fi

install-shellcheck: ## Install shellcheck via apt-get (for CI/Linux environments)
	sudo apt-get update && sudo apt-get install --yes shellcheck

package: ## Build packages for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _package-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _package-plugins
else ifeq ($(TARGET),all)
	$(MAKE) _package-declusor _package-plugins
else
	$(error TARGET=$(TARGET) does not support package)
endif

_package-declusor:
	rm -rf dist
	$(call BUILD_CMD,.,)

_package-plugins:
	@set -e; \
		if [ -n "$(PLUGIN)" ]; then \
			echo "==> Building plugin plugins/$(PLUGIN)..."; \
			rm -rf "plugins/$(PLUGIN)/dist"; \
			$(call BUILD_CMD,"plugins/$(PLUGIN)","plugins/$(PLUGIN)/dist"); \
		else \
			for dir in $(PLUGIN_DIRS); do \
				echo "==> Building plugin $$dir..."; \
				rm -rf "$$dir/dist"; \
				$(call BUILD_CMD,"$$dir","$$dir/dist"); \
			done; \
		fi

clean: ## Remove build artifacts and tool caches
	rm -rf build/ dist/ $(RELEASE_DIR)/ $(CI_VENV)/ .pytest_cache/ .mypy_cache/ .ruff_cache/
	find . -type d \( -name "__pycache__" -o -name "*.egg-info" \) -prune -exec rm -rf {} + 2>/dev/null || true
	find plugins -mindepth 2 -maxdepth 2 -type d -name "dist" -exec rm -rf {} + 2>/dev/null || true
