FROM python:3.11-slim
WORKDIR /app
COPY . .
EXPOSE 7860
ENV PORT=7860 MORPH_HOST=0.0.0.0
CMD ["python3", "server.py"]
