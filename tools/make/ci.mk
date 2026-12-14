##@ CI & Full Checks

.PHONY: check verify-distributions verify-release-tag collect-release-assets ci ci-fail \
        _check-declusor _check-implants _check-transports _check-assets

check: ## Run all applicable checks for the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _check-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _check-implants
else ifeq ($(TARGET),transports)
	$(MAKE) _check-transports
else ifeq ($(TARGET),implant-assets)
	$(MAKE) _check-assets
else ifeq ($(TARGET),all)
	$(MAKE) _check-declusor _check-implants _check-transports _check-assets
endif

_check-declusor:
	$(MAKE) _check-static-declusor _test-declusor TARGET=declusor

_check-implants:
	$(MAKE) _check-static-implants _test-implant TARGET=implants IMPLANT="$(IMPLANT)"

_check-transports:
	$(MAKE) _check-static-transports _test-transport TARGET=transports TRANSPORT="$(TRANSPORT)"

_check-assets:
	$(MAKE) _check-static-assets

verify-distributions: ## Install built wheels in an isolated pytest-free venv and verify CLI + entry-point discovery
	rm -rf $(CI_VENV)
ifneq ($(strip $(UV)),)
	$(UV) venv $(CI_VENV)
	$(UV) pip install --python $(CI_VENV)/bin/python --no-deps dist/*.whl plugins/implants/*/dist/*.whl plugins/transports/*/dist/*.whl
else
	python3 -m venv $(CI_VENV)
	$(CI_VENV)/bin/python -m pip install --no-deps dist/*.whl plugins/implants/*/dist/*.whl plugins/transports/*/dist/*.whl
endif
	$(CI_VENV)/bin/declusor --help > /dev/null
	$(CI_VENV)/bin/python -c 'from declusor import core; imp = core.ImplantManager().discover().names(); tx = core.TransportManager().discover().names(); assert {"shell_socket", "py_socket"}.issubset(imp), imp; assert {"tcp", "xor", "hmac"}.issubset(tx), tx; print("implants:", imp, "transports:", tx)'

verify-release-tag: ## Verify RELEASE_TAG matches [project].version in pyproject.toml
	@if [ -z "$(RELEASE_TAG)" ]; then \
		echo "Error: RELEASE_TAG is required (e.g. make verify-release-tag RELEASE_TAG=v0.3.1)" >&2; \
		exit 1; \
	fi
	@python3 -c 'import sys, tomllib; from pathlib import Path; tag = sys.argv[1].removeprefix("v"); ver = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]; assert tag == ver, f"Release tag {sys.argv[1]!r} does not match pyproject.toml version {ver!r}"; print(f"Verified release tag {sys.argv[1]} == {ver}")' "$(RELEASE_TAG)"

collect-release-assets: ## Collect core/implant/transport distributions and generate SHA256SUMS.txt
	rm -rf $(RELEASE_DIR)
	mkdir -p $(RELEASE_DIR)
	cp dist/*.whl dist/*.tar.gz plugins/implants/*/dist/*.whl plugins/implants/*/dist/*.tar.gz plugins/transports/*/dist/*.whl plugins/transports/*/dist/*.tar.gz $(RELEASE_DIR)/
	cd $(RELEASE_DIR) && sha256sum *.whl *.tar.gz > SHA256SUMS.txt

ci: ## Run the full local CI pipeline
	$(MAKE) check TARGET=all
	$(MAKE) package TARGET=all

ci-fail: ## Exit with failure status (used by CI status gate)
	@exit 1
