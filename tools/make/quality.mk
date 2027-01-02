##@ Quality & Static Analysis

.PHONY: format compile check-invariants lint-markdown check-static \
        _format-declusor _format-implants _format-transports \
        _format-check-declusor _format-check-implants _format-check-transports \
        _lint-declusor _lint-implants _lint-transports _lint-assets \
        _type-check-declusor _type-check-implants _type-check-transports \
        _compile-declusor _compile-implants _compile-transports _compile-assets \
        _check-static-declusor _check-static-implants _check-static-transports _check-static-assets

format: ## Format the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _format-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _format-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _format-transports
else ifeq ($(TARGET),all)
	$(MAKE) format TARGET=declusor
	$(MAKE) format TARGET=implants
	$(MAKE) format TARGET=transports
else
	$(error TARGET=$(TARGET) does not support format)
endif

_format-declusor:
	$(EXEC)ruff format .
	$(EXEC)ruff check . --fix

_format-implants:
	$(EXEC)ruff format $(TARGET_PATH)
	$(EXEC)ruff check $(TARGET_PATH) --fix

_format-transports:
	$(EXEC)ruff format $(TARGET_PATH)
	$(EXEC)ruff check $(TARGET_PATH) --fix

_format-check-declusor:
	$(EXEC)ruff format . --check

_format-check-implants:
	$(EXEC)ruff format $(TARGET_PATH) --check

_format-check-transports:
	$(EXEC)ruff format $(TARGET_PATH) --check

_lint-declusor:
	$(EXEC)ruff check .

_lint-implants:
	$(EXEC)ruff check $(TARGET_PATH)

_lint-transports:
	$(EXEC)ruff check $(TARGET_PATH)

_lint-assets:
	@set -e; \
		for dir in $(if $(IMPLANT),plugins/implants/$(IMPLANT)/src/*/assets,plugins/implants/*/src/*/assets); do \
			[ -d "$$dir" ] || continue; \
			if find "$$dir" -type f -name '*.sh' | grep -q .; then \
				command -v shellcheck >/dev/null || { echo "shellcheck is required for shell assets in $$dir"; exit 1; }; \
				find "$$dir" -type f -name '*.sh' -exec shellcheck {} +; \
			fi; \
			if [ -f "$$dir/ruff.toml" ]; then \
				$(EXEC)ruff check --no-cache --config "$$dir/ruff.toml" "$$dir"; \
			fi; \
		done

_type-check-declusor:
	$(EXEC)mypy .

_type-check-implants:
	$(EXEC)mypy $(TARGET_PATH)

_type-check-transports:
	$(EXEC)mypy $(TARGET_PATH)

compile: ## Compile Python files for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _compile-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _compile-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _compile-transports
else ifeq ($(TARGET),implant-assets)
	$(MAKE) _compile-assets
else ifeq ($(TARGET),all)
	$(MAKE) _compile-declusor _compile-implants _compile-transports _compile-assets
endif

_compile-declusor:
	$(EXEC)python -m compileall -q .

_compile-implants:
	$(EXEC)python -m compileall -q $(TARGET_PATH)

_compile-transports:
	$(EXEC)python -m compileall -q $(TARGET_PATH)

_compile-assets:
	@set -e; \
		for dir in $(if $(IMPLANT),plugins/implants/$(IMPLANT)/src/*/assets,plugins/implants/*/src/*/assets); do \
			[ -d "$$dir" ] || continue; \
			find "$$dir" -type f -name '*.py' -exec $(EXEC)python -m py_compile {} +; \
		done

check-invariants: ## Verify 1:1 unit-test parity, layer boundaries, zero runtime deps, extension isolation, CI, and READMEs
	$(INVARIANTS_EXEC)

lint-markdown: ## Validate Markdown links, code fences, headings, and EOF newlines
	$(MDLINT_EXEC)

check-static: ## Run formatting, lint, type, compile, markdown, and invariant checks without tests
ifeq ($(TARGET),declusor)
	$(MAKE) _check-static-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _check-static-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _check-static-transports
else ifeq ($(TARGET),implant-assets)
	$(MAKE) _check-static-assets
else ifeq ($(TARGET),all)
	$(MAKE) _check-static-declusor _check-static-implants _check-static-transports _check-static-assets
endif

_check-static-declusor:
	$(MAKE) _format-check-declusor _lint-declusor _type-check-declusor _compile-declusor check-invariants lint-markdown TARGET=declusor

_check-static-implants:
	$(MAKE) _format-check-implants _lint-implants _type-check-implants _compile-implants TARGET=implants IMPLANT="$(IMPLANT)"

_check-static-transports:
	$(MAKE) _format-check-transports _lint-transports _type-check-transports _compile-transports TARGET=transports TRANSPORT="$(TRANSPORT)"

_check-static-assets:
	$(MAKE) _lint-assets _compile-assets TARGET=implant-assets IMPLANT="$(IMPLANT)"
