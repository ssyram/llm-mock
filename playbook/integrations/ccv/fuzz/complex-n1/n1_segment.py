#!/usr/bin/env python3
"""Only N1 processes install these local controller/rendering adaptations."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "tests/mocker"),
                str(Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "scripts/checks/formal")]
from n1_adapter import install

install()
import integration_playbook_segment
import dated_receipts
import owned_notifications

integration_playbook_segment.receipts.historical = dated_receipts.historical
integration_playbook_segment.completion_notifications = owned_notifications.completion_notifications

if __name__ == "__main__":
    raise SystemExit(integration_playbook_segment.main())
