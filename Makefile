CONFIG  := agent/model_config.yml
# Читаем имя модели прямо из YAML — без python, без лишних зависимостей
MODEL   := $(shell grep '^model:' $(CONFIG) | awk '{print $$2}')
COMPOSE := docker-compose

.PHONY: up up-full down pull eval help

up: ## Поднять Ollama и скачать модель (Mac / Linux CPU)
	MODEL_NAME="$(MODEL)" $(COMPOSE) up ollama model-init

up-gpu: ## Поднять Ollama с Nvidia GPU (Linux только)
	MODEL_NAME="$(MODEL)" $(COMPOSE) -f docker-compose.yml -f docker-compose.gpu.yml up ollama model-init

up-full: ## Полный стек: ollama + agent + lua-sandbox (Mac)
	MODEL_NAME="$(MODEL)" $(COMPOSE) --profile full up --build

up-full-gpu: ## Полный стек с Nvidia GPU (Linux)
	MODEL_NAME="$(MODEL)" $(COMPOSE) -f docker-compose.yml -f docker-compose.gpu.yml --profile full up --build

down: ## Остановить все контейнеры
	$(COMPOSE) down

pull: ## Только скачать модель (ollama должна быть запущена)
	MODEL_NAME="$(MODEL)" $(COMPOSE) run --rm model-init

eval: ## Прогнать публичную выборку (8 задач)
	. venv/bin/activate && python eval/run_eval.py

eval-quick: ## Только задачи 1 и 2 (быстрая проверка)
	. venv/bin/activate && python eval/run_eval.py --only 1 2

help: ## Показать этот список команд
	@echo "Модель: $(MODEL)"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'
