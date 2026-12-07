NAME_01       := declusor-01-skiff
HOST_01       := skiff
DIR_01        := docker/01-skiff
DOCKERFILE_01 := $(DIR_01)/skiff.dockerfile
PORT_SSH_01   := 2201
PORT_WEB_01   := 8081

.PHONY: build-01 run-01 stop-01 clean-01 ssh-01

build-01:
	@echo "[*] Building image $(NAME_01)..."
	$(CONTAINER_ENGINE) build -f $(DOCKERFILE_01) -t $(NAME_01) $(DIR_01)

run-01:
	@echo "[*] Starting $(NAME_01) (SSH: $(PORT_SSH_01), Web: $(PORT_WEB_01))..."
	$(CONTAINER_ENGINE) run -d --rm \
		--name $(NAME_01) \
		--hostname $(HOST_01) \
		--add-host=host.containers.internal:host-gateway \
		-p $(PORT_SSH_01):22 \
		-p $(PORT_WEB_01):8081 \
		$(NAME_01)

stop-01:
	@echo "[*] Stopping $(NAME_01)..."
	@$(CONTAINER_ENGINE) stop $(NAME_01) 2>/dev/null || true

clean-01: stop-01
	@echo "[*] Removing container and image $(NAME_01)..."
	@$(CONTAINER_ENGINE) rm -f $(NAME_01) 2>/dev/null || true
	@$(CONTAINER_ENGINE) rmi -f $(NAME_01) 2>/dev/null || true

ssh-01:
	ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null player@127.0.0.1 -p $(PORT_SSH_01)