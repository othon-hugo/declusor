##@ Help

.PHONY: help

help: ## Display this help message
	@awk 'BEGIN { \
		FS = ":.*##"; \
		printf "\n\033[1mUsage:\033[0m\n  make \033[36m<target>\033[0m [TARGET=declusor|implants|implant-assets|transports|all] [IMPLANT=<name>] [TRANSPORT=<name>]\n" \
	} \
	/^[a-zA-Z0-9-]+:.*?##/ { \
		printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2 \
	} \
	/^##@/ { \
		printf "\n\033[1m%s\033[0m\n", substr($$0, 5) \
	}' $(MAKEFILE_LIST)
	@printf "\nExamples:\n  make check\n  make check-static\n  make check-invariants\n  make lint-markdown\n  make check TARGET=implants IMPLANT=py_socket\n  make check TARGET=implant-assets\n  make check TARGET=transports TRANSPORT=hmac\n  make package TARGET=all\n"
