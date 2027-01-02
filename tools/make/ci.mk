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

verify-distributions: ## Install built wheels in an isolated pytest-free venv and verify CLI, entry points, and launcher rendering
	rm -rf $(CI_VENV)
ifneq ($(strip $(UV)),)
	$(UV) venv $(CI_VENV)
	$(UV) pip install --offline --no-index --python $(CI_VENV)/bin/python --find-links dist --find-links plugins/implants/py_socket/dist --find-links plugins/implants/shell_socket/dist --find-links plugins/transports/tcp/dist --find-links plugins/transports/xor/dist --find-links plugins/transports/hmac/dist declusor
else
	python3 -m venv $(CI_VENV)
	$(CI_VENV)/bin/python -m pip install --no-index --find-links dist --find-links plugins/implants/py_socket/dist --find-links plugins/implants/shell_socket/dist --find-links plugins/transports/tcp/dist --find-links plugins/transports/xor/dist --find-links plugins/transports/hmac/dist declusor
endif
	$(CI_VENV)/bin/declusor --help > /dev/null
	$(CI_VENV)/bin/python -c 'import importlib.metadata as m; eps = [ep.name for ep in m.entry_points(group="pytest11")]; assert "declusor_testing" not in eps, f"Unexpected pytest11 entry point: {eps}"'
	$(CI_VENV)/bin/python -c 'from declusor import core; imp_mgr = core.ImplantManager().discover(); tx_mgr = core.TransportManager().discover(); imp = imp_mgr.names(); tx = tx_mgr.names(); assert {"shell_socket", "py_socket"}.issubset(imp), imp; assert {"tcp", "xor", "hmac"}.issubset(tx), tx; print("implants:", imp, "transports:", tx); [((cfg := core.DeclusorParser("declusor").parse(imp_mgr, tx_mgr, ["127.0.0.1", "9000", "-i", name, "-t", "tcp"])), (ic := imp_mgr.get(name)), (tc := tx_mgr.get("tcp")), ic.validate(cfg.implant), tc.validate(cfg.transport), (conn := tc.build_runtime(cfg.transport).render_client_connector(ic.target_runtime)), (rt := ic.build_runtime(cfg.implant, client_connector=conn)), (_check := rt.launcher.wrapped_text), (True if (_check and "site-packages" in str(cfg.implant.filesystem.launchers.resolve())) else (_ for _ in ()).throw(AssertionError(f"Invalid wheel launcher for {name}: {cfg.implant.filesystem.launchers}")))) for name in ("py_socket", "shell_socket")]'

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
