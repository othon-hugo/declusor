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
	$(UV) pip install --offline --no-cache --no-index --python $(CI_VENV)/bin/python --find-links dist --find-links plugins/implants/py_socket/dist --find-links plugins/implants/shell_socket/dist --find-links plugins/transports/tcp/dist --find-links plugins/transports/xor/dist --find-links plugins/transports/hmac/dist declusor
else
	python3 -m venv $(CI_VENV)
	$(CI_VENV)/bin/python -m pip install --no-cache-dir --no-index --find-links dist --find-links plugins/implants/py_socket/dist --find-links plugins/implants/shell_socket/dist --find-links plugins/transports/tcp/dist --find-links plugins/transports/xor/dist --find-links plugins/transports/hmac/dist declusor
endif
	$(CI_VENV)/bin/declusor --help > /dev/null
	@printf '%s\n' \
		'import importlib.metadata as m' \
		'from declusor import core' \
		'pytest_eps = [ep.name for ep in m.entry_points(group="pytest11")]' \
		'assert "declusor_testing" not in pytest_eps, f"Unexpected pytest11 entry point: {pytest_eps}"' \
		'core_version = m.version("declusor")' \
		'imp_mgr = core.ImplantManager()' \
		'imp_mgr.load_from_entry_points()' \
		'tx_mgr = core.TransportManager()' \
		'tx_mgr.load_from_entry_points()' \
		'imp = imp_mgr.names()' \
		'tx = tx_mgr.names()' \
		'assert {"shell_socket", "py_socket"}.issubset(imp), imp' \
		'assert {"tcp", "xor", "hmac"}.issubset(tx), tx' \
		'print("implants:", imp, "transports:", tx)' \
		'for name in ("py_socket", "shell_socket"):' \
		'    ext = imp_mgr.get(name)' \
		'    assert imp_mgr.get_source(name) == f"entry_point:{name}", imp_mgr.get_source(name)' \
		'    assert ext.version == core_version, f"{name}: {ext.version} != {core_version}"' \
		'for name in ("tcp", "xor", "hmac"):' \
		'    ext = tx_mgr.get(name)' \
		'    assert tx_mgr.get_source(name) == f"entry_point:{name}", tx_mgr.get_source(name)' \
		'    assert ext.version == core_version, f"{name}: {ext.version} != {core_version}"' \
		'for name in ("py_socket", "shell_socket"):' \
		'    for kind in ("stageless", "staged"):' \
		'        cfg = core.DeclusorParser("declusor").parse(imp_mgr, tx_mgr, ["127.0.0.1", "9000", "-i", name, "-t", "tcp", "-K", kind])' \
		'        ic = imp_mgr.get(name)' \
		'        tc = tx_mgr.get("tcp")' \
		'        ic.validate(cfg.implant)' \
		'        tc.validate(cfg.transport)' \
		'        conn = tc.build_runtime(cfg.transport).render_client_connector(ic.target_runtime)' \
		'        rt = ic.build_runtime(cfg.implant, client_connector=conn)' \
		'        assert rt.launcher.wrapped_text, f"Empty launcher for {name}/{kind}"' \
		'        assert rt.processor.load_all_libraries(), f"No libraries for {name}/{kind}"' \
		'        assets_dir = cfg.implant.filesystem.assets.resolve()' \
		'        assert "site-packages" in str(assets_dir), f"Assets escaped site-packages: {assets_dir}"' \
		'        assert not (assets_dir / ".ruff_cache").exists(), f".ruff_cache leaked into {assets_dir}"' \
		'        assert not (assets_dir / "ruff.toml").exists(), f"ruff.toml leaked into {assets_dir}"' \
		'        mod_path = rt.processor.find_module("discovery/system")' \
		'        assert mod_path is not None and "site-packages" in str(mod_path.resolve()), f"Invalid module path: {mod_path}"' \
		'print("Verified isolated wheel entry points, versions, launchers, libraries, modules, and clean assets.")' \
		| $(CI_VENV)/bin/python -

verify-release-tag: ## Verify RELEASE_TAG matches [project].version in root and all plugin pyproject.toml files
	@if [ -z "$(RELEASE_TAG)" ]; then \
		echo "Error: RELEASE_TAG is required (e.g. make verify-release-tag RELEASE_TAG=v0.3.1)" >&2; \
		exit 1; \
	fi
	@printf '%s\n' \
		'import sys, tomllib' \
		'from pathlib import Path' \
		'tag = sys.argv[1].removeprefix("v")' \
		'manifests = [Path("pyproject.toml"), *sorted(Path("plugins").glob("*/*/pyproject.toml"))]' \
		'for path in manifests:' \
		'    ver = tomllib.loads(path.read_text(encoding="utf-8"))["project"]["version"]' \
		'    assert tag == ver, f"Release tag {sys.argv[1]!r} does not match {path} version {ver!r}"' \
		'print(f"Verified release tag {sys.argv[1]} across {len(manifests)} manifests.")' \
		| python3 - "$(RELEASE_TAG)"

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
