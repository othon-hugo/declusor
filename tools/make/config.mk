# =============================================================================
# Configuration, Tooling Resolution & Target Validation
# =============================================================================
.DEFAULT_GOAL := help

UV               ?= $(shell command -v uv 2>/dev/null)
UV_LINK_MODE     ?= copy
VENV             ?= .venv
CI_VENV          ?= .ci-venv
RELEASE_DIR      ?= release-assets
RELEASE_TAG      ?=
TARGET           ?= declusor
PLUGIN           ?=
CONTAINER_ENGINE ?= podman

ifneq ($(strip $(UV)),)
    EXEC      := $(UV) run 
    PIP_EDIT  := $(UV) pip install --no-deps -e
    BUILD_CMD  = $(UV) build $(1) $(if $(2),--out-dir $(2))
else
    EXEC      := $(if $(wildcard $(VENV)/bin),$(VENV)/bin/,)
    PIP_EDIT  := $(EXEC)python -m pip install --no-deps -e
    BUILD_CMD  = $(EXEC)python -m build $(if $(2),--outdir $(2)) $(1)
endif

PYTEST_EXEC     := PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 $(EXEC)pytest --exitfirst
INVARIANTS_EXEC := PYTHONPATH=tools/scripts $(EXEC)python -m invariants
MDLINT_EXEC     := PYTHONPATH=tools/scripts $(EXEC)python -m mdlint

# =============================================================================
# Project Paths
# =============================================================================
PLUGIN_DIRS      := $(patsubst %/pyproject.toml,%,$(wildcard plugins/*/pyproject.toml))
PLUGIN_TEST_DIRS := $(wildcard plugins/*/tests)
UNIT_TEST_DIRS   := $(sort $(filter-out %/__pycache__,$(patsubst %/,%,$(wildcard tests/unit/*/))))

ifneq ($(strip $(PLUGIN)),)
    ifeq ($(filter plugins/$(PLUGIN),$(PLUGIN_DIRS)),)
        $(error Unknown PLUGIN='$(PLUGIN)'; available plugins: $(notdir $(PLUGIN_DIRS)))
    endif
    ifneq ($(filter declusor all,$(TARGET)),)
        $(error PLUGIN is only valid with TARGET=plugins or TARGET=plugin-assets)
    endif
endif

ifeq ($(TARGET),declusor)
    TARGET_PATH := .
    TEST_PATH := tests
else ifeq ($(TARGET),plugins)
    TARGET_PATH := $(if $(PLUGIN),plugins/$(PLUGIN),plugins)
    TEST_PATH := $(if $(PLUGIN),plugins/$(PLUGIN)/tests,plugins)
else ifeq ($(TARGET),plugin-assets)
    ASSET_PATH := $(if $(PLUGIN),plugins/$(PLUGIN)/assets,plugins)
else ifeq ($(TARGET),all)
else
    $(error Invalid TARGET='$(TARGET)'; use TARGET=declusor, plugins, plugin-assets, or all)
endif
