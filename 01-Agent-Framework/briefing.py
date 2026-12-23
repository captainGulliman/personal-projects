"""Project-scoped output reduction and verifiable handoffs. No subprocesses."""
import difflib
import hashlib
import json
import re
import time
from pathlib import Path

flow = None
ROLES = ("source", "checkpoint", "artifact")
MAX_LINES = 12
MAX_TEXT = 240
MAX_LINE_BYTES = 1024 * 1024
MAX_DIFF = 10000
BLOCK = 128


def commands(sp):
    p = sp.add_parser("watch", help="本地等待已登记任务，或检查项目日志")
    p.add_argument("project")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--task", action="append", help="可重复指定 DS 任务")
    group.add_argument("--log", help="相对于项目交付目录的 UTF-8 日志")
    p.add_argument("--run", help="等待日志末行 WORKFLOW_EXIT 运行编号 退出码，省略则只回放")
    p.add_argument("--timeout", type=int, default=300, help="最长等待秒数，0 为立即检查")
    p = sp.add_parser("peek", help="预览项目文件、差异或指定行")
    p.add_argument("project")
    p.add_argument("path", help="相对于项目交付目录，指定 --task 时相对于任务目录")
    p.add_argument("--task")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--lines", help="起止行号，如 42:48")
    group.add_argument("--find", help="按字面查找并附相邻行")
    p.add_argument("--column", type=int, default=1, help="长行的起始字符，从 1 开始")


def task_dirs(project, names):
    flow.require(1 <= len(names) <= 16 and len(set(names)) == len(names), "指定 1 至 16 个不同任务")
    allowed = {name for name, _ in flow.local_module("usage").entries(project)}
    flow.require(set(names) <= allowed, "任务未登记在此项目，先核对归属")
    return [flow.job(name) for name in names]


def evidence(project, name, task=None):
    """Only normal relative files under this delivery or a registered task."""
    rel = Path(name)
    flow.require(rel.parts and not rel.anchor and len(name) <= 300, "请用项目内相对路径")
    if task:
        root, = task_dirs(project, [task])
        flow.require(rel.as_posix() in {"diagnostics.log", "reply.md", "progress.jsonl", "status.json"}
                     or rel.parts[:2] == ("workspace", "deliverables"), "仅可查任务结果或诊断")
    else:
        root = flow.local_module("memory").review_path(project).parent
    p = root
    for part in rel.parts:
        flow.require(part != ".." and ":" not in part and not Path(part).is_reserved()
                     and part == part.rstrip(". "), "非法文件路径")
        p = flow.plain(p/part)
    flow.require(p.resolve().is_relative_to(root.resolve()), "文件越界")
    return p


def stamp(p):
    s = flow.plain(p).stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def identity(p):
    before = stamp(p)
    with p.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    flow.require(before == stamp(p), "文件读取时发生变化，请重新核对")
    return dict(sha256=digest, size=before[2], mtime_ns=before[3])


def capture(args):
    brief = flow.local_module("memory").brief
    packet = {k: brief(getattr(args, k), 240)
              for k in ("interface", "constraints", "accepted", "unresolved")
              if getattr(args, k) is not None}
    files = []
    seen = set()
    for role in ROLES:
        for name in getattr(args, role):
            p = evidence(args.project, name)
            flow.require(p not in seen and len(files) < 12, "交接限 12 个不同文件")
            seen.add(p)
            files.append(dict(role=role, path=name, **identity(p)))
    if files:
        packet["files"] = files
    return packet


def restore(project, row, rev):
    saved = row["resume"]
    result = {k: v for k, v in saved.items() if k != "files"}
    issues, files = [], []
    if row["rev"] != rev:
        issues.append("older_note")
    newest_source = 0
    for ref in saved.get("files", []):
        name, role = ref["path"], ref["role"]
        try:
            current = identity(evidence(project, name))
        except (OSError, ValueError):
            status = "missing_or_unreadable"
        else:
            status = "match" if current["sha256"] == ref["sha256"] else "changed"
            if role == "source":
                newest_source = max(newest_source, current["mtime_ns"])
            if role == "checkpoint" and (not current["size"] or current["mtime_ns"] < newest_source):
                status = "empty_or_older_than_source" if status == "match" else status
        files.append(dict(path=name, role=role, status=status))
        if status != "match":
            issues.append(role+"_"+status)
    if any(x.startswith("source_") for x in issues):
        issues.append("recheck_dependent_outputs")
    result.update(rev=row["rev"], files=files, issues=sorted(set(issues)),
                  action="recheck" if issues else "verify_before_use")
    return result


def excerpt(n, text, column=1):
    start = column-1
    return [n, ("…" if start else "") + text[start:start+MAX_TEXT]
            + ("…" if len(text) > start+MAX_TEXT else "")]


def peek(args):
    p = evidence(args.project, args.path, args.task)
    before = stamp(p)
    flow.require(args.column >= 1, "起始字符必须为正")
    out = dict(path=args.path, size=before[2])
    if args.task:
        out["task"] = args.task
    if args.lines:
        lo, hi = map(int, args.lines.split(":"))
        flow.require(1 <= lo <= hi < lo+MAX_LINES, "一次最多取 12 行")
    if args.find is not None:
        flow.require(0 < len(args.find) <= 240, "查询长度需为 1 至 240 字符")
    selected = args.find is not None or args.lines is not None
    # Store only hashes. Explicit reads never consume an automatic diff.
    key = hashlib.sha256(str(p).casefold().encode()).hexdigest()
    folder = flow.plain(flow.plain(flow.ROOT/"brief-cache")/args.project)
    cache = flow.plain(folder/(key+".json"))
    previous = flow.load(cache) if not selected and cache.is_file() else None
    digest = hashlib.sha256()
    indexes, snippets, hits, blocks = [], {}, [], []
    group = hashlib.sha256()
    total, binary, matches = 0, False, 0
    with p.open("rb") as f:
        while chunk := f.readline(MAX_LINE_BYTES+1):
            digest.update(chunk)
            total += 1
            if len(chunk) > MAX_LINE_BYTES or b"\0" in chunk:
                binary = True
            if not binary:
                try:
                    text = chunk.decode("utf-8-sig" if total == 1 else "utf-8").rstrip("\r\n")
                except UnicodeDecodeError:
                    binary = True
            if binary:
                while chunk := f.read(MAX_LINE_BYTES):
                    digest.update(chunk)
                break
            item = excerpt(total, text, args.column)
            if selected:
                if args.find is not None:
                    if hits and total == hits[-1]+1:
                        snippets[total] = item
                    if args.find in text:
                        matches += 1
                        if len(hits) < 4:
                            hits.append(total)
                            if total > 1:
                                snippets[total-1] = prior
                            snippets[total] = excerpt(total, text, max(1, text.find(args.find)-60))
                    prior = item
                elif lo <= total <= hi:
                    snippets[total] = item
            else:
                group.update(chunk)
                if total % BLOCK == 0 and len(blocks) <= MAX_DIFF:
                    blocks.append(group.hexdigest())
                    group = hashlib.sha256()
                if total <= MAX_DIFF:
                    indexes.append(hashlib.sha256(chunk).hexdigest())
                snippets[total] = item
                if total > MAX_DIFF + 4:
                    snippets.pop(total-4, None)
    flow.require(before == stamp(p), "读取期间文件变化，未更新缓存")
    out["sha256"] = digest.hexdigest()
    if binary:
        out["notice"] = "binary_non_utf8_or_oversize_line"
        snippets = {}
    else:
        out["lines"] = total
    if selected:
        if args.find is not None:
            out.update(matches=matches, hits=hits)
        out["sample"] = list(snippets.values())
        return out
    if previous and previous["sha256"] == out["sha256"]:
        out["state"] = "unchanged"
        return out
    hashes = indexes if not binary and total <= MAX_DIFF else None
    if total % BLOCK:
        blocks.append(group.hexdigest())
    if binary or len(blocks) > MAX_DIFF:
        blocks = None
    out["state"] = "changed" if previous else "first"
    sample = set()
    if previous and hashes is not None and previous.get("lines") is not None:
        changes = []
        for tag, a, b, c, d in difflib.SequenceMatcher(None, previous["lines"], hashes).get_opcodes():
            if tag == "equal":
                continue
            changes.append(dict(old_start=a+1, removed=b-a, new_start=c+1, added=d-c))
            sample.update(range(max(1, c), min(total, d+1)+1))
        out.update(changes=changes[:6], regions=len(changes))
    elif previous and blocks is not None and previous.get("blocks") is not None:
        old = previous["blocks"]
        delta = [i for i in range(max(len(old), len(blocks))) if old[i:i+1] != blocks[i:i+1]]
        out.update(changed_blocks=len(delta), old_lines=previous["count"],
                   ranges=[[i*BLOCK+1, min((i+1)*BLOCK, max(total, previous["count"]))]
                           for i in delta[:6]], notice="block_ranges_check_with_lines_or_find")
    elif not binary:
        sample = set(range(1, min(6, total)+1)) | set(range(max(1, total-3), total+1))
        out["preview_only"] = len(sample) < total
        if previous:
            out["notice"] = "diff_unavailable_check_original"
    out["sample"] = [snippets[i] for i in sorted(sample)[:MAX_LINES]]
    out["sample_truncated"] = len(sample) > MAX_LINES
    with flow.write_lock():
        folder.mkdir(parents=True, exist_ok=True)
        flow.require((flow.load(cache) if cache.is_file() else None) == previous
                     and stamp(p) == before, "预览基线已变化，请重读")
        flow.save(cache, json.dumps(dict(sha256=out["sha256"], lines=hashes,
                                         blocks=blocks, count=total)))
    return out

# These are triage hints. The wrapper's run-specific exit marker is mandatory for completion.
ERROR = re.compile(r"\b(?:\w*errors?|\w*exception|fatal|failed|panic|traceback|out of memory|"
                   r"permission denied|segmentation fault|killed|nan|inf)\b|^! |错误|失败|异常|无权限", re.I)
ZERO = re.compile(r"\b0 (?:failed|errors?)\b|\b(?:errors?|failed)\s*[:=]\s*0\b", re.I)
DECIDE = re.compile(r"WORKFLOW_DECISION\b|需要确认|等待输入|approval required|\[y/n\]", re.I)
METRIC = re.compile(r"\b(?:epoch|loss|accuracy|f1|passed|result|saved|checkpoint|output written)\b"
                    r"|结果|保存|通过", re.I)
EXIT = re.compile(r"WORKFLOW_EXIT ([a-zA-Z0-9_-]{1,64}) (-?\d{1,10})")


class Log:
    def __init__(self):
        self.lines = self.errors = self.decisions = self.offset = 0
        self.signals, self.latest = [], []
        self.partial = b""
        self.previous = self.exit = self.problem = None
        self.digest = hashlib.sha256()

    def line(self, raw):
        self.lines += 1
        try:
            text = raw.decode("utf-8-sig" if self.lines == 1 else "utf-8").rstrip("\r\n")
        except UnicodeDecodeError:
            self.problem = "invalid_utf8"
            return
        if "\0" in text:
            self.problem = "binary_log"
            return
        if self.exit:
            self.problem = "data_after_exit"
        match = EXIT.fullmatch(text)
        if match:
            self.exit = (match[1], int(match[2]))
            return
        if text.startswith("WORKFLOW_EXIT"):
            self.problem = "bad_exit_marker"
        text_for_error = ZERO.sub(lambda m: " "*len(m[0]), text)
        error, question = ERROR.search(text_for_error), DECIDE.search(text)
        if error or question:
            self.errors += int(bool(error))
            self.decisions += int(bool(question))
            if len(self.signals) < 5:
                self.signals.append(excerpt(self.lines, text, max(1, (error or question).start()-60)))
            else:
                self.signals[-1] = excerpt(self.lines, text, max(1, (error or question).start()-60))
        elif METRIC.search(text):
            self.latest = self.latest[-1:] + [excerpt(self.lines, text)]

    def poll(self, p, replay=False):
        if not p.exists():
            if self.previous or replay:
                self.problem = "log_missing"
            return
        current = stamp(p)
        if self.previous and (current[:2] != self.previous[:2] or current[2] < self.offset
                              or (current[2] == self.offset and current != self.previous)):
            self.problem = "log_replaced_or_truncated"
            return
        self.previous = current
        with p.open("rb") as f:
            f.seek(self.offset)
            while self.offset < current[2] and not self.problem:
                buf = f.readline(min(current[2]-self.offset, MAX_LINE_BYTES+1))
                if not buf:
                    self.problem = "log_short_read"
                    break
                self.offset += len(buf)
                self.digest.update(buf)
                self.partial += buf
                if len(self.partial) > MAX_LINE_BYTES:
                    self.problem = "oversize_line"
                    break
                if self.partial.endswith(b"\n"):
                    self.line(self.partial)
                    self.partial = b""
        if replay and self.partial and not self.problem:
            self.line(self.partial)
            self.partial = b""

    def result(self, args, p):
        replay = not args.run
        self.poll(p, replay)
        out = dict(path=args.log, lines=self.lines, errors=self.errors, decisions=self.decisions,
                   signals=self.signals, latest=self.latest)
        if self.partial:
            out["partial_line"] = self.lines+1
        if self.exit:
            out.update(run=self.exit[0], exit_code=self.exit[1])
            if args.run and self.exit[0] != args.run:
                self.problem = "wrong_run"
            if self.partial:
                self.problem = "data_after_exit"
            if not self.problem and identity(p)["sha256"] != self.digest.hexdigest():
                self.problem = "log_changed"
        if self.problem:
            out.update(event="recheck", issue=self.problem, at_line=self.lines or 1)
        elif self.exit and self.exit[1] != 0:
            out["event"] = "failed"
        elif self.errors:
            out["event"] = "error_signal"
        elif self.decisions:
            out["event"] = "decision"
        elif self.exit and args.run:
            out["event"] = "completed"
        elif replay:
            out["event"] = "snapshot"
        else:
            out["event"] = "waiting"
        return out


def task_snapshot(dirs, transitions):
    rows, events = [], set()
    for d in dirs:
        s = flow.state(d)
        flow.require(s["id"] == d.name, "任务状态编号不符")
        state = s["state"]
        history = transitions.setdefault(d.name, [])
        if not history or history[-1] != state:
            history.append(state)
        row = dict(task=d.name, states=history[-6:], step=s.get("step"),
                   evidence=f"tasks/{d.name}/status.json")
        if state in ("review","needs_fix") and s.get("gate"):
            row.update(pending=s.get("pending"), audit=f"workflow.cmd audit {d.name}")
        if state in ("failed", "cancelled", "needs_fix"):
            events.add("failed")
            row["error"] = str(s.get("error", state))[:MAX_TEXT]
            path = flow.plain(d/"diagnostics.log")
            if path.is_file():
                log = Log()
                log.poll(path, True)
                row.update(diagnostics=f"tasks/{d.name}/diagnostics.log",
                           errors=log.errors, signals=log.signals[:2], issue=log.problem)
        elif state in ("queued", "running"):
            events.add("waiting")
        elif state == "review":
            events.add("decision" if s.get("pending") else "review")
        elif state != "passed":
            events.add("decision")
        rows.append(row)
    event = next((k for k in ("failed", "decision", "waiting", "review") if k in events), "completed")
    return dict(event=event, tasks=rows)


def watch(args):
    flow.require(0 <= args.timeout <= 7200, "等待范围 0 到 7200 秒")
    if args.task:
        flow.require(not args.run, "--run 仅用于日志")
        dirs, transitions = task_dirs(args.project, args.task), {}
    else:
        if args.run is not None:
            flow.clean(args.run)
        p, log = evidence(args.project, args.log), Log()
    start = time.monotonic()
    checks = 0
    while True:
        checks += 1
        out = task_snapshot(dirs, transitions) if args.task else log.result(args, p)
        elapsed = time.monotonic()-start
        if out["event"] != "waiting":
            break
        if elapsed >= args.timeout:
            out["event"] = "timeout"
            break
        time.sleep(min(1, args.timeout-elapsed))
    return dict(**out, local_checks=checks, elapsed_ms=int(elapsed*1000))


def run(args):
    flow.local_module("memory").info(args.project)
    return peek(args) if args.op == "peek" else watch(args)
