FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m rescue && mkdir /data && chown rescue /data
COPY app.py interpret.py guided.py storage.py policy.py tms.py language.py dialogue.py address_fields.py phrases.py impact.py outreach.py sandbox.py voice.py ./
COPY static ./static
COPY brands.example.json ./
ENV RESCUE_DB=/data/rescue.db
EXPOSE 8000
# A mounted volume can belong to root. Take ownership, then drop to the plain user.
CMD ["sh","-c","chown -R rescue:rescue /data && exec setpriv --reuid=rescue --regid=rescue --init-groups python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log"]
