FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
COPY wheels /wheels
RUN pip install --no-cache-dir $(if ls /wheels/*.whl >/dev/null 2>&1; then echo --no-index; fi) --find-links=/wheels -r requirements.txt
COPY *.py *.html *.js ./
CMD ["uvicorn","main:app","--host","0.0.0.0"]
