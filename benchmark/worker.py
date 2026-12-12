"""Run the actual importer, analyzer and report generator in an isolated interpreter."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import zipfile


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise RuntimeError("Unexpected network activity during offline evaluation")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def lines(path, data):
    path.write_bytes("".join(encode(r) + "\n" for r in data).encode())


def attribution(report, events):
    by_ref = {e["ref"]: e for e in events}
    adjacency = set()
    recent = {}
    for r in events:
        chat = r["session"]
        if chat in recent:
            adjacency.add((recent[chat], r["ref"]))
        recent[chat] = r["ref"]
    total, valid, n_pairs, good_pairs = 0, 0, 0, 0
    for group in report["cards"] + report["phrases"]:
        for name in ("support", "limits", "examples"):
            seen = set()
            for hit in group.get(name, []):
                total += 1
                e = by_ref[hit["ref"]]
                start, index, quote, match = (hit[k] for k in ("start", "index", "quote", "match"))
                valid += int(hit["ref"] not in seen and start >= 0 and index >= 0 and bool(match)
                             and quote == e["text"][start:start+len(quote)]
                             and match == quote[index:index+len(match)]
                             and hit["source"] == e["source"] and hit["session"] == e["session"]
                             and hit["time"] == e["time"][:10])
                seen.add(hit["ref"])
    for item in report["paths"]:
        for pair in item["pairs"]:
            n_pairs += 1
            good_pairs += int(tuple(pair) in adjacency)
    return dict(excerpts=total, valid_excerpts=valid, pairs=n_pairs, valid_pairs=good_pairs)


def sources(tmp, collect):
    good, omit = "Compare the apple sizes", "OutsideFixture"
    stamp = "2025-01-01T06:00:00Z"
    examples = {
        "jsonl": [dict(role="user", text=good, time=stamp), dict(role="assistant", text=omit, time=stamp)],
        "claude-code": [
            dict(type="user", message=dict(role="user", content=good), timestamp=stamp),
            dict(type="user", isMeta=True, message=dict(role="user", content=omit), timestamp=stamp)],
        "workbuddy": [dict(type="message", role="user", timestamp=stamp,
                           content=[dict(type="input_text", text=f"{omit}<user_query>{good}</user_query>")])],
        "codex": [
            dict(type="event_msg", timestamp=stamp, payload=dict(type="user_message", message=omit)),
            dict(type="event_msg", timestamp=stamp, payload=dict(type="item_completed", item=dict(
                type="UserMessage", content=[dict(type="text", text=good)])))],
        "claude": [dict(chat_messages=[dict(sender=role, created_at=stamp, text=text)
                                       for role, text in (("human", good), ("assistant", omit))])],
        "chatgpt": [dict(current_node="a", mapping={
            k: dict(parent=None, message=dict(id=k, author=dict(role="user"), create_time=stamp,
                                              content=dict(parts=[text])))
            for k, text in (("a", good), ("b", omit))})],
    }
    checks = {}
    for kind, fixture in examples.items():
        path = tmp / (kind + ".jsonl")
        if kind in ("chatgpt", "claude"):
            path = path.with_suffix(".zip")
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("conversations.json", encode(fixture))
        else:
            lines(path, fixture)
        rows, _ = collect([(kind, path)])
        checks[kind] = [e["text"] for e in rows] == [good]
    return checks


def probes(tmp, collect, contents):
    path = tmp / "fixture.jsonl"
    probes = {
        "mail": "boxMarker@example.invalid", "path": "/home/pathMarker/docs",
        "token": "api_key=tokenMarker", "url": "https://example.invalid/urlMarker",
        "code": "```\ncodeMarker\n```", "context": "<system-reminder>contextMarker</system-reminder>",
        "unc": r"\\host\uncMarker\folder", "quote": "\n> quoteMarker",
        "paste": "<pasted_content>pasteMarker</pasted_content>", "secret": 'password: "secretMarker 42"',
        "auth": "Authorization: Bearer authMarker", "credential": "api_token=credentialMarker",
        "mandarin": "验证码为mandarinMarker，请核对",
        "env": "client_secret = 'envMarker'",
        "access": "access token is accessMarker",
        "passphrase": "passphrase: passphraseMarker",
    }
    lines(path, [dict(text="Compare harvests. " + v, id=k, time=10+i) for i, (k, v) in enumerate(probes.items())])
    rows, audit = collect([("jsonl", path)])
    blob = "\n".join(contents(rows, audit, {}).values())
    marker_checks = {k: (("box" if k == "mail" else k) + "Marker") not in blob for k in probes}
    invariants = {"mask_keeps_useful_text": len(rows) == len(probes)
                  and all("Compare harvests" in e["text"] for e in rows)}
    names = ["Compare box 2", "Compare box 3", "Compare apples and pears", "Compare crop yields"]
    for key, indices, days, chats, expected in [
            ("same_template", [0, 1], [0, 3], "ab", "局部线索"),
            ("same_day", [0, 2], [0, 0], "ab", "局部线索"),
            ("same_session", [0, 2], [0, 2], "aa", "局部线索"),
            ("two_days", [0, 2], [0, 2], "ab", "多日复现"),
            ("separate_weeks", [0, 2, 3], [0, 3, 8], "abc", "跨周复现")]:
        data = [dict(id=str(i), session=c, time=86400*d, text=names[i])
                for i, d, c in zip(indices, days, chats)]
        lines(path, data + data)
        rows, audit = collect([("jsonl", path)])
        result = json.loads(contents(rows, audit, {})["portrait.json"])
        invariants[key] = (len(rows) == len(indices) and len(result["cards"]) == 1
                           and result["cards"][0]["level"] == expected)
    lines(path, [dict(time=i, session=chat, text=text) for i, (chat, text) in enumerate((
        ("a", "Compare two cities"), ("b", "Export the picture"), ("a", "Fix an issue"),
        ("a", "Water the plants"), ("b", "Review the map"), ("a", "How are the seeds?")))])
    rows, audit = collect([("jsonl", path)])
    trace = attribution(json.loads(contents(rows, audit, {})["portrait.json"]), rows)
    invariants["adjacency"] = trace["valid_pairs"] == trace["pairs"] == 2
    return dict(readers=sources(tmp, collect), privacy=marker_checks, invariants=invariants)


def run(root, texts, perf):
    sys.addaudithook(offline)
    sys.path.insert(0, str(root))
    import turnportrait
    from turnportrait.corpus import collect
    from turnportrait.output import contents

    check(Path(turnportrait.__file__).resolve().parent == root / "turnportrait", "Wrong project import")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        path = tmp / "dataset.jsonl"
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        records = [dict(time=(start + timedelta(days=i)).isoformat(), session=str(i),
                        id=str(i), text=text) for i, text in enumerate(texts)]
        lines(path, records)

        def build():
            events, audit = collect([("jsonl", path)])
            return events, contents(events, audit, {})

        events, files = build()
        report = json.loads(files["portrait.json"])
        checks = probes(tmp, collect, contents)
        checks["invariants"]["deterministic"] = files == build()[1]
        checks["invariants"]["independent_sessions"] = len(events) == report["sessions"]
        predictions = [dict(labels=[], limits=[]) for _ in texts]
        index = {e["ref"]: (datetime.fromisoformat(e["time"])-start).days for e in events}
        check(len(set(index.values())) == len(events), "Source mapping lost")
        for c in report["cards"]:
            for key, dest in (("support", "labels"), ("limits", "limits")):
                for item in c[key]:
                    i = index[item["ref"]]
                    check(0 <= i < len(texts), "Invalid source index")
                    predictions[i][dest].append(c["key"])
        for row in predictions:
            for value in row.values():
                value.sort()
        result = dict(version=turnportrait.__version__, checks=checks, accepted=len(events),
                      report_digest=sha256(files["portrait.json"].encode()).hexdigest(),
                      trace=attribution(report, events), predictions=predictions)
        if perf:
            measurements = []
            for count in (len(texts), len(texts)*5):
                batch = [dict(session=str(i//6), time=1600000000+600*i, id=str(i),
                              text=texts[i % len(texts)]) for i in range(count)]
                lines(path, batch)
                build()
                durations = []
                for _ in range(5):
                    now = time.perf_counter()
                    batch_events, generated = build()
                    durations.append(time.perf_counter()-now)
                measurements.append(dict(n=count, accepted=len(batch_events),
                                         median_ms=round(statistics.median(durations)*1000, 2),
                                         html_bytes=len(generated["report.html"].encode()),
                                         trace=attribution(json.loads(generated["portrait.json"]), batch_events)))
            result["performance"] = measurements
        return result


if __name__ == "__main__":
    request = json.loads(sys.stdin.buffer.read())
    outcome = run(Path(sys.argv[1]).resolve(), request["texts"], request["perf"])
    sys.stdout.buffer.write(encode(outcome).encode())
