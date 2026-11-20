"""Deploy the exact committed delivery-policy files into the exclusive R20 snapshot."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

PREFIX = "469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01"
FILES = ("scripts/checks/formal/_evidence.py", "scripts/checks/formal/final_evidence.py",
         "scripts/checks/formal/gen_cert.py")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def consumers(snapshot, workspace):
    ancestors = {os.getpid()}
    rows = {}
    for line in subprocess.check_output(["ps", "-axo", "pid=,ppid=,command="], text=True).splitlines():
        fields = line.split(None, 2)
        if len(fields) == 3:
            rows[int(fields[0])] = (int(fields[1]), fields[2])
    current = os.getpid()
    while current in rows and rows[current][0] not in ancestors:
        current = rows[current][0]
        ancestors.add(current)
    matches = {}
    references = (str(snapshot), str(workspace), workspace.name)
    for line in subprocess.check_output(["ps", "eww", "-A", "-o", "pid=,command="], text=True).splitlines():
        fields = line.split(None, 1)
        if len(fields) == 2 and any(path in fields[1] for path in references):
            matches.setdefault(int(fields[0]), set()).add("command-or-environment")
    scans = (["/usr/sbin/lsof", "-nP", "-a", "-d", "cwd", "-Fpn"],
             ["/usr/sbin/lsof", "-nP", "-Fpn", *[str(snapshot / path) for path in FILES]])
    for command in scans:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode not in (0, 1):
            raise RuntimeError("cannot attest exclusive snapshot ownership via lsof")
        pid = None
        for line in result.stdout.splitlines():
            if line.startswith("p"):
                pid = int(line[1:])
            elif line.startswith("n") and pid is not None and any(line[1:].startswith(path) for path in references):
                matches.setdefault(pid, set()).add("cwd-or-open-file")
    return [{"pid": pid, "ppid": rows.get(pid, (None, ""))[0],
             "program": Path(rows.get(pid, (None, "unknown"))[1].split()[0]).name,
             "reasons": sorted(reasons)} for pid, reasons in sorted(matches.items()) if pid not in ancestors]


def replace(path, data):
    previous = path.read_bytes()
    mode = path.stat().st_mode & 0o777
    fd, temporary = tempfile.mkstemp(prefix=".r20-committed-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        pending = Path(temporary)
        if pending.exists():
            pending.read_bytes()
            pending.unlink()
    return previous


def prior_committed_source(lane, repo, commit, relative, before):
    digest = hashlib.sha256(before).hexdigest()
    for receipt in sorted((lane.out / "delivery-overlay").glob("committed-*.json")):
        previous = json.loads(receipt.read_text())
        prior = previous["delivery_suffix_commit"]
        if re.fullmatch(r"[0-9a-f]{40}", prior) is None:
            raise RuntimeError("malformed prior committed overlay receipt")
        for row in previous["overlay_files"]:
            if row["path"] != relative or row["after_sha256"] != digest:
                continue
            data = git(repo, "show", f"{prior}:{relative}")
            blob = git(repo, "rev-parse", f"{prior}:{relative}").decode().strip()
            if data != before or row["committed_suffix_blob"] != blob:
                raise RuntimeError("prior overlay source identity does not match committed bytes")
            subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", prior, commit], check=True)
            return {"commit": prior, "receipt": str(receipt), "blob": blob}
    return None


def apply(lane, snapshot, repo, commit):
    if re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise RuntimeError("delivery fix must be an exact committed 40-hex SHA")
    resolved = git(repo, "rev-parse", f"{commit}^{{commit}}").decode().strip()
    if resolved != commit or git(snapshot, "rev-parse", "HEAD").decode().strip() != PREFIX:
        raise RuntimeError("unexpected committed fix or historical snapshot HEAD")
    subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", PREFIX, commit], check=True)
    changed = set(git(snapshot, "diff", "--name-only", "HEAD").decode().splitlines())
    if not changed <= set(FILES):
        raise RuntimeError(f"snapshot has unrelated tracked edits: {sorted(changed - set(FILES))}")
    busy = consumers(snapshot, lane.workspace)
    if busy:
        raise RuntimeError(f"snapshot is in use; no deployment performed: {busy}")
    directory = lane.out / "delivery-overlay"
    directory.mkdir(parents=True, exist_ok=True)
    patches = []
    for relative in FILES:
        target = snapshot / relative
        before = target.read_bytes()
        original = git(repo, "show", f"{PREFIX}:{relative}")
        data = git(repo, "show", f"{commit}:{relative}")
        compile(data, str(target), "exec")
        prior = None
        if before not in (original, data):
            prior = prior_committed_source(lane, repo, commit, relative, before)
            if prior is None:
                raise RuntimeError(f"unrecognized snapshot edit: {relative}")
        patches.append((relative, target, before, original, data, prior))
    rows = []
    try:
        for relative, target, before, original, data, prior in patches:
            archive = directory / (target.name + ".before-" + hashlib.sha256(before).hexdigest())
            if archive.exists():
                archive.read_bytes()
            archive.write_bytes(before)
            if before != data:
                replace(target, data)
            rows.append({"path": relative, "prefix_blob": git(repo, "rev-parse", f"{PREFIX}:{relative}").decode().strip(),
                         "committed_suffix_blob": git(repo, "rev-parse", f"{commit}:{relative}").decode().strip(),
                         "before_sha256": hashlib.sha256(before).hexdigest(), "prior_committed_source": prior,
                         "after_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                         "committed_sha256": hashlib.sha256(data).hexdigest()})
    except Exception:
        for _relative, target, before, _original, _data, _prior in patches:
            replace(target, before)
        raise
    assert all(row["after_sha256"] == row["committed_sha256"] for row in rows)
    report = {"prefix_framework_head": PREFIX, "snapshot_git_head": PREFIX,
              "delivery_suffix_commit": commit, "snapshot_directory_is_not_full_source_identity": True,
              "exclusive_consumer_scan": [], "overlay_files": rows,
              "snapshot_tracked_diff": git(snapshot, "diff", "--name-only", "HEAD").decode().splitlines()}
    receipt = directory / f"committed-{commit}.json"
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps(report, indent=2) + "\n")
    return report
