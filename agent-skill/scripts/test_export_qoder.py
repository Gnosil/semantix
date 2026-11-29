import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from export_qoder import LockError, _nonblocking_lock, export


class QoderExportTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.src = self.root / "qoder-projects"
        self.out = self.root / "semantix-qoder"
        self.ws = self.src / "encoded-workspace-a"
        self.ws.mkdir(parents=True)
        self.old_mtime = time.time() - 600

    def write_session(self, rel_path, lines, mtime=None):
        p = self.src / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        body = "\n".join(
            line if isinstance(line, str) else json.dumps(line, ensure_ascii=False)
            for line in lines
        ) + "\n"
        p.write_text(body, encoding="utf-8")
        ts = self.old_mtime if mtime is None else mtime
        os.utime(p, (ts, ts))
        return p

    @staticmethod
    def read_jsonl(paths):
        return [
            json.loads(line)
            for path in paths
            for line in Path(path).read_text(encoding="utf-8").splitlines()
        ]

    def test_filtering_redaction_and_subagent_exclusion(self):
        # Main session with valid text, output_text, thinking, tool_use, tool_result,
        # isMeta, isSidechain, toolUseResult, sourceToolAssistantUUID, system-reminder, and secrets.
        self.write_session(
            "encoded-workspace-a/11111111-2222-3333-4444-555555555555.jsonl",
            [
                {
                    "type": "user",
                    "sessionId": "11111111-2222-3333-4444-555555555555",
                    "message": {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "<system-reminder>internal host instructions</system-reminder>\n"
                                    "Configure API with Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc123def456ghi789 "
                                    "and https://alice:supersecretpass@example.com/repo and sk-1234567890abcdefghij12345"
                                ),
                            }
                        ],
                    },
                },
                # Runtime echo user event with toolUseResult -> must be skipped
                {
                    "type": "user",
                    "toolUseResult": {"stdout": "ok"},
                    "message": {"role": "user", "content": [{"type": "text", "text": "tool echo"}]},
                },
                # User event with sourceToolAssistantUUID -> must be skipped
                {
                    "type": "user",
                    "sourceToolAssistantUUID": "asst-uuid-1",
                    "message": {"role": "user", "content": [{"type": "text", "text": "assistant tool echo"}]},
                },
                # Meta and sidechain events -> must be skipped
                {
                    "type": "assistant",
                    "isMeta": True,
                    "message": {"role": "assistant", "content": [{"type": "text", "text": "meta line"}]},
                },
                {
                    "type": "assistant",
                    "isSidechain": True,
                    "message": {"role": "assistant", "content": [{"type": "text", "text": "sidechain line"}]},
                },
                # Assistant event with thinking + tool_use + tool_result + text + output_text + secrets
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "thinking", "thinking": "hidden chain of thought"},
                            {"type": "tool_use", "id": "t1", "name": "bash", "input": {"command": "ls"}},
                            {"type": "tool_result", "tool_use_id": "t1", "content": "file.go"},
                            {
                                "type": "text",
                                "text": (
                                    "Use env vars instead of password=mysecretpassword123 or "
                                    "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
                                ),
                            },
                            {"type": "output_text", "text": "Done configuring safely."},
                        ],
                    },
                },
            ],
        )
        # Subagent transcript under <uuid>/subagents/ -> must NOT be imported.
        self.write_session(
            "encoded-workspace-a/11111111-2222-3333-4444-555555555555/subagents/sub-1.jsonl",
            [
                {
                    "type": "user",
                    "message": {"role": "user", "content": [{"type": "text", "text": "subagent secret prompt"}]},
                }
            ],
        )

        report = export(self.src, self.out, include_existing=True, min_age_seconds=0)
        self.assertEqual(report["sessions"], 1)
        self.assertEqual(report["messages"], 2)
        self.assertEqual(report["errors"], [])

        rows = self.read_jsonl(report["files"])
        self.assertEqual([r["role"] for r in rows], ["user", "assistant"])
        joined = "\n".join(r["content"] for r in rows)
        for forbidden in (
            "internal host instructions",
            "tool echo",
            "assistant tool echo",
            "meta line",
            "sidechain line",
            "hidden chain of thought",
            "subagent secret prompt",
            "supersecretpass",
            "sk-1234567890abcdefghij12345",
            "eyJhbGciOiJIUzI1NiJ9",
            "mysecretpassword123",
            "MIIEowIBAAKCAQEA",
        ):
            self.assertNotIn(forbidden, joined)
        self.assertIn("Done configuring safely.", rows[1]["content"])
        self.assertIn("[REDACTED_KEY]", rows[0]["content"])
        self.assertIn("[REDACTED_CREDENTIALS]", rows[0]["content"])
        self.assertIn("[REDACTED_PRIVATE_KEY]", rows[1]["content"])

        if os.name != "nt":
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
            for p in report["files"]:
                self.assertEqual(Path(p).stat().st_mode & 0o777, 0o600)

    def test_pre_integration_skip_and_resume_re_inclusion(self):
        session_file = self.write_session(
            "encoded-workspace-a/old-session-1.jsonl",
            [{"type": "user", "message": {"role": "user", "content": "old task before integration"}}],
        )
        # First run without --include-existing skips pre-integration history.
        first = export(self.src, self.out, min_age_seconds=0)
        self.assertEqual(first["skipped_existing"], 1)
        self.assertEqual(first["files"], [])

        # Re-running unchanged produces zero exports.
        second = export(self.src, self.out, min_age_seconds=0)
        self.assertEqual(second["unchanged"], 1)
        self.assertEqual(second["files"], [])

        # Appending new visible text to the previously skipped session causes it to be imported.
        with session_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": "resumed answer"}}) + "\n")
        os.utime(session_file, (self.old_mtime, self.old_mtime))

        third = export(self.src, self.out, min_age_seconds=0)
        self.assertEqual(third["sessions"], 1)
        self.assertEqual(third["messages"], 2)
        rows = self.read_jsonl(third["files"])
        self.assertEqual([r["content"] for r in rows], ["old task before integration", "resumed answer"])

        # Re-running again with no further changes is a no-op.
        fourth = export(self.src, self.out, min_age_seconds=0)
        self.assertEqual(fourth["unchanged"], 1)
        self.assertEqual(fourth["files"], [])

    def test_active_malformed_empty_and_locked_sessions_are_isolated(self):
        now = time.time()
        # Active session (modified 5s ago, min_age=120s) -> skipped as active
        self.write_session(
            "encoded-workspace-a/active-1.jsonl",
            [{"type": "user", "message": {"role": "user", "content": "still typing"}}],
            mtime=now - 5,
        )
        # Malformed session -> recorded as retryable error, does not block valid session
        bad_file = self.write_session(
            "encoded-workspace-a/bad-1.jsonl",
            ["{broken json"],
            mtime=now - 600,
        )
        # Empty / invisible-only session -> marked empty, does not fail
        self.write_session(
            "encoded-workspace-a/empty-1.jsonl",
            [{"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "only thought"}]}}],
            mtime=now - 600,
        )
        # Valid stable session -> still exported cleanly
        self.write_session(
            "encoded-workspace-a/good-1.jsonl",
            [{"type": "user", "message": {"role": "user", "content": "valid stable task"}}],
            mtime=now - 600,
        )

        report = export(self.src, self.out, include_existing=True, min_age_seconds=120, now=now)
        self.assertEqual(report["active"], 1)
        self.assertEqual(report["empty"], 1)
        self.assertEqual(report["sessions"], 1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertEqual(report["errors"][0]["session"], "bad-1")
        self.assertEqual(self.read_jsonl(report["files"]), [{"role": "user", "content": "valid stable task"}])

        # Fix the malformed file -> retried and exported on next run.
        bad_file.write_text(
            json.dumps({"type": "user", "message": {"role": "user", "content": "recovered session"}}) + "\n",
            encoding="utf-8",
        )
        os.utime(bad_file, (now - 600, now - 600))
        retry = export(self.src, self.out, min_age_seconds=120, now=now)
        self.assertEqual(retry["sessions"], 1)
        self.assertEqual(retry["errors"], [])

        # Nonblocking lock rejects concurrent run without modifying state.
        lock_path = self.out / ".lock"
        with _nonblocking_lock(lock_path):
            with self.assertRaises(LockError):
                export(self.src, self.out, min_age_seconds=120, now=now)

    def test_extraction_failure_preserves_previous_export_and_watermark(self):
        sf = self.write_session(
            "encoded-workspace-a/sess-1.jsonl",
            [{"type": "user", "message": {"role": "user", "content": "first turn"}}],
        )
        store = self.root / "user.db"
        with patch("export_qoder.subprocess.run") as ok_run:
            first = export(self.src, self.out, include_existing=True, min_age_seconds=0, extractor="semantix", store=store)
        self.assertEqual(ok_run.call_count, 1)
        dest = Path(first["files"][0])
        before_bytes = dest.read_bytes()

        # Append second turn, then simulate extract failure: previous output must stay intact.
        with sf.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": "second turn"}}) + "\n")
        os.utime(sf, (self.old_mtime, self.old_mtime))
        with patch(
            "export_qoder.subprocess.run",
            side_effect=subprocess.CalledProcessError(1, "semantix", stderr="boom"),
        ):
            failed = export(self.src, self.out, min_age_seconds=0, extractor="semantix", store=store)
        self.assertEqual(failed["sessions"], 0)
        self.assertEqual(len(failed["errors"]), 1)
        self.assertEqual(dest.read_bytes(), before_bytes)

        # Retry succeeds and updates output atomically.
        with patch("export_qoder.subprocess.run") as retry_run:
            recovered = export(self.src, self.out, min_age_seconds=0, extractor="semantix", store=store)
        self.assertEqual(retry_run.call_count, 1)
        self.assertEqual(recovered["sessions"], 1)
        self.assertEqual(recovered["messages"], 2)

    @unittest.skipUnless(os.environ.get("SEMANTIX_BIN"), "set SEMANTIX_BIN for real CLI integration")
    def test_end_to_end_extract_idempotency_and_cross_agent_lookup(self):
        uuid = "550e8400-e29b-41d4-a716-446655440000"
        self.write_session(
            f"encoded-workspace-a/{uuid}.jsonl",
            [
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [{"type": "text", "text": "Qoder 跨会话记忆约定：优先运行 go test -race"}],
                    },
                },
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "text", "text": "已确认：提交前统一运行 go test -race 验证竞态"}],
                    },
                },
            ],
        )
        binary = os.environ["SEMANTIX_BIN"]
        store = self.root / "shared-user.db"

        first = export(
            self.src,
            self.out,
            include_existing=True,
            min_age_seconds=0,
            extractor=binary,
            store=store,
        )
        self.assertEqual(first["sessions"], 1)
        self.assertEqual(first["errors"], [])

        def stored_slices():
            res = subprocess.run(
                [binary, "export", "--scope", "user", "--db", str(store)],
                check=True,
                capture_output=True,
                encoding="utf-8",
                cwd=self.root,
            )
            return [json.loads(line) for line in res.stdout.splitlines()]

        slices = stored_slices()
        self.assertGreaterEqual(len(slices), 2)
        for sl in slices:
            self.assertEqual(sl["Meta"]["ProjectSlug"], "qoder")
            self.assertEqual(sl["Meta"]["SourceSession"], f"qoder-{uuid}")
            self.assertEqual(sl["Meta"]["origin"], "session-auto")

        # AC #2: Re-running over unchanged session produces zero new slices.
        second = export(
            self.src,
            self.out,
            min_age_seconds=0,
            extractor=binary,
            store=store,
        )
        self.assertEqual(second["files"], [])
        self.assertEqual(second["unchanged"], 1)
        self.assertEqual(len(stored_slices()), len(slices))

        # AC #5: Another agent in a different working directory retrieves Qoder's memory.
        other_agent = self.root / "other-agent"
        other_agent.mkdir()
        found = subprocess.run(
            [binary, "lookup", "--query", "go test -race 竞态", "--scope", "user", "--db", str(store), "--json"],
            check=True,
            capture_output=True,
            encoding="utf-8",
            cwd=other_agent,
        )
        self.assertIn("go test -race", found.stdout)


if __name__ == "__main__":
    unittest.main()
