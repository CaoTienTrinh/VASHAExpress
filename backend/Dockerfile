# Image dùng chung cho API, migration và các bước khởi tạo dữ liệu.
FROM python:3.12-slim
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic.ini ./
COPY database ./database
# Chạy các tiến trình bằng UID không có quyền root.
USER 10001
CMD ["uvicorn","app.main:create_app","--factory","--host","0.0.0.0","--port","8000"]
