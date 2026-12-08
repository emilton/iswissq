FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY iswissq ./iswissq
COPY web ./web
ENV ISWISSQ_DATA=/data ISWISSQ_EXPORTS=/print-folder OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
RUN useradd --uid 1000 --create-home studio && mkdir /data /print-folder && chown studio:studio /data /print-folder
USER studio
EXPOSE 8793
CMD ["python", "-m", "uvicorn", "iswissq.app:app", "--host", "0.0.0.0", "--port", "8793"]
