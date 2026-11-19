"""N1 historical receipts tolerate only captured host-date display rollover."""
import datetime
import json
from pathlib import Path
import re

import checker
import integration_playbook_receipts as receipts


def host_date(messages):
    if not messages or messages[0]["role"] != "system":
        return None
    text = messages[0].get("content")
    if not isinstance(text, str):
        return None
    starts = list(re.finditer(r"(?m)^<env>\n", text))
    if len(starts) != 1:
        return None
    end = text.find("\n</env>", starts[0].end())
    if end < 0:
        return None
    rows = list(re.compile(r"(?m)^  Today's date: ([^\n]+)$").finditer(text, starts[0].end(), end))
    if len(rows) != 1:
        return None
    value = rows[0][1]
    if not re.fullmatch(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) [A-Z][a-z]{2} [1-9][0-9]? [0-9]{4}", value):
        return None
    try:
        day = datetime.datetime.strptime(value, "%a %b %d %Y")
    except ValueError:
        return None
    if f"{day:%a %b} {day.day} {day.year}" != value:
        return None
    return value, rows[0].span(1)


def captured_dates(inp):
    session = inp["request"].get("options", {}).get("sessionId")
    dates = set()
    if not session:
        return dates
    for path in (checker.out() / "captures").glob("req-*-openai-completions.json"):
        try:
            row = json.loads(path.read_text())
        except json.JSONDecodeError:
            # Concurrent incomplete capture files cannot authorize any alias.
            continue
        request = row["request"]
        if (row["api"] != inp["api"] or request["model"] != inp["model"] or
                request.get("options", {}).get("sessionId") != session):
            continue
        found = host_date(request["context"]["messages"])
        if found:
            dates.add(found[0])
    return dates


def historical(inp, pointer):
    messages = inp["request"]["context"]["messages"]
    actual = messages[pointer]
    records = [json.loads(line) for line in (checker.out() / "rounds.jsonl").read_text().splitlines() if line]
    candidates = [row for row in records if row.get("kind") == receipts.KIND and
                  receipts.content_of(row["assistant"]) == receipts.content_of(actual)]
    raw_key = receipts.prefix_key(inp, pointer)
    for row in reversed(candidates):
        if row["prefix"] == raw_key:
            return row["assistant"]
    found = host_date(messages)
    if found:
        current, (left, right) = found
        dates = captured_dates(inp)
        if current in dates:
            for previous in sorted(dates - {current}):
                text = messages[0]["content"]
                first = {**messages[0], "content": text[:left] + previous + text[right:]}
                context = {**inp["request"]["context"], "messages": [first, *messages[1:]]}
                alias = {**inp, "request": {**inp["request"], "context": context}}
                key = receipts.prefix_key(alias, pointer)
                for row in reversed(candidates):
                    if row["prefix"] == key:
                        return row["assistant"]
    raise ValueError("historical assistant has no matching live emission receipt")
