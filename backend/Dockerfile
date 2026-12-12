FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && python -m playwright install --with-deps chromium
COPY backend ./backend
RUN useradd --create-home onejob && mkdir -p /app/storage && chown -R onejob /app/storage && chmod -R a+rX /root/.cache/ms-playwright && mv /root/.cache/ms-playwright /opt/playwright
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
USER onejob
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]
