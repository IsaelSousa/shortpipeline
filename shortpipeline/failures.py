"""Identificação e registro de interrupções do processamento."""

from __future__ import annotations

import re
import signal
import subprocess
import time
import traceback

from . import db

_SIGNAL_MESSAGE = re.compile(r"\bSIG(?:TERM|KILL|INT)\b|(?:código|status|returncode)\s*[:=]?\s*-(?:9|15|2)\b", re.I)


def is_interruption(error: BaseException) -> bool:
    return any(isinstance(exc, subprocess.CalledProcessError)
               and exc.returncode in (-signal.SIGTERM, -signal.SIGKILL, -signal.SIGINT)
               for exc in _causes(error)) or bool(_SIGNAL_MESSAGE.search(str(error)))


def _causes(error: BaseException):
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        yield error
        error = error.__cause__ or error.__context__


def record(job_id: str, stage: str | None, error: BaseException) -> tuple[str, str]:
    status = "interrupted" if stage in ("render", "preview", "qualidade") and is_interruption(error) else "failed"
    if status == "interrupted":
        message = "O processo de render foi interrompido. Retome para aproveitar as cenas prontas."
    else:
        lines = str(error).strip().splitlines()
        message = (lines[0].strip() if lines else "") or type(error).__name__
        if message.startswith(("Traceback ", "Command '['")) or isinstance(error, subprocess.CalledProcessError):
            message = "O processo de render retornou um erro." if stage in ("render", "preview") else "A etapa retornou um erro."
        if len(message) > 220:
            message = message[:217] + "…"
    detail = "".join(traceback.format_exception(error))[-24000:]
    stages = {stage: {"status": status, "ended": time.time(), "error": message}} if stage else {}
    db.update_job(job_id, status=status, error=message, stages=stages, data={"error_details": detail})
    db.log(job_id, message, "warn" if status == "interrupted" else "error", stage)
    return status, message


def recover() -> int:
    count = db.recover_interrupted()
    for job in db.jobs_with_status("failed"):
        if job["stage"] in ("render", "preview", "qualidade") and _SIGNAL_MESSAGE.search(job["error"] or ""):
            message = "O processo de render foi interrompido. Retome para aproveitar as cenas prontas."
            db.update_job(job["id"], status="interrupted", error=message,
                          stages={job["stage"]: {"status": "interrupted", "error": message}},
                          data={"error_details": job["error"]})
            count += 1
    return count
