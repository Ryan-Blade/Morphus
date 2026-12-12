"""Compile/run C++ and Python solutions and perform differential comparison.

This module provides timeouts and output caps for ordinary local testing. It is
not a security sandbox: do not run untrusted submissions on a sensitive host.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .constraints import detect_language, read_solution_code
from .paths import build_dir
from .types import Problem, Test


DEFAULT_TIMEOUT_MS = 5000
COMPILE_TIMEOUT_MS = 90_000
MAX_STREAM_BYTES = 1_000_000


@dataclass
class RunResult:
    status: str
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    duration_ms: float = 0.0
    command: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "returncode": self.returncode,
            "duration_ms": round(self.duration_ms, 3),
            "command": list(self.command or []),
        }


@dataclass
class RunComparison:
    test_id: int
    misconception_id: str
    input: str
    why: str
    candidate_name: str
    verdict: str
    intended: RunResult
    candidate: RunResult

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "misconception_id": self.misconception_id,
            "input": self.input,
            "why": self.why,
            "candidate_name": self.candidate_name,
            "verdict": self.verdict,
            "intended": self.intended.to_dict(),
            "candidate": self.candidate.to_dict(),
        }


def outputs_match(left: str, right: str) -> bool:
    """Compare whitespace-delimited output tokens, as most judges do."""
    return left.split() == right.split()


def _decode(data: bytes | bytearray) -> str:
    return bytes(data).decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def _kill_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            # taskkill /T handles child processes spawned by a solution on Windows.
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def _execute(
    command: Sequence[str],
    input_text: str,
    timeout_ms: int,
    cwd: Path,
    output_limit: int = MAX_STREAM_BYTES,
) -> RunResult:
    start = time.monotonic()
    output_exceeded = threading.Event()
    buffers: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
    input_bytes = input_text.encode("utf-8")
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    try:
        proc = subprocess.Popen(
            list(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd),
            creationflags=creationflags,
            start_new_session=(os.name != "nt"),
        )
    except OSError as exc:
        return RunResult(
            status="RE",
            stderr=str(exc),
            duration_ms=(time.monotonic() - start) * 1000,
            command=list(command),
        )

    def drain(name: str, stream: Any) -> None:
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                remaining = output_limit - len(buffers[name])
                if remaining > 0:
                    buffers[name].extend(chunk[:remaining])
                if len(chunk) > remaining:
                    output_exceeded.set()
        except (OSError, ValueError):
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass

    def write_input() -> None:
        try:
            if proc.stdin is not None:
                proc.stdin.write(input_bytes)
                proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass

    stdout_thread = threading.Thread(target=drain, args=("stdout", proc.stdout), daemon=True)
    stderr_thread = threading.Thread(target=drain, args=("stderr", proc.stderr), daemon=True)
    input_thread = threading.Thread(target=write_input, daemon=True)
    stdout_thread.start()
    stderr_thread.start()
    input_thread.start()

    deadline = start + max(1, timeout_ms) / 1000
    timed_out = False
    while proc.poll() is None:
        if output_exceeded.is_set():
            _kill_process(proc)
            break
        if time.monotonic() >= deadline:
            timed_out = True
            _kill_process(proc)
            break
        time.sleep(0.005)
    try:
        returncode = proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        _kill_process(proc)
        returncode = proc.poll()
    for thread in (input_thread, stdout_thread, stderr_thread):
        thread.join(timeout=1)

    duration = (time.monotonic() - start) * 1000
    stdout, stderr = _decode(buffers["stdout"]), _decode(buffers["stderr"])
    if timed_out:
        status = "TLE"
    elif output_exceeded.is_set():
        status = "OLE"
        stderr = (stderr + "\noutput exceeded configured capture limit").strip()
    elif returncode == 0:
        status = "OK"
    else:
        status = "RE"
    return RunResult(status, stdout, stderr, returncode, duration, list(command))


class PreparedSolution:
    """Prepared executable/source. C++ is compiled once and reused for all tests."""

    def __init__(
        self,
        solution_ref: str | Mapping[str, Any],
        base_dir: str | Path | None = None,
        build_root: str | Path | None = None,
        compile_timeout_ms: int = COMPILE_TIMEOUT_MS,
    ):
        self.base_dir = Path(base_dir or Path.cwd()).resolve()
        self.language = detect_language(solution_ref)
        temporary_root = Path(build_root).resolve() if build_root else build_dir()
        temporary_root.mkdir(parents=True, exist_ok=True)
        self._temporary = tempfile.TemporaryDirectory(
            prefix="advtest-",
            dir=str(temporary_root),
        )
        self.temp_path = Path(self._temporary.name)
        self.compile_count = 0
        self.compile_result: RunResult | None = None
        self.command: list[str] = []
        self._closed = False
        source = read_solution_code(solution_ref, self.base_dir)

        if self.language == "python":
            source_path = self.temp_path / "solution.py"
            source_path.write_text(source, encoding="utf-8")
            self.command = [sys.executable, "-I", str(source_path)]
        else:
            compiler = shutil.which("g++") or shutil.which("clang++")
            if compiler is None:
                self.compile_result = RunResult(
                    status="COMPILE_ERROR",
                    stderr="No C++ compiler found (looked for g++ and clang++).",
                )
                return
            self.compile_count += 1
            source_path = self.temp_path / "solution.cpp"
            binary_path = self.temp_path / ("solution.exe" if os.name == "nt" else "solution")
            source_path.write_text(source, encoding="utf-8")
            compile_command = [compiler, "-std=c++17", "-O2", str(source_path), "-o", str(binary_path)]
            try:
                completed = subprocess.run(
                    compile_command,
                    cwd=str(self.base_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=max(1, compile_timeout_ms) / 1000,
                    check=False,
                )
                if completed.returncode != 0:
                    self.compile_result = RunResult(
                        status="COMPILE_ERROR",
                        stdout=completed.stdout,
                        stderr=completed.stderr,
                        returncode=completed.returncode,
                        command=compile_command,
                    )
                else:
                    self.command = [str(binary_path)]
            except subprocess.TimeoutExpired as exc:
                self.compile_result = RunResult(
                    status="COMPILE_ERROR",
                    stderr=f"C++ compilation timed out after {compile_timeout_ms} ms.",
                    command=compile_command,
                )

    def run(self, input_text: str, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> RunResult:
        if self._closed:
            raise RuntimeError("prepared solution is closed")
        if self.compile_result is not None:
            return self.compile_result
        return _execute(self.command, input_text, timeout_ms, self.base_dir)

    def close(self) -> None:
        if not self._closed:
            self._temporary.cleanup()
            self._closed = True

    def __enter__(self) -> "PreparedSolution":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def prepare_solution(
    solution_ref: str | Mapping[str, Any],
    base_dir: str | Path | None = None,
    build_root: str | Path | None = None,
    compile_timeout_ms: int = COMPILE_TIMEOUT_MS,
) -> PreparedSolution:
    return PreparedSolution(solution_ref, base_dir, build_root, compile_timeout_ms)


def run_solution(
    solution_ref: str | Mapping[str, Any],
    input_text: str,
    base_dir: str | Path | None = None,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
) -> RunResult:
    with prepare_solution(solution_ref, base_dir=base_dir) as program:
        return program.run(input_text, timeout_ms)


def _candidate_name(reference: Any, index: int) -> str:
    if isinstance(reference, str):
        return Path(reference).name
    if isinstance(reference, Mapping):
        return str(reference.get("name") or f"candidate-{index}")
    return f"candidate-{index}"


def differential_validate(
    problem: Problem,
    tests: Sequence[Test],
    intended: str | Mapping[str, Any] | None = None,
    candidates: Sequence[str | Mapping[str, Any]] | None = None,
    timeout_ms: int | None = None,
) -> list[RunComparison]:
    """Run each input against the reference and candidates, compiling once each."""
    reference = intended if intended is not None else problem.intended
    candidate_refs = list(candidates if candidates is not None else problem.candidates)
    if reference is None:
        raise ValueError("problem must provide an intended solution")
    if not candidate_refs:
        return []
    limit = timeout_ms or problem.time_limit_ms or DEFAULT_TIMEOUT_MS
    comparisons: list[RunComparison] = []
    with ExitStack() as stack:
        reference_program = stack.enter_context(
            prepare_solution(reference, base_dir=problem.base_dir)
        )
        candidate_programs = [
            (
                ref,
                stack.enter_context(prepare_solution(ref, base_dir=problem.base_dir)),
            )
            for ref in candidate_refs
        ]
        for test in tests:
            intended_result = reference_program.run(test.input, limit)
            for index, (candidate_ref, candidate_program) in enumerate(candidate_programs, start=1):
                candidate_result = candidate_program.run(test.input, limit)
                if intended_result.status != "OK":
                    verdict = "ERROR"
                elif candidate_result.status != "OK":
                    verdict = "MISMATCH"
                else:
                    verdict = "MATCH" if outputs_match(intended_result.stdout, candidate_result.stdout) else "MISMATCH"
                comparisons.append(
                    RunComparison(
                        test_id=test.id,
                        misconception_id=test.misconception_id,
                        input=test.input,
                        why=test.why,
                        candidate_name=_candidate_name(candidate_ref, index),
                        verdict=verdict,
                        intended=intended_result,
                        candidate=candidate_result,
                    )
                )
    return comparisons
