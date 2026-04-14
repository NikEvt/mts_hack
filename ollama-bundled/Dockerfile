FROM ollama/ollama:latest

# Модель запекается в образ во время сборки.
# Переопределить при сборке: --build-arg MODEL=qwen2.5-coder:14b-instruct-q4_K_M
ARG MODEL=qwen2.5-coder:7b-instruct-q4_K_M

# Запускаем сервер в фоне, ждём готовности (ollama list возвращает 0 когда сервер принимает запросы),
# скачиваем модель, убиваем сервер. Веса остаются в /root/.ollama — при старте контейнера
# ollama serve находит их без дополнительных действий.
RUN ollama serve & \
    until ollama list >/dev/null 2>&1; do sleep 1; done && \
    ollama pull ${MODEL}
