"""Small request logger shared by the FastAPI routes in this service."""

from datetime import datetime, timezone
from http import HTTPStatus
import json
import queue
import re
import threading
import time
from uuid import uuid4

import pika
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


HEADER = "X-Correlation-Id"
EXCHANGE = "fittrack.logs"


class LogPublisher:
    """Print every log and send it to RabbitMQ in a background thread."""

    def __init__(self, rabbit_url: str | None, application: str):
        self.rabbit_url = rabbit_url
        self.application = application
        self.messages: queue.Queue[dict] = queue.Queue(maxsize=1000)
        self.stopping = threading.Event()
        self.worker = None
        if rabbit_url:
            self.worker = threading.Thread(target=self._send_messages, daemon=True)
            self.worker.start()

    def write(self, entry: dict):
        timestamp = datetime.now(timezone.utc)
        entry["timestamp"] = timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        entry["application"] = self.application

        line_time = timestamp.strftime("%Y-%m-%d %H:%M:%S,") + f"{timestamp.microsecond // 1000:03d}"
        print(
            f"{line_time} {entry['type']} {entry['url']} "
            f"Correlation: {entry['correlationId']} [{self.application}] - {entry['message']}",
            flush=True,
        )

        try:
            self.messages.put_nowait(entry)
        except queue.Full:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                pass
            self.messages.put_nowait(entry)
            print("WARN log queue is full; dropping the oldest service log", flush=True)

    def close(self):
        self.stopping.set()
        if self.worker:
            self.worker.join(timeout=1)

    def _send_messages(self):
        parameters = pika.URLParameters(self.rabbit_url)
        parameters.connection_attempts = 1
        parameters.socket_timeout = 1
        parameters.blocked_connection_timeout = 1
        connection = None
        channel = None
        pending = None

        while not self.stopping.is_set():
            try:
                if pending is None:
                    try:
                        pending = self.messages.get(timeout=0.5)
                    except queue.Empty:
                        if connection and connection.is_open:
                            connection.process_data_events(time_limit=0)
                        continue

                if not connection or not connection.is_open:
                    connection = pika.BlockingConnection(parameters)
                if not channel or not channel.is_open:
                    channel = connection.channel()
                channel.basic_publish(
                    exchange=EXCHANGE,
                    routing_key="log",
                    body=json.dumps(pending),
                    properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
                )
                pending = None
            except Exception:
                # Keep the pending message and retry later. Never block an API request.
                print("WARN RabbitMQ is unavailable; will retry sending logs", flush=True)
                try:
                    if channel and channel.is_open:
                        channel.close()
                    if connection and connection.is_open:
                        connection.close()
                except Exception:
                    pass
                channel = None
                connection = None
                self.stopping.wait(2)


def add_request_logging(app: FastAPI):
    @app.middleware("http")
    async def log_request(request: Request, call_next):
        correlation_id = request.headers.get(HEADER, "")
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", correlation_id):
            correlation_id = str(uuid4())
        request.state.correlation_id = correlation_id

        started = time.perf_counter()
        try:
            response = await call_next(request)
            status = response.status_code
            message = f"{request.method} {status} ({(time.perf_counter() - started) * 1000:.0f} ms)"
            if status >= 400:
                message += f" {HTTPStatus(status).phrase}"
        except Exception as error:
            status = 500
            message = (
                f"{request.method} 500 ({(time.perf_counter() - started) * 1000:.0f} ms) "
                f"{HTTPStatus(500).phrase}: {type(error).__name__}"
            )
            response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})

        response.headers[HEADER] = correlation_id
        publisher = getattr(request.app.state, "log_publisher", None)
        if publisher:
            publisher.write({
                "type": "ERROR" if status >= 500 else "WARN" if status >= 400 else "INFO",
                "url": str(request.url),
                "correlationId": correlation_id,
                "message": message,
            })
        return response
