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
IMPLANT          ?=
TRANSPORT        ?=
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
IMPLANT_DIRS       := $(patsubst %/pyproject.toml,%,$(wildcard plugins/implants/*/pyproject.toml))
IMPLANT_TEST_DIRS  := $(wildcard plugins/implants/*/tests)
TRANSPORT_DIRS     := $(patsubst %/pyproject.toml,%,$(wildcard plugins/transports/*/pyproject.toml))
TRANSPORT_TEST_DIRS := $(wildcard plugins/transports/*/tests)
UNIT_TEST_DIRS     := $(sort $(filter-out %/__pycache__,$(patsubst %/,%,$(wildcard tests/unit/*/))))

ifneq ($(strip $(IMPLANT)),)
    ifeq ($(filter plugins/implants/$(IMPLANT),$(IMPLANT_DIRS)),)
        $(error Unknown IMPLANT='$(IMPLANT)'; available implants: $(notdir $(IMPLANT_DIRS)))
    endif
    ifneq ($(filter declusor transports all,$(TARGET)),)
        $(error IMPLANT is only valid with TARGET=implants or TARGET=implant-assets)
    endif
endif

ifneq ($(strip $(TRANSPORT)),)
    ifeq ($(filter plugins/transports/$(TRANSPORT),$(TRANSPORT_DIRS)),)
        $(error Unknown TRANSPORT='$(TRANSPORT)'; available transports: $(notdir $(TRANSPORT_DIRS)))
    endif
    ifneq ($(filter declusor implants implant-assets all,$(TARGET)),)
        $(error TRANSPORT is only valid with TARGET=transports)
    endif
endif

ifeq ($(TARGET),declusor)
    TARGET_PATH := .
    TEST_PATH := tests
else ifeq ($(TARGET),implants)
    TARGET_PATH := $(if $(IMPLANT),plugins/implants/$(IMPLANT),plugins/implants)
    TEST_PATH := $(if $(IMPLANT),plugins/implants/$(IMPLANT)/tests,plugins/implants)
else ifeq ($(TARGET),implant-assets)
    ASSET_PATH := $(if $(IMPLANT),plugins/implants/$(IMPLANT)/assets,plugins/implants)
else ifeq ($(TARGET),transports)
    TARGET_PATH := $(if $(TRANSPORT),plugins/transports/$(TRANSPORT),plugins/transports)
    TEST_PATH := $(if $(TRANSPORT),plugins/transports/$(TRANSPORT)/tests,plugins/transports)
else ifeq ($(TARGET),all)
else
    $(error Invalid TARGET='$(TARGET)'; use TARGET=declusor, implants, implant-assets, transports, or all)
endif
