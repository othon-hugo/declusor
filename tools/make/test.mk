##@ Testing & Verification

.PHONY: test _test-declusor _test-implants _test-implant _test-transports _test-transport

test: ## Test the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _test-declusor
else ifeq ($(TARGET),implants)
	$(MAKE) _test-implant
else ifeq ($(TARGET),transports)
	$(MAKE) _test-transport
else ifeq ($(TARGET),all)
	$(MAKE) _test-declusor _test-implants _test-transports
else
	$(error TARGET=$(TARGET) does not support test)
endif

_test-declusor:
	@set -e; \
	for dir in $(UNIT_TEST_DIRS); do \
		echo "==> Running unit tests in $$dir..."; \
		$(PYTEST_EXEC) "$$dir"; \
	done
	@echo "==> Running integration tests in tests/integration..."; \
	$(PYTEST_EXEC) tests/integration
	@echo "==> Running e2e tests in tests/e2e..."; \
	$(PYTEST_EXEC) tests/e2e

_test-implants:
	@for dir in $(IMPLANT_TEST_DIRS); do \
		echo "==> Running implant tests in $$dir..."; \
		$(PYTEST_EXEC) "$$dir" || exit 1; \
	done

_test-implant:
	@if [ -n "$(IMPLANT)" ]; then \
		$(PYTEST_EXEC) "plugins/implants/$(IMPLANT)/tests"; \
	else \
		$(MAKE) _test-implants; \
	fi

_test-transports:
	@for dir in $(TRANSPORT_TEST_DIRS); do \
		echo "==> Running transport tests in $$dir..."; \
		$(PYTEST_EXEC) "$$dir" || exit 1; \
	done

_test-transport:
	@if [ -n "$(TRANSPORT)" ]; then \
		$(PYTEST_EXEC) "plugins/transports/$(TRANSPORT)/tests"; \
	else \
		$(MAKE) _test-transports; \
	fi
