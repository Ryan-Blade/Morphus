from __future__ import annotations

import http.client
import json
import threading
from contextlib import contextmanager

from advtest.api.main import create_server


@contextmanager
def running_server(tmp_path):
    server = create_server(port=0, report_dir=tmp_path)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield host, port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request_json(host, port, method, path, payload=None):
    connection = http.client.HTTPConnection(host, port, timeout=5)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    data = response.read()
    status = response.status
    content_type = response.getheader("Content-Type")
    connection.close()
    return status, content_type, data


def simple_problem(with_solutions=False):
    problem = {
        "title": "API Sum",
        "statement": "Given n integers, print their sum.",
        "topic": "math",
        "constraints": {
            "n": {"min": 1, "max": 4},
            "a": {"min": -10, "max": 10, "count": "n"},
        },
        "input_format": ["{n}", "{a:space}"],
        "misconception_overrides": {"overflow_int_sum": {"n": 2, "a": [2, 3]}},
    }
    if with_solutions:
        problem["intended"] = {
            "language": "python",
            "code": "import sys\nd=list(map(int,sys.stdin.read().split()))\nprint(sum(d[1:]))\n",
        }
        problem["candidates"] = [{
            "language": "python",
            "name": "wrong",
            "code": "import sys\nd=list(map(int,sys.stdin.read().split()))\nprint(d[1])\n",
        }]
    return problem


def test_api_health_analyze_generate_validate_and_report_link(tmp_path):
    with running_server(tmp_path) as (host, port):
        status, content_type, body = request_json(host, port, "GET", "/api/health")
        assert status == 200 and "application/json" in content_type
        assert json.loads(body)["offline"] is True

        status, _, body = request_json(host, port, "POST", "/api/analyze", {"problem": simple_problem()})
        assert status == 200
        assert json.loads(body)["topic"] == "math"

        status, _, body = request_json(
            host,
            port,
            "POST",
            "/api/generate",
            {"problem": simple_problem(), "seed": 2, "count": 0, "stress": False},
        )
        generated = json.loads(body)
        assert status == 200 and generated["tests"]
        assert all(item["why"] for item in generated["tests"])

        status, _, body = request_json(
            host,
            port,
            "POST",
            "/api/validate",
            {
                "problem": simple_problem(with_solutions=True),
                "seed": 2,
                "count": 0,
                "stress": False,
                "minimize": False,
                "remember_solution": False,
            },
        )
        report = json.loads(body)
        assert status == 200
        assert report["summary"]["failures"] >= 1
        assert report["report_url"] == f"http://127.0.0.1:{port}/report/{report['report_id']}"

        status, _, body = request_json(host, port, "GET", f"/api/report/{report['report_id']}")
        assert status == 200
        assert json.loads(body)["title"] == "API Sum"

        connection = http.client.HTTPConnection(host, port, timeout=5)
        connection.request("GET", f"/report/{report['report_id']}")
        html_response = connection.getresponse()
        page = html_response.read().decode("utf-8")
        connection.close()
        assert html_response.status == 200
        assert "ADV-TEST report" in page


def test_problem_generation_endpoint_uses_template_fallback(tmp_path):
    with running_server(tmp_path) as (host, port):
        status, _, body = request_json(
            host,
            port,
            "POST",
            "/api/problems/generate",
            {"topic": "binary_search"},
        )
        result = json.loads(body)
        assert status == 200
        assert result["draft"] is True
        assert result["problem"]["intended"]["language"] == "cpp"


def test_web_ui_is_served_locally_without_cdn_dependencies(tmp_path):
    with running_server(tmp_path) as (host, port):
        connection = http.client.HTTPConnection(host, port, timeout=5)
        connection.request("GET", "/")
        response = connection.getresponse()
        page = response.read().decode("utf-8")
        connection.close()
        assert response.status == 200
        assert "<textarea" in page
        assert "https://cdn" not in page
