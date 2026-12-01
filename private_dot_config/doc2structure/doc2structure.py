"""The dispatcher of the doc2structure container, its entry point. `doc2structure` on the host starts one fresh container
per call; messages go to stderr.

convert --engines NAME[,NAME2] --threads N --timeout SECONDS [--pages A-B] < in.tar > out.tar
    The tar on stdin holds the input files, plain files at the top of the tar. Each engine runs ONCE over all of
    them, so its models load once per call; the whole call gets SECONDS. For each file NAME and each engine that
    succeeded, the tar on stdout holds NAME/ENGINE/ with doc.json, doc.md, tables/<id>.csv, native/ and
    meta.json; NAME/ENGINE.findings, the self-check's findings one per line, when it found something; and, with
    two engines that both succeeded, NAME/disagreements.json.
compare < in.tar > disagreements.json
    The tar holds a/doc.json and b/doc.json, two results of one file.
status
    The engines with their versions and the cage as the container sees it.

Exit codes: 0 done, 1 bad usage or a bad tar (a member that points outside the folder, a member that is not a
plain file at the top), 4 every file converted but the self-check found something, 6 a conversion failed or ran
out of time (stderr names the file); 6 wins over 4.
"""
import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import threading
import time
import traceback

import assemble
import check
import compare

APP = pathlib.Path("/app")
ENGINES = pathlib.Path("/opt/engines")
WORK = pathlib.Path("/work")
# findings written into meta.json and printed to stderr; the .findings file holds them all
SHOWN = 20


class Usage(Exception):
    pass


def say(message):
    print(f"doc2structure: {message}", file=sys.stderr, flush=True)


def version_of(engine):
    return (ENGINES / engine / "VERSION").read_text(encoding="utf-8").strip()


def unpack(stream, dest, top_only):
    """Unpacks the tar on STREAM into DEST and returns the member names. Every member must be a plain file;
    TOP_ONLY: at the top of the tar. Raises Usage for a member that points outside the folder."""
    bad, names = [], []
    try:
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            for member in tar:
                parts = member.name.split("/")
                if member.name.startswith("/") or ".." in parts:
                    bad.append(f"tar member points outside the folder: {member.name}")
                    continue
                if member.isdir():
                    continue
                name = "/".join(p for p in parts if p not in ("", "."))
                if not member.isreg() or not name or (top_only and "/" in name):
                    bad.append(f"not a plain file at the top of the tar: {member.name}")
                    continue
                if name in names:
                    bad.append(f"two tar members share the name: {name}")
                    continue
                names.append(name)
                if bad:
                    continue
                target = dest / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, open(target, "wb") as out:
                    shutil.copyfileobj(source, out)
    except tarfile.TarError as error:
        raise Usage(f"the input is not a tar ({error})") from None
    if bad:
        raise Usage("\n".join(bad))
    if not names:
        raise Usage("the tar holds no files")
    return names


def pack(root):
    """Writes the folder ROOT as a tar to stdout."""
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(root.rglob("*")):
            tar.add(path, arcname=str(path.relative_to(root)), recursive=False)


def run_engine(engine, files, threads, pages, deadline, out_root):
    """Runs ENGINE once over FILES. Returns ({file name: its stdout line}, why the engine ended badly or None,
    peak memory in MB)."""
    out_root.mkdir(parents=True)
    command = [str(ENGINES / engine / "run"), "--threads", str(threads)]
    if pages:
        command += ["--pages", pages]
    command += [str(out_root)] + [str(f) for f in files]
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return {}, "no time was left for it", None
    log = WORK / f"{engine}.log"
    try:
        with open(log, "wb") as errors:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
                                       start_new_session=True)
    except OSError as error:
        return {}, f"it could not start: {error}", None
    timed_out = threading.Event()

    def stop():
        timed_out.set()
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    timer = threading.Timer(remaining, stop)
    timer.start()
    lines = {}
    for raw in process.stdout:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict) and isinstance(line.get("file"), str):
            lines[os.path.basename(line["file"])] = line
    _, status, usage = os.wait4(process.pid, 0)
    timer.cancel()
    process.returncode = os.waitstatus_to_exitcode(status)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    why = None
    if timed_out.is_set():
        why = "it was stopped after the time limit"
    elif process.returncode != 0:
        tail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-5:]
        why = f"it ended with code {process.returncode}" + ("; it said: " + " | ".join(tail) if tail else "")
    return lines, why, round(usage.ru_maxrss / 1024)


def page_count(path):
    if not check.is_pdf(path):
        return None
    run = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True)
    match = re.search(r"^Pages:\s+(\d+)$", run.stdout, re.M)
    return int(match.group(1)) if match else None


def finish(engine, name, raw, target, meta, facts, path, pages):
    """Assembles one engine's output for one file into TARGET and runs the self-check. Returns the findings."""
    doc = assemble.build_doc(raw, meta)
    assemble.write(doc, target)
    if (raw / "native").is_dir():
        shutil.copytree(raw / "native", target / "native", symlinks=True)
    else:
        (target / "native").mkdir()
    result = check.run(doc, path, pages)
    findings = result.pop("findings")
    result["findings"] = len(findings)
    result["first_findings"] = findings[:SHOWN]
    facts["check"] = result
    (target / "meta.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if findings:
        (target.parent / f"{engine}.findings").write_text("\n".join(findings) + "\n", encoding="utf-8")
        say(f"{name}: {engine}: {check.summary(result)}")
        for line in findings[:SHOWN]:
            say(f"{name}: {engine}: {line}")
        if len(findings) > SHOWN:
            say(f"{name}: {engine}: {len(findings) - SHOWN} more findings")
    return findings


def convert(args):
    options = parse(args, {"--engines", "--threads", "--timeout", "--pages"})
    engines = options.get("--engines", "").split(",")
    for engine in engines:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", engine) or not (ENGINES / engine / "run").exists():
            raise Usage(f"no engine named {engine!r} (there are: {' '.join(installed())})")
    if len(set(engines)) != len(engines) or len(engines) > 2:
        raise Usage("one engine or two different ones")
    threads = number(options.get("--threads"), "--threads")
    deadline = time.monotonic() + number(options.get("--timeout"), "--timeout")
    pages = options.get("--pages")
    span = None
    if pages is not None:
        match = re.fullmatch(r"([1-9][0-9]*)-([1-9][0-9]*)", pages)
        if not match or int(match.group(1)) > int(match.group(2)):
            raise Usage("--pages takes A-B, two page numbers with A <= B")
        span = (int(match.group(1)), int(match.group(2)))

    inbox = WORK / "in"
    inbox.mkdir()
    names = sorted(unpack(sys.stdin.buffer, inbox, top_only=True))
    files = [inbox / name for name in names]
    hashes = {name: hashlib.sha256((inbox / name).read_bytes()).hexdigest() for name in names}
    counts = {name: page_count(inbox / name) for name in names}
    doc2structure_version = (APP / "VERSION").read_text(encoding="utf-8").strip()

    results = WORK / "res"
    results.mkdir()
    failed = found = False
    ok = {name: [] for name in names}
    for engine in engines:
        engine_version = version_of(engine)
        raw_root = WORK / "raw" / engine
        lines, why, peak = run_engine(engine, files, threads, pages, deadline, raw_root)
        for name in names:
            line = lines.get(name)
            if line is None:
                say(f"{name}: {engine}: no result: " + (why or "the engine said nothing about this file"))
                failed = True
                continue
            if line.get("ok") is not True:
                say(f"{name}: {engine}: failed: {line.get('error') or 'the engine gave no reason'}")
                failed = True
                continue
            meta = {"file": name, "sha256": hashes[name], "pages": counts[name], "engine": engine,
                    "engine_version": engine_version, "options": {"pages": pages}}
            facts = {"doc2structure_version": doc2structure_version, "engine": engine, "engine_version": engine_version,
                     "seconds": line.get("seconds"), "threads": threads, "peak_rss_mb": peak}
            target = results / name / engine
            try:
                if finish(engine, name, raw_root / name, target, meta, facts, inbox / name, span):
                    found = True
                ok[name].append(engine)
            except (assemble.ContractError, OSError) as error:
                say(f"{name}: {engine}: failed: the engine's output breaks the contract: {error}")
                failed = True
                shutil.rmtree(target, ignore_errors=True)
                (results / name / f"{engine}.findings").unlink(missing_ok=True)
        if why and any(name in lines for name in names):
            say(f"{engine}: {why}")

    if len(engines) == 2:
        for name in names:
            if len(ok[name]) == 2:
                docs = [json.loads((results / name / e / "doc.json").read_text(encoding="utf-8")) for e in engines]
                report = compare.compare(*docs)
                (results / name / "disagreements.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    pack(results)
    return 6 if failed else 4 if found else 0


def compare_command(args):
    parse(args, set())
    inbox = WORK / "in"
    inbox.mkdir()
    names = set(unpack(sys.stdin.buffer, inbox, top_only=False))
    if names != {"a/doc.json", "b/doc.json"}:
        raise Usage("the tar must hold exactly a/doc.json and b/doc.json")
    docs = []
    for side in ("a", "b"):
        try:
            doc = json.loads((inbox / side / "doc.json").read_text(encoding="utf-8"))
        except ValueError as error:
            raise Usage(f"{side}/doc.json is not JSON: {error}") from None
        if not isinstance(doc, dict) or doc.get("schema") != "doc2structure/1":
            raise Usage(f"{side}/doc.json is not a doc2structure/1 document")
        docs.append(doc)
    if docs[0]["meta"]["sha256"] != docs[1]["meta"]["sha256"]:
        raise Usage("the two results are of two different files (their sha256 differ)")
    sys.stdout.write(json.dumps(compare.compare(*docs), ensure_ascii=False, indent=1) + "\n")
    return 0


def installed():
    return sorted(p.name for p in ENGINES.iterdir() if (p / "run").exists())


def status(args):
    parse(args, set())
    print(f"doc2structure {(APP / 'VERSION').read_text(encoding='utf-8').strip()}, python {platform.python_version()}")
    for engine in installed():
        print(f"engine {engine} {version_of(engine)}")
    print(f"user: {subprocess.run(['id'], capture_output=True, text=True).stdout.strip()}")
    try:
        with open("/cage-probe", "w"):
            pass
        print("root file system: WRITABLE")
    except OSError:
        print("root file system: read-only")
    print(f"network interfaces: {' '.join(sorted(os.listdir('/sys/class/net')))}")
    try:
        socket.getaddrinfo("deb.debian.org", 443)
        print("name lookup: WORKS")
    except OSError:
        print("name lookup: fails")
    limits = []
    for name in ("memory.max", "cpu.max", "pids.max"):
        try:
            limits.append(f"{name} {pathlib.Path('/sys/fs/cgroup', name).read_text().strip()}")
        except OSError:
            limits.append(f"{name} unreadable")
    print(f"limits: {', '.join(limits)}")
    mounts = pathlib.Path("/proc/mounts").read_text().splitlines()
    for folder in ("/work", "/tmp"):
        print(f"{folder}: {' '.join(m for m in mounts if m.split()[1:2] == [folder]) or 'not a mount'}")
    return 0


def parse(args, known):
    options = {}
    if len(args) % 2:
        raise Usage(f"options come in pairs: {' '.join(args)}")
    for key, value in zip(args[::2], args[1::2]):
        if key not in known or key in options:
            raise Usage(f"unknown or repeated option: {key}")
        options[key] = value
    missing = {"--engines", "--threads", "--timeout"} & known - set(options)
    if missing:
        raise Usage(f"missing: {' '.join(sorted(missing))}")
    return options


def number(value, name):
    if value is None or not re.fullmatch(r"[1-9][0-9]*", value):
        raise Usage(f"{name} takes a whole number from 1")
    return int(value)


def main(argv):
    commands = {"convert": convert, "compare": compare_command, "status": status}
    if not argv or argv[0] not in commands:
        say("usage: convert --engines NAME[,NAME2] --threads N --timeout SECONDS [--pages A-B] < in.tar > out.tar"
            " | compare < in.tar | status")
        return 1
    try:
        return commands[argv[0]](argv[1:])
    except Usage as error:
        for line in str(error).splitlines():
            say(line)
        return 1
    except Exception:
        say("the dispatcher failed:")
        traceback.print_exc()
        return 6


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
