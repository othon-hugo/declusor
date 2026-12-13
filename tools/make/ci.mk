##@ CI & Full Checks

.PHONY: check verify-distributions ci ci-fail \
        _check-declusor _check-plugins _check-assets

check: ## Run all applicable checks for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _check-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _check-plugins
else ifeq ($(TARGET),plugin-assets)
	$(MAKE) _check-assets
else ifeq ($(TARGET),all)
	$(MAKE) _check-declusor _check-plugins _check-assets
endif

_check-declusor:
	$(MAKE) _check-static-declusor _test-declusor TARGET=declusor

_check-plugins:
	$(MAKE) _check-static-plugins _test-plugin TARGET=plugins PLUGIN="$(PLUGIN)"

_check-assets:
	$(MAKE) _check-static-assets

verify-distributions: ## Install built wheels in an isolated venv and verify plugin discovery
	rm -rf $(CI_VENV)
ifneq ($(strip $(UV)),)
	$(UV) venv $(CI_VENV)
	$(UV) pip install --python $(CI_VENV)/bin/python 'pytest>=8.3.4,<9' dist/*.whl plugins/*/dist/*.whl
else
	python3 -m venv $(CI_VENV)
	$(CI_VENV)/bin/python -m pip install 'pytest>=8.3.4,<9' dist/*.whl plugins/*/dist/*.whl
endif
	$(CI_VENV)/bin/python -c 'from declusor import core; names = core.PluginManager().discover().names(); assert {"shell_socket", "py_socket"}.issubset(names), names; print(names)'

ci: ## Run the full local CI pipeline
	$(MAKE) check TARGET=all
	$(MAKE) package TARGET=all

ci-fail: ## Exit with failure status (used by CI status gate)
	@exit 1
