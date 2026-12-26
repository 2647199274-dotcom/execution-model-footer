"""Offline Windows integration test. Build the filter with -Check first."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

scripts = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(scripts))
import current_model as reader


def check(root):
    fake = root / "codex.exe"
    source = root / "fixture.cs"
    source.write_text("""
    class Fixture {
        static void Main() {
            string line;
            while ((line = System.Console.ReadLine()) != null)
                System.Console.Error.WriteLine(line);
        }
    }
    """)
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([compiler, "/nologo", "/out:" + str(fake), source], check=True)
    tid, turn = str(uuid4()), str(uuid4())
    os.environ.update(CODEX_HOME=str(root), CODEX_THREAD_ID=tid, FOOTER_REAL_CODEX=str(fake))
    log = root / "sessions" / f"rollout-test-{tid}.jsonl"
    log.parent.mkdir()

    def record(kind, **payload):
        with log.open("a", encoding="utf8") as f:
            print(json.dumps(dict(type=kind, payload=dict(turn_id=turn, **payload))), file=f)

    def emit(target, prefix, rid, model, status="completed"):
        event = dict(type="response.completed", response=dict(id=rid, status=status, model=model))
        msg = dict(level="TRACE", target=target, fields=dict(message=prefix + json.dumps(event)))
        print(json.dumps(msg), file=proc.stdin, flush=True)

    ws = ("tungstenite::protocol", "Received message ")
    sse = ("codex_api::sse::responses", "SSE event: ")
    with subprocess.Popen([scripts / "ModelFilter.exe", "app-server"], text=True,
                          stdin=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            record("event_msg", type="task_started")
            invalid = []
            for target, prefix, model, status in [
                (*sse, "bad\nmodel", "completed"), (*ws, None, "completed"),
                (*sse, "ignored", "failed"), ("untrusted", sse[1], "ignored", "completed"),
                (ws[0], sse[1], "ignored", "completed")
            ]:
                invalid.append(str(uuid4()))
                emit(target, prefix, invalid[-1], model, status)
            print("not JSON", file=proc.stdin, flush=True)
            for transport, rid, model in [
                (ws, "resp_" + uuid4().hex, "gpt-test"),
                (sse, str(uuid4()), "deepseek-flash"),
                (sse, "resp_" + uuid4().hex, "vendor/qwen3:8b"),
                (ws, str(uuid4()), "claude-test")
            ]:
                emit(*transport, rid, model)
                record("token_usage_record", thread_id=tid, response_id=rid, model="decoy")
                assert reader.current_model() == model, model
            assert not any(reader.lookup(key) for key in invalid)
            assert reader.lookup("../invalid") is None
            record("event_msg", type="task_complete")
            assert reader.active_response(log, tid) is None
            turn = str(uuid4())
            record("event_msg", type="task_started")
            assert reader.active_response(log, tid) is None
            record("token_usage_record", thread_id=str(uuid4()), response_id=rid)
            assert reader.active_response(log, tid) is None
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=8) == 0
            assert not proc.stderr.read()
    assert reader.lookup(rid) is None
    print("PASS: WebSocket, SSE, IDs, model lookup, isolation, invalid events, cleanup")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
