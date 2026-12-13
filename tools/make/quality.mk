##@ Quality & Static Analysis

.PHONY: format compile check-invariants lint-markdown check-static \
        _format-declusor _format-plugins _format-check-declusor _format-check-plugins \
        _lint-declusor _lint-plugins _lint-assets _type-check-declusor _type-check-plugins \
        _compile-declusor _compile-plugins _compile-assets \
        _check-static-declusor _check-static-plugins _check-static-assets

format: ## Format the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _format-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _format-plugins
else ifeq ($(TARGET),all)
	$(MAKE) format TARGET=declusor
	$(MAKE) format TARGET=plugins
else
	$(error TARGET=$(TARGET) does not support format)
endif

_format-declusor:
	$(EXEC)ruff format .
	$(EXEC)ruff check . --fix

_format-plugins:
	$(EXEC)ruff format $(TARGET_PATH)
	$(EXEC)ruff check $(TARGET_PATH) --fix

_format-check-declusor:
	$(EXEC)ruff format . --check

_format-check-plugins:
	$(EXEC)ruff format $(TARGET_PATH) --check

_lint-declusor:
	$(EXEC)ruff check .

_lint-plugins:
	$(EXEC)ruff check $(TARGET_PATH)

_lint-assets:
	@command -v shellcheck >/dev/null || { echo "shellcheck is required for TARGET=plugin-assets"; exit 1; }
	@set -e; \
		for dir in $(if $(PLUGIN),plugins/$(PLUGIN)/assets,plugins/*/assets); do \
			[ -d "$$dir" ] || continue; \
			find "$$dir" -type f -name '*.sh' -exec shellcheck {} +; \
		done

_type-check-declusor:
	$(EXEC)mypy .

_type-check-plugins:
	$(EXEC)mypy $(TARGET_PATH)

compile: ## Compile Python files for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _compile-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _compile-plugins
else ifeq ($(TARGET),plugin-assets)
	$(MAKE) _compile-assets
else ifeq ($(TARGET),all)
	$(MAKE) _compile-declusor _compile-plugins _compile-assets
endif

_compile-declusor:
	$(EXEC)python -m compileall -q .

_compile-plugins:
	$(EXEC)python -m compileall -q $(TARGET_PATH)

_compile-assets:
	@set -e; \
		for dir in $(if $(PLUGIN),plugins/$(PLUGIN)/assets,plugins/*/assets); do \
			[ -d "$$dir" ] || continue; \
			find "$$dir" -type f -name '*.py' -exec $(EXEC)python -m py_compile {} +; \
		done

check-invariants: ## Verify 1:1 unit-test parity, layer boundaries, zero runtime deps, test isolation, CI, and READMEs
	$(INVARIANTS_EXEC)

lint-markdown: ## Validate Markdown links, code fences, headings, and EOF newlines
	$(MDLINT_EXEC)

check-static: ## Run formatting, lint, type, compile, markdown, and invariant checks without tests
ifeq ($(TARGET),declusor)
	$(MAKE) _check-static-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _check-static-plugins
else ifeq ($(TARGET),plugin-assets)
	$(MAKE) _check-static-assets
else ifeq ($(TARGET),all)
	$(MAKE) _check-static-declusor _check-static-plugins _check-static-assets
endif

_check-static-declusor:
	$(MAKE) _format-check-declusor _lint-declusor _type-check-declusor _compile-declusor check-invariants lint-markdown TARGET=declusor

_check-static-plugins:
	$(MAKE) _format-check-plugins _lint-plugins _type-check-plugins _compile-plugins TARGET=plugins PLUGIN="$(PLUGIN)"

_check-static-assets:
	$(MAKE) _lint-assets _compile-assets TARGET=plugin-assets PLUGIN="$(PLUGIN)"
