##@ Quality & Static Analysis

.PHONY: format compile check-invariants lint-markdown lint-shell check-static \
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
	$(EXEC)ruff format src tests tools conftest.py
	$(EXEC)ruff check src tests tools conftest.py --fix

_format-plugins:
	$(EXEC)ruff format $(TARGET_PATH)
	$(EXEC)ruff check $(TARGET_PATH) --fix

_format-check-declusor:
	$(EXEC)ruff format src tests tools conftest.py --check

_format-check-plugins:
	$(EXEC)ruff format $(TARGET_PATH) --check

_lint-declusor:
	$(EXEC)ruff check src tests tools conftest.py

_lint-plugins:
	$(EXEC)ruff check $(TARGET_PATH)

_lint-assets:
	@set -e; \
		for dir in $(if $(PLUGIN),plugins/$(PLUGIN)/assets,plugins/*/assets); do \
			[ -d "$$dir" ] || continue; \
			if [ -n "$$(find "$$dir" -type f -name '*.sh' -print -quit)" ]; then \
				find "$$dir" -type f -name '*.sh' -exec $(EXEC)shellcheck {} +; \
			fi; \
			if [ -f "$$dir/ruff.toml" ]; then \
				$(EXEC)ruff check --config "$$dir/ruff.toml" "$$dir"; \
			fi; \
		done

_type-check-declusor:
	$(EXEC)mypy src tests tools conftest.py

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
	$(EXEC)python -m compileall -q src tests tools

_compile-plugins:
	$(EXEC)python -m compileall -q -x '/assets/' $(TARGET_PATH)

_compile-assets:
	@set -e; \
		for dir in $(if $(PLUGIN),plugins/$(PLUGIN)/assets,plugins/*/assets); do \
			[ -d "$$dir" ] || continue; \
			if [ -n "$$(find "$$dir" -type f -name '*.sh' -print -quit)" ]; then \
				find "$$dir" -type f -name '*.sh' -exec bash -n {} +; \
			fi; \
			$(EXEC)python -c 'import ast, sys; from pathlib import Path; root = Path(sys.argv[1]); b = {"list", "dict", "set", "frozenset", "tuple", "type"}; \
check = lambda n, p: [(_ for _ in ()).throw(AssertionError(f"PEP 604 union in {p}")) if isinstance(s, ast.BinOp) and isinstance(s.op, ast.BitOr) else (_ for _ in ()).throw(AssertionError(f"PEP 585 generic {s.value.id}[...] in {p}")) if isinstance(s, ast.Subscript) and isinstance(s.value, ast.Name) and s.value.id in b else None for s in (ast.walk(n) if n is not None else ())]; \
[([check(nd.annotation, f) for nd in ast.walk(t) if isinstance(nd, ast.AnnAssign)], [check(nd.returns, f) or [check(a.annotation, f) for a in (nd.args.posonlyargs + nd.args.args + nd.args.kwonlyargs + ([nd.args.vararg] if nd.args.vararg else []) + ([nd.args.kwarg] if nd.args.kwarg else []))] for nd in ast.walk(t) if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef))]) for f in sorted(root.rglob("*.py")) for t in (ast.parse(f.read_text(encoding="utf-8"), filename=str(f), feature_version=(3, 6)),)]' "$$dir"; \
		done

check-invariants: ## Verify 1:1 unit-test parity, layer boundaries, zero runtime deps, test isolation, CI, and READMEs
	$(INVARIANTS_EXEC)

lint-markdown: ## Validate Markdown links, code fences, headings, and EOF newlines
	$(MDLINT_EXEC)

lint-shell: ## Lint repository shell scripts (docker/*/*.sh) with ShellCheck and bash -n
	@if [ -d docker ] && [ -n "$$(find docker -type f -name '*.sh' -print -quit)" ]; then \
		find docker -type f -name '*.sh' -exec $(EXEC)shellcheck --severity=style {} +; \
		find docker -type f -name '*.sh' -exec bash -n {} +; \
	fi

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
	$(MAKE) _format-check-declusor _lint-declusor _type-check-declusor _compile-declusor check-invariants lint-markdown lint-shell TARGET=declusor

_check-static-plugins:
	$(MAKE) _format-check-plugins _lint-plugins _type-check-plugins _compile-plugins TARGET=plugins PLUGIN="$(PLUGIN)"

_check-static-assets:
	$(MAKE) _lint-assets _compile-assets TARGET=plugin-assets PLUGIN="$(PLUGIN)"
