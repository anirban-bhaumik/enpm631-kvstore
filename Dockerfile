FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py client.py /app/
ENV PYTHONUNBUFFERED=1
EXPOSE 5050
CMD ["python", "server.py"]
