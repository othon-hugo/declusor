##@ CI & Full Checks

.PHONY: check verify-distributions verify-release-tag collect-release-assets ci ci-fail \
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

verify-release-tag: ## Verify RELEASE_TAG matches [project].version in pyproject.toml
	@if [ -z "$(RELEASE_TAG)" ]; then \
		echo "Error: RELEASE_TAG is required (e.g. make verify-release-tag RELEASE_TAG=v0.3.1)" >&2; \
		exit 1; \
	fi
	@$(EXEC)python -c 'import sys, tomllib; from pathlib import Path; tag = sys.argv[1].removeprefix("v"); ver = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]; assert tag == ver, f"Release tag {sys.argv[1]!r} does not match pyproject.toml version {ver!r}"; print(f"Verified release tag {sys.argv[1]} == {ver}")' "$(RELEASE_TAG)"

collect-release-assets: ## Collect core/plugin distributions and generate SHA256SUMS.txt
	rm -rf $(RELEASE_DIR)
	mkdir -p $(RELEASE_DIR)
	cp dist/*.whl dist/*.tar.gz plugins/*/dist/*.whl plugins/*/dist/*.tar.gz $(RELEASE_DIR)/
	@$(EXEC)python -c 'import hashlib, sys; from pathlib import Path; d = Path(sys.argv[1]); files = sorted([*d.glob("*.whl"), *d.glob("*.tar.gz")], key=lambda p: p.name); (d / "SHA256SUMS.txt").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files), encoding="utf-8")' "$(RELEASE_DIR)"

ci: ## Run the full local CI pipeline
	$(MAKE) check TARGET=all
	$(MAKE) package TARGET=all
	$(MAKE) verify-distributions

ci-fail: ## Exit with failure status (used by CI status gate)
	@exit 1
