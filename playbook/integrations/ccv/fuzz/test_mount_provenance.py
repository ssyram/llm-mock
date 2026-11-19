"""Exercise the original strict mount check against actual private Mock servers."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import normal_entry

HERE = Path(__file__).resolve().parent
SNAPSHOT = Path.home() / ".ccv-mock/snap-c7f8feab9dab020cf447b257f820a349a7e60ce1"
sys.path.insert(0, str(SNAPSHOT / "tests/mocker"))
from integration_native_lane import Lane
from integration_native_process import Processes


class MountProvenance(unittest.TestCase):
    def test_actual_mount_and_argv_prefix_rejections(self):
        interpreter = "/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-dev-test-driver/bin/python3"
        with patch.object(normal_entry.sys, "executable", interpreter):
            declared = normal_entry.describe(HERE.parents[3] / "target/cca-prefix-checkpoint/playbook", SNAPSHOT)
        self.assertEqual(declared["argv"][0], str(Path(interpreter).resolve()))
        reports = []
        folder = Path(tempfile.mkdtemp(prefix="mount-provenance-", dir=HERE / "results"))
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
        for label in ("positive", "wrong-argv", "wrong-prefix"):
            output = folder / label
            output.mkdir()
            with socket.socket() as stream:
                stream.bind(("127.0.0.1", 0))
                port = stream.getsockname()[1]
            reply = {**declared, "argv": list(declared["argv"]),
                     "url": f"http://127.0.0.1:{port}/{label}"}
            if label == "wrong-argv":
                reply["argv"][-1] += "-incorrect"
            if label == "wrong-prefix":
                reply["url"] += "-incorrect"
            lane = object.__new__(Lane)
            lane.env = {**env, "FSM_DATA_DIR": str(output / "unused-fsm")}
            lane.h = SimpleNamespace(OUT=output, MOCK_PORT=port, MOCK_REPLY=reply, MOCK_MOUNT=label,
                MOCK_SERVER=HERE.parents[3] / "target/debug/mock-llm-server", no_proxy_env=lambda: env)
            lane.processes = Processes(output, lane.env)
            rejected = False
            try:
                if label == "positive":
                    lane.start_mock()
                else:
                    with self.assertRaisesRegex(ValueError, "actual Mock command/prefix disagrees"):
                        lane.start_mock()
                    rejected = True
            finally:
                stopped = lane.processes.stop((port,))
            self.assertTrue(stopped["stopped"])
            reports.append({"case": label, "rejected": rejected, "stop": stopped,
                            "actual_mount": json.loads((output / "mock-mounted.json").read_text()),
                            "declared_argv": reply["argv"], "declared_url": reply["url"]})
        (folder / "result.json").write_text(json.dumps({"passed": True, "not_native_analysis": True,
            "strict_check": str(SNAPSHOT / "tests/mocker/integration_native_lane.py"), "cases": reports}, indent=2) + "\n")
        print("provenance evidence:", folder / "result.json")


if __name__ == "__main__":
    unittest.main()
