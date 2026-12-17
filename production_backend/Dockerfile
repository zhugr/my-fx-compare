FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FX_ENV=production FX_ENABLE_PRODUCTION=false
WORKDIR /srv
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY __init__.py __main__.py app.py models.py state.py ./production_backend/
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "production_backend"]
