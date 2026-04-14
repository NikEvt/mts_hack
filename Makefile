CONFIG   := agent/model_config.yml
# Читаем имя модели прямо из YAML — без python, без лишних зависимостей
MODEL    := $(shell grep '^model:' $(CONFIG) | awk '{print $$2}')
COMPOSE  := docker-compose
# Переопределить: REGISTRY=ghcr.io/you make release
REGISTRY ?= localscript

.PHONY: up up-gpu up-full up-full-gpu down pull \
        build-bundled-gpu build-bundled-cpu build-bundled \
        push-bundled-gpu push-bundled-cpu push-bundled \
        release-gpu release-cpu release \
        eval eval-quick help

up: ## Запустить полный стек: ollama + agent (Mac / Linux CPU)
	MODEL_NAME="$(MODEL)" $(COMPOSE) up --build

up-gpu: ## Запустить полный стек с Nvidia GPU (Linux)
	MODEL_NAME="$(MODEL)" $(COMPOSE) -f docker-compose.yml -f docker-compose.gpu.yml up --build

up-full: ## Полный стек включая lua-sandbox (Mac)
	MODEL_NAME="$(MODEL)" $(COMPOSE) --profile full up --build

up-full-gpu: ## Полный стек с lua-sandbox и Nvidia GPU (Linux)
	MODEL_NAME="$(MODEL)" $(COMPOSE) -f docker-compose.yml -f docker-compose.gpu.yml --profile full up --build

down: ## Остановить все контейнеры
	$(COMPOSE) down

pull: ## Только скачать модель (ollama должна быть запущена)
	MODEL_NAME="$(MODEL)" $(COMPOSE) run --rm model-init

build-bundled-gpu: ## Собрать GPU-образы с запечённой моделью (7b)
	REGISTRY=$(REGISTRY) $(COMPOSE) -f docker-compose.bundled.yml build

build-bundled-cpu: ## Собрать CPU-образы с запечённой моделью (3b)
	REGISTRY=$(REGISTRY) $(COMPOSE) -f docker-compose.bundled.cpu.yml build

build-bundled: build-bundled-gpu build-bundled-cpu ## Собрать GPU + CPU bundled образы

push-bundled-gpu: ## Запушить GPU-образы в $(REGISTRY)
	REGISTRY=$(REGISTRY) $(COMPOSE) -f docker-compose.bundled.yml push

push-bundled-cpu: ## Запушить CPU-образы в $(REGISTRY)
	REGISTRY=$(REGISTRY) $(COMPOSE) -f docker-compose.bundled.cpu.yml push

push-bundled: push-bundled-gpu push-bundled-cpu ## Запушить GPU + CPU bundled образы

release-gpu: build-bundled-gpu push-bundled-gpu ## Собрать и запушить GPU (REGISTRY=... make release-gpu)

release-cpu: build-bundled-cpu push-bundled-cpu ## Собрать и запушить CPU (REGISTRY=... make release-cpu)

release: build-bundled push-bundled ## Собрать и запушить GPU + CPU (REGISTRY=... make release)

eval: ## Прогнать публичную выборку (8 задач)
	. venv/bin/activate && python eval/run_eval.py

eval-quick: ## Только задачи 1 и 2 (быстрая проверка)
	. venv/bin/activate && python eval/run_eval.py --only 1 2

help: ## Показать этот список команд
	@echo "Модель: $(MODEL)"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'
