##@ Testing & Verification

.PHONY: test _test-declusor _test-plugins _test-plugin

test: ## Test the selected TARGET
ifeq ($(TARGET),declusor)
	$(MAKE) _test-declusor
else ifeq ($(TARGET),plugins)
	$(MAKE) _test-plugin
else ifeq ($(TARGET),all)
	$(MAKE) _test-declusor _test-plugins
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

_test-plugins:
	@for dir in $(PLUGIN_TEST_DIRS); do \
		echo "==> Running plugin tests in $$dir..."; \
		$(PYTEST_EXEC) "$$dir" || exit 1; \
	done

_test-plugin:
	@if [ -n "$(PLUGIN)" ]; then \
		$(PYTEST_EXEC) "plugins/$(PLUGIN)/tests"; \
	else \
		$(MAKE) _test-plugins; \
	fi
