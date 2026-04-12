FROM python:3.11-slim

WORKDIR /app

# Устанавливаем зависимости отдельным слоем — он кешируется
# и не пересобирается при изменениях в исходном коде.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем исходники после установки зависимостей
COPY . .

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
