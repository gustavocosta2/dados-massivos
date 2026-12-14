"""Servico HTTP leve no Spark Master para submissao de jobs PySpark pelo Airflow."""

from __future__ import annotations

import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ALLOWED_JOBS = {
    "bronze_to_silver": "/opt/enem/src/spark/jobs/bronze_to_silver.py",
    "silver_to_gold_analytics": "/opt/enem/src/spark/jobs/silver_to_gold_analytics.py",
    "silver_to_gold_ml": "/opt/enem/src/spark/jobs/silver_to_gold_ml.py",
    "smoke_test_lakehouse": "/opt/enem/src/spark/smoke_test_lakehouse.py",
}


class SparkJobHandler(BaseHTTPRequestHandler):
    """Recebe requisicoes POST /submit do Airflow e executa spark-submit."""

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "jobs": sorted(ALLOWED_JOBS)})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/submit":
            self._send_json(404, {"error": "not_found"})
            return

        content_len = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_len) if content_len else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            self._send_json(400, {"error": f"invalid_json: {exc}"})
            return

        job_name = payload.get("job")
        job_args = payload.get("args", [])
        if job_name not in ALLOWED_JOBS:
            self._send_json(400, {"error": f"job_not_allowed: {job_name}"})
            return
        if not isinstance(job_args, list) or not all(isinstance(a, str) for a in job_args):
            self._send_json(400, {"error": "args must be a list of strings"})
            return

        script_path = ALLOWED_JOBS[job_name]
        if not Path(script_path).exists():
            self._send_json(500, {"error": f"script_missing: {script_path}"})
            return

        cmd = ["/opt/spark/bin/spark-submit", script_path, *job_args]
        env = os.environ.copy()
        env["PYTHONPATH"] = "/opt/enem"

        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        status = 200 if proc.returncode == 0 else 500
        self._send_json(
            status,
            {
                "job": job_name,
                "args": job_args,
                "returncode": proc.returncode,
                "stdout": proc.stdout[-8000:],
                "stderr": proc.stderr[-8000:],
            },
        )


def main() -> None:
    port = int(os.environ.get("SPARK_JOB_RUNNER_PORT", "8090"))
    server = ThreadingHTTPServer(("0.0.0.0", port), SparkJobHandler)
    print(f"[SparkJobRunner] Escutando em 0.0.0.0:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
