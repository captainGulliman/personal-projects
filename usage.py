"""V3.2-A. Project-scoped local accounting. Reports never mutate evidence."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

flow = None
CODEX_ROOT = Path.home()/".codex"/"sessions"
DS_ROOT = Path.home()/".dsh"/"sessions"
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")


def commands(sp):
    p = sp.add_parser("usage", help="只读复算已关联的会话与任务")
    p.add_argument("project")
    p.add_argument("--format", choices=("brief", "json", "md"), default="brief")
    p.add_argument("--no-ds-logs", action="store_true", help="仅从任务状态读取 DS 用量")
    p = sp.add_parser("usage-bind", help="在独立索引中关联明确指定的任务或 Codex 区间")
    p.add_argument("project")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--session", help="Codex 会话 UUID")
    group.add_argument("--task", help="独立 DS 任务编号")
    p.add_argument("--day", help="会话文件所在日期 YYYY-MM-DD")
    p.add_argument("--from", dest="start", help="起始时间，含时区")
    p.add_argument("--until", help="结束时间，含时区，右端不包含")
    p.add_argument("--label", help="阶段或独立模块编号")
    p.add_argument("--previous")
    p.add_argument("--employee")
    p.add_argument("--channel", choices=("cmd", "mcp", "unknown"), default="unknown")


def instant(value):
    t = datetime.fromisoformat(value)
    flow.require(t.tzinfo is not None, "时间必须带时区")
    return t.astimezone(timezone.utc)


def index_path(project):
    return flow.plain(flow.ROOT/"usage-index")/(flow.clean(project)+".json")


def index(project):
    p = index_path(project)
    data = flow.load(p) if p.exists() else dict(project=project, sessions=[], tasks={})
    flow.require(data["project"] == project, "索引项目不匹配")
    return data


def read_spec(project):
    return flow.local_module("memory").info(project)


def source_file(item):
    sid = str(UUID(item["session"]))
    flow.require(sid == item["session"], "会话编号不规范")
    folder = CODEX_ROOT
    for part in date.fromisoformat(item["day"]).isoformat().split("-"):
        folder = flow.plain(folder/part)
    files = list(folder.glob("rollout-*-"+sid+".jsonl"))
    flow.require(len(files) == 1, "请核对指定会话日期和编号，未唯一匹配")
    return flow.plain(files[0])


def check_header(row, sid):
    meta = row.get("payload", {})
    flow.require(row.get("type") == "session_meta" and meta.get("id") == sid and
                 meta.get("session_id", sid) == sid, "会话编号不匹配")
    flow.require(Path(meta.get("cwd", "")) == flow.ROOT, "会话工作目录与框架不一致")
    return meta


def attach(project, *, task=None, label=None, previous=None, employee=None,
           channel="unknown", session=None, day=None, start=None, until=None):
    """Caller holds flow.write_lock. Exact repeated bindings are idempotent."""
    read_spec(project)
    path = index_path(project)
    doc = index(project)
    label = flow.clean(label or task or "delivery")
    if task:
        flow.require(not (day or start or until), "任务关联不接受会话时间")
        folder = flow.job(task)
        flow.require((folder/"task.md").is_file(), "任务不存在")
        flow.require(not (folder/"plan-link.json").exists(), "计划阶段已由计划自动关联")
        flow.require(folder.name == flow.state(folder)["id"], "任务编号大小写不符")
        employee = flow.clean(employee) if employee else None
        if previous:
            old = doc["tasks"].get(flow.clean(previous))
            flow.require(old and old["label"] == label and task != previous, "上次尝试与模块不一致")
            employee = employee or old["employee"]
        row = dict(label=label, previous=previous, employee=employee, channel=channel)
        if task in doc["tasks"]:
            flow.require(doc["tasks"][task] == row, "已关联其他元数据")
            return False
        flow.require(not any(v["label"] == label and v["previous"] == previous
                             for v in doc["tasks"].values()), "已有首轮或后续尝试，请核对关联")
    else:
        flow.require(day and start and until and not (employee or previous) and channel == "unknown",
                     "会话需指定 --day、--from、--until，不接受任务参数")
        if session == "current":
            session = os.environ.get("CODEX_THREAD_ID")
            flow.require(session, "当前进程没有 CODEX_THREAD_ID，请显式传入会话编号")
        lo, hi = instant(start), instant(until)
        flow.require(lo < hi, "时间范围为空")
        row = dict(session=session, day=date.fromisoformat(day).isoformat(), label=label,
                   start=lo.isoformat(), until=hi.isoformat())
        if row in doc["sessions"]:
            return False
        with source_file(row).open(encoding="utf-8-sig") as stream:
            check_header(json.loads(stream.readline()), session)
    for other in path.parent.glob("*.json"):
        existing = flow.load(other)
        if task:
            flow.require(all(t.casefold() != task.casefold() for t in existing["tasks"]),
                         "任务已关联其他项目")
        else:
            for x in existing["sessions"]:
                flow.require(x["session"] != session or hi <= instant(x["start"])
                             or lo >= instant(x["until"]), "会话时间范围重叠，请检查索引")
    if task:
        doc["tasks"][task] = row
    else:
        doc["sessions"].append(row)
    path.parent.mkdir(exist_ok=True)
    flow.save(path, flow.dumps(doc))
    return True


def check_new(project, task, label):
    read_spec(project)
    flow.require(not flow.job(task).exists(), "任务编号已占用")
    flow.require(all(v["label"] != label for v in index(project)["tasks"].values()),
                 "模块已存在，返工请用 retry")


def inherit(old, new):
    """Carry registered side-task ownership across manual and automatic retries."""
    for p in index_path("index").parent.glob("*.json"):
        doc = flow.load(p)
        meta = doc["tasks"].get(old)
        if meta:
            attach(doc["project"], task=new, label=meta["label"], previous=old)
            return


def numbers(value):
    if not isinstance(value, dict):
        return None
    nums = tuple(value.get(k) for k in FIELDS)
    if any(type(v) is not int or v < 0 for v in nums):
        return None
    a, b, c, d, total = nums
    return nums if a+c == total and b <= a and d <= c else None


def add_counts(out, delta):
    a, b, c, d, total = delta
    out.update(new_input=a-b, cached_input=b, output=c, reasoning_in_output=d, total=total)


def text_metrics(payload, counts, seen):
    """Count text bytes as a proxy, never save text or tool arguments."""
    kind = payload.get("type")
    if kind in ("custom_tool_call", "function_call"):
        counts["tool_calls"] += 1
        name = payload.get("name")
        if name == "wait":
            counts["wait_calls"] += 1
        args = payload.get("input") or payload.get("arguments") or ""
        if isinstance(args, str) and re.search(r'\bds_(status|list)\b|workflow\.cmd\s+(?:list|status)\b|status\.json', args):
            counts["status_queries_estimate"] += 1
    elif kind in ("custom_tool_call_output", "function_call_output"):
        counts["tool_returns"] += 1
        output = payload.get("output")
        if isinstance(output, list):
            output = "".join(x["text"] for x in output if isinstance(x, dict)
                             and isinstance(x.get("text"), str))
        if isinstance(output, str) and output:
            b = output.encode()
            h = hashlib.sha256(b).digest()
            counts["tool_text_bytes"] += len(b)
            if h in seen:
                counts["duplicate_text_bytes"] += len(b)
            seen.add(h)
        else:
            counts["nontext_or_empty"] += 1


def new_turn(start):
    return dict(start=start, total=0, samples=0, tool_calls=0, tool_text_bytes=0,
                status_queries_estimate=0, wait_calls=0)


def codex_slice(lines, item, windows):
    """Count cumulative deltas only inside [start, until). Ignore fork inheritance."""
    meta = check_header(json.loads(next(lines)), item["session"])
    lo, hi = instant(item["start"]), instant(item["until"])
    counts, issues = Counter(), Counter()
    prior = None
    turns = []
    seen = set()
    calls = set()
    cache_write_prior = 0
    cache_write_complete = True
    for raw in lines:
        try:
            row = json.loads(raw)
            stamp = instant(row["timestamp"])
            payload = row["payload"]
            if not isinstance(payload, dict):
                raise ValueError
        except (KeyError, ValueError, TypeError):
            issues["invalid_line"] += 1
            continue
        if stamp >= hi:
            break
        active = stamp >= lo
        if row["type"] == "session_meta":
            raise ValueError("unexpected session boundary")
        if active and row["type"]=="token_usage_record":
            request = payload.get("response_id")
            usage = numbers(payload.get("usage"))
            if isinstance(request,str) and request and request not in calls and usage:
                calls.add(request)
                counts["recorded_calls"] += 1
                counts["peak_input"] = max(counts["peak_input"],usage[0])
            continue
        if row["type"] == "response_item" and active:
            extra = Counter()
            text_metrics(payload, extra, seen)
            counts.update(extra)
            if extra:
                if not turns:
                    turns.append(new_turn(None))
                for key in ("tool_calls","tool_text_bytes","status_queries_estimate","wait_calls"):
                    turns[-1][key] += extra[key]
            continue
        if row["type"] != "event_msg":
            continue
        kind = payload.get("type")
        if active and kind == "task_started":
            turns.append(new_turn(stamp.isoformat()))
        if kind != "token_count":
            continue
        if active:
            limits = payload.get("rate_limits") or {}
            bucket = limits.get("primary") or {}
            percent, reset = bucket.get("used_percent"), bucket.get("resets_at")
            if (limits.get("limit_id") == "codex" and bucket.get("window_minutes") == 300
                    and type(percent) in (float, int) and 0 <= percent <= 100
                    and type(reset) is int and 0 < reset < 253402300800):
                windows.append((stamp, reset, percent))
                if not turns:
                    turns.append(new_turn(None))
                turn = turns[-1]
                first_reset = turn.setdefault("account_resets_at", reset)
                if abs(first_reset-reset) > 30 or percent < turn.get("account_last_percent", 0):
                    turn["account_multiple_windows"] = True
                    turn.pop("account_first_percent", None)
                    turn.pop("account_last_percent", None)
                if not turn.get("account_multiple_windows"):
                    turn.setdefault("account_first_percent", percent)
                    turn["account_last_percent"] = percent
        info = payload.get("info")
        if not info:
            if active:
                counts["no_usage_events"] += 1
            continue
        current = numbers(info.get("total_token_usage"))
        last = numbers(info.get("last_token_usage"))
        if current is None:
            if active:
                issues["missing_or_bad_total"] += 1
            continue
        previous = prior
        prior = current
        cache_write = info["total_token_usage"].get("cache_write_input_tokens")
        old_write, cache_write_prior = cache_write_prior, cache_write
        if not active:
            continue
        counts["snapshots"] += 1
        if previous == current:
            counts["duplicate_snapshots"] += 1
            continue
        if previous is None:
            if meta.get("forked_from_id"):
                counts["fork_baselines"] += 1
                continue
            if last is not None and current != last:
                issues["unknown_initial_baseline"] += 1
                delta = last
            else:
                delta = current
        else:
            delta = tuple(v-u for u,v in zip(previous,current))
            if current[-1] < previous[-1]:
                issues["counter_reset"] += 1
                delta = last if last is not None and last[-1] <= current[-1] else None
            elif last is not None and delta != last:
                issues["interval_gap"] += 1
        if delta is None or not numbers(dict(zip(FIELDS, delta))):
            issues["unusable_delta"] += 1
            continue
        if not delta[-1]:
            continue
        counts["samples"] += 1
        if last is not None and last == delta:
            counts["peak_input"] = max(counts["peak_input"],last[0])
        if (type(cache_write) is int and type(old_write) is int and cache_write >= old_write
                and not issues):
            counts["cache_write"] += cache_write-old_write
        else:
            cache_write_complete = False
        add_counts(counts, delta)
        if not turns:
            turns.append(new_turn(None))
        turns[-1]["total"] += delta[-1]
        turns[-1]["samples"] += 1
    if not counts["samples"]:
        issues["no_measured_usage"] += 1
    if not cache_write_complete:
        counts.pop("cache_write",None)
    return dict(label=item["label"], start=item["start"], until=item["until"],
                metrics=dict(counts), warnings=dict(issues), turns=turns)


def codex_report(sessions):
    counts, results, windows = Counter(), [], []
    claimed = defaultdict(list)
    for item in sorted(sessions, key=lambda x: x["start"]):
        lo, hi = instant(item["start"]), instant(item["until"])
        intervals = claimed[item["session"]]
        flow.require(lo < hi and all(b <= lo or a >= hi for a,b in intervals), "会话范围重叠")
        intervals.append((lo,hi))
        samples = []
        try:
            with source_file(item).open(encoding="utf-8-sig") as f:
                part = codex_slice(f, item, samples)
        except (ValueError, OSError, TypeError, KeyError, AttributeError, StopIteration):
            part = dict(label=item["label"], start=item["start"], until=item["until"],
                        warnings={"unreadable_or_unrelated":1}, metrics={})
        else:
            windows.extend(samples)
        results.append(part)
        peak=max(counts["peak_input"],part["metrics"].get("peak_input",0))
        counts.update(part["metrics"])
        counts["peak_input"]=peak
    if any("cache_write" not in p["metrics"] for p in results):
        counts.pop("cache_write",None)
    groups = []
    for stamp, reset, percent in sorted(windows):
        # Servers may round reset timestamps differently across successive samples.
        if (not groups or abs(groups[-1]["resets_at"]-reset) > 30
                or percent < groups[-1]["last_percent"]):
            groups.append(dict(resets_at=reset, first_percent=percent, samples=0))
        group = groups[-1]
        group.update(last_percent=percent, samples=group["samples"]+1)
    stages = {}
    for part in results:
        m = part["metrics"]
        group = stages.setdefault(part["label"],dict(total=0,samples=0,warnings=0,recorded_calls=0))
        group["total"] += m.get("total",0)
        group["recorded_calls"] += m.get("recorded_calls",0)
        group["samples"] += m.get("samples",0)
        group["warnings"] += int(bool(part["warnings"]))
    return dict(metrics=dict(counts) if counts["samples"] else None, ranges=results,stages=stages,
                account_5h_windows=groups, scope="账户共享快照，不归因为项目扣量",
                coverage=dict(bound=len(results), measured=sum(bool(r["metrics"].get("samples")) for r in results),
                              with_warnings=sum(bool(r["warnings"]) for r in results)))


def session_file(folder, session):
    sid = "session-"+str(UUID(session.removeprefix("session-")))
    flow.require(sid == session, "invalid session")
    work = str(folder/"workspace")
    # DSH names workspace directories by replacing non-alphanumeric runs with '-'.
    key = "--"+re.sub(r"[^a-zA-Z0-9_-]+", "-", work).strip("-")+"--"
    log = flow.plain(flow.plain(flow.plain(DS_ROOT/key)/sid)/"session.v4.jsonl.zstd")
    flow.require(log.is_file() and log.stat().st_size <= 64*1024**2, "missing or large DS log")
    return log


def session_details(folder, session):
    """Use the installed Node runtime only for local, size-bounded Zstd logs."""
    sid,work=session,str(folder/"workspace")
    log=session_file(folder,session)
    runtime = shutil.which("node.exe", path=os.environ.get("PATH",""))
    if not runtime or Path(runtime).resolve().is_relative_to(flow.ROOT):
        raise ValueError("node not available")
    child = subprocess.run([runtime, str(flow.plain(flow.ROOT/"usage_ds.cjs")), str(log), sid, work],
                           cwd=Path(runtime).parent, capture_output=True, timeout=12,
                           env={k: v for k,v in os.environ.items() if k.upper() in
                                ("SYSTEMROOT","WINDIR","TEMP","TMP")}, check=True)
    return json.loads(child.stdout)


def entries(project):
    spec = read_spec(project)
    plan = flow.planner()
    registered = index(project)["tasks"]
    tasks = []
    for stage in spec.get("stages", []):
        last = None
        for name in plan.history(project, stage["id"]):
            tasks.append((name, dict(kind="stage", label=stage["id"], previous=last)))
            last = name
    for name, record in registered.items():
        tasks.append((name, dict(record, kind="module")))
    flow.require(len({n.casefold() for n,_ in tasks}) == len(tasks), "重复任务关联")
    return tasks


def attempt(project, name, record, logs):
    folder = flow.job(name)
    s = flow.state(folder)
    flow.require(s["id"] == name, "非对应任务")
    link = folder/"plan-link.json"
    if record["kind"] == "stage":
        meta = flow.load(link)
        flow.require(meta["project"] == project and meta["stage"] == record["label"],
                     "阶段关联不一致")
        record = dict(record,employee=meta.get("employee"))
    else:
        flow.require(not link.exists(), "独立任务与计划冲突")
    seconds = None
    if s.get("started") and s.get("ended"):
        seconds = (instant(s["ended"])-instant(s["started"])).total_seconds()
        flow.require(seconds >= 0, "任务时间顺序错误")
    result = dict(record, id=name, state=s["state"], step=s.get("step"),
                  mode=s.get("mode"), takeover=s.get("takeover"),
                  files=len(s.get("files") or {}),
                  tokens=s.get("tokens"), seconds=seconds, session=s.get("session"),
                  employee=s.get("employee") or record.get("employee"),
                  channel=s.get("channel") or record.get("channel","unknown"), warnings=[])
    if s.get("staff"):
        turn=s["staff"]
        flow.require(turn["employee"]==record.get("employee") and turn["project"]==project,
                     "员工归属不一致")
        result.update(turn=turn["number"],strategy=turn["strategy"],after=turn.get("after"),
                      prompt_bytes=turn.get("prompt_bytes"),step=s.get("completed_steps",0))
        if turn["strategy"]=="resume" and s.get("session"):
            flow.require(s["session"]==turn["resume_id"],"续接会话不一致")
    if s["state"]=="failed" and not s.get("session") and not s.get("step"):
        result["failure"] = "before_session"
        p = folder/"diagnostics.log"
        if p.exists():
            with flow.plain(p).open("rb") as f:
                sample = f.read(8192)
            if b"EPERM" in sample and b"cordis.yml" in sample:
                result["failure"] = "startup_profile_permission"
    elif s["state"]=="needs_fix":
        result["failure"] = "delivery_check"
    if s.get("session") and logs:
        try:
            parent=folder if s.get("staff") else flow.local_module("shell_workspace").log_parent(folder,s)
            stats = s["staff_delta"] if s.get("staff") else session_details(parent, s["session"])
            if stats["total"] != s.get("tokens") or stats["missing"] or stats["steps"] != result["step"]:
                result["warnings"].append("ds_usage_mismatch")
            else:
                result["detail"] = stats
        except (ValueError, OSError, KeyError, subprocess.SubprocessError):
            result["warnings"].append("ds_log_unavailable")
    if s.get("session") and not result.get("detail"):
        if s.get("missing_usage_steps"):
            result["warnings"].append("missing_usage_steps")
        split = s.get("usage_split") or {}
        if (s.get("usage_steps") and s.get("usage_steps") == s.get("step")
                and split.get("total") == s.get("tokens")
                and all(type(split.get(k)) is int and split[k]>=0 for k in
                        ("new_input","cached_input","cache_write","output","total"))
                and sum(split[k] for k in ("new_input","cached_input","cache_write","output"))==split["total"]):
            result["split_only"] = split
    return result


def ds_report(project, logs=True):
    rows, groups, sessions = [], defaultdict(list), set()
    seen_turns, acl = {}, set()
    counts, split, tools = Counter(), Counter(), Counter()
    for name, record in entries(project):
        try:
            r = attempt(project, name, record, logs)
        except (OSError, KeyError, ValueError, TypeError):
            r = dict(record, id=name, state="unreadable", warnings=["bad_task_link_or_status"])
        rows.append(r)
    # Tasks can be drafted in any order. Session attribution follows the employee queue.
    for r in sorted(rows, key=lambda x:x.get("turn",0)):
        name=r["id"]
        if r["state"] == "draft":
            counts["drafts"] += 1
            continue
        groups[(r["kind"],r["label"])].append(r)
        if r["state"] == "unreadable":
            counts["unreadable"] += 1
            continue
        counts["attempts"] += 1
        if r["previous"]:
            counts["retries"] += 1
        if r.get("failure") in ("startup_profile_permission","before_session"):
            counts["failed_before_session"] += 1
        if r.get("seconds") is not None:
            counts["timed"] += 1
            counts["worker_seconds"] += r["seconds"]
            if r.get("session"):
                counts["session_seconds"] += r["seconds"]
        if r.get("session"):
            sid=r["session"]
            continuation = (r.get("strategy")=="resume" and
                            seen_turns.get(sid)==(r["employee"],r["after"],r["turn"]-1))
            if (sid in sessions or r.get("strategy")=="resume") and not continuation:
                r["warnings"].append("duplicate_session_excluded")
                counts["duplicates"] += 1
                continue
            if r.get("turn"):
                seen_turns[sid]=(r["employee"],name,r["turn"])
            counts["turns"] += 1
            sessions.add(sid)
            counts["sessions"] = len(sessions)
            counts["steps"] += r.get("step") or 0
        if r.get("tokens") is not None:
            counts["reported_total"] += r["tokens"]
            counts["metered"] += 1
        elif r["state"] not in ("queued","cancelled"):
            r["warnings"].append("missing_usage")
        detail = r.get("detail")
        usage = detail or r.get("split_only")
        if usage:
            counts["split_sessions"] += 1
            split.update({k:usage[k] for k in ("new_input","cached_input","cache_write","output","total")})
        if detail:
            counts["tool_sessions"] += 1
            tools.update({k:detail[k] for k in ("calls","errors","acl_errors")})
            if detail["acl_errors"]:
                acl.add(r["session"])
            tools["acl_sessions"] = len(acl)
    counts["tasks"] = len(groups)
    for (kind,_), group in groups.items():
        first = next((r for r in group if not r["previous"]), None)
        if first and first.get("session"):
            counts["first_started"] += 1
        if first and first["state"] == "passed":
            counts["first_passed"] += 1
        counts["passed"] += int(any(r["state"]=="passed" for r in group))
        if kind == "stage":
            counts["planned"] += 1
            counts["planned_passed"] += int(group[-1]["state"]=="passed")
        for r in group:
            if r["previous"]:
                prior = next((i for i in group if i["id"]==r["previous"]),None)
                if not prior:
                    r["warnings"].append("missing_previous")
                elif prior.get("failure") in ("startup_profile_permission","before_session"):
                    counts["startup_retries"] += 1
                elif prior["state"] in ("review","needs_fix"):
                    counts["delivery_retries"] += 1
    counts["warning_rows"] = sum(bool(r["warnings"]) for r in rows)
    totals = {k:counts[k] for k in (
        "tasks attempts retries startup_retries delivery_retries sessions failed_before_session "
        "first_started first_passed passed planned planned_passed steps timed worker_seconds "
        "session_seconds metered turns split_sessions tool_sessions warning_rows unreadable duplicates drafts").split()}
    totals["reported_total"] = counts["reported_total"] if counts["metered"] else None
    return dict(metrics=totals, split=dict(split) or None, tools=dict(tools) or None, rows=rows)


def report(project, logs=True):
    read_spec(project)
    ds=ds_report(project, logs)
    return dict(version=flow.VERSION, project=project,
                codex=codex_report(index(project)["sessions"]), ds=ds,
                collaboration=flow.local_module("coordination").compare(project,ds["rows"]),
                scope="仅含明确绑定的 Codex 区间和计划、登记模块。累计工时可并行，Token 不等于实际扣费。")


def markdown(doc):
    cx, ds = doc["codex"], doc["ds"]
    c, d, u, t = cx["metrics"] or {}, ds["metrics"], ds["split"] or {}, ds["tools"] or {}
    def fmt(v):
        return "—" if v is None else f"{v:,}"
    out = [f'# {doc["project"]} 项目用量 · {doc["version"]}', "", doc["scope"], "",
           "## 用量与覆盖范围", "", "| 来源 | 非缓存输入 | 缓存读取 | 缓存写入 | 输出 | 总计 |",
           "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for label, data in [("Codex",c),("DS 有明细的会话",u)]:
        out.append("| "+label+" | "+" | ".join(fmt(data.get(k)) for k in
                                             ("new_input","cached_input","cache_write","output","total"))+" |")
    cov = cx["coverage"]
    out += ["",f'- Codex 有用量的区间 {cov["measured"]}/{cov["bound"]}，有警告的区间 {cov["with_warnings"]}。'
            f'有效增量 {c.get("samples",0)} 份，重复快照 {c.get("duplicate_snapshots",0)} 份。'
            f'推理量 {fmt(c.get("reasoning_in_output"))} 已包含在输出内。',
            f'- DS 任务状态报告合计 {fmt(d["reported_total"])}，{d["sessions"]} 个会话，用量分项覆盖 {d["split_sessions"]}/{d["turns"]} 个执行轮次。'
            f'有时间记录的尝试 {d["timed"]}/{d["attempts"]}，累计 {d["worker_seconds"]:g} 秒，其中已建立会话的尝试 {d["session_seconds"]:g} 秒。',
            "- 破折号表示未取得数据。无授权范围、未登记的模块或日志缺失时，不能据此推断零消耗。",
            "", "## Codex 交互", "",
            f'工具调用 {fmt(c.get("tool_calls"))}，等待工具 {fmt(c.get("wait_calls"))}，疑似状态查询 {fmt(c.get("status_queries_estimate"))}。'
            f'工具返回文本 {fmt(c.get("tool_text_bytes"))} 字节。文本大小不等于模型输入量。', ""]
    for part in cx["ranges"]:
        out += [f'### {part["label"]} · {part["start"]} 至 {part["until"]}',
                "",f'警告 {part["warnings"] or "无"}',""]
        if part.get("turns"):
            out += ["| 轮次 | Token | 工具调用 | 等待 | 疑似状态查询 | 返回文本字节 | 账户首末观测 |",
                    "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
            for n,v in enumerate(part["turns"],1):
                pct = (f'{v["account_first_percent"]:g}% → {v["account_last_percent"]:g}%'
                       if "account_first_percent" in v else "跨窗口" if v.get("account_multiple_windows") else "—")
                out.append(f'| {n} | {fmt(v["total"]) if v["samples"] else "—"} | {v["tool_calls"]} | '
                           f'{v["wait_calls"]} | {v["status_queries_estimate"]} | {fmt(v["tool_text_bytes"])} | {pct} |')
        out.append("")
    out += ["", "五小时额度仅列账户窗口首末观测值，包含其他会话影响，跨窗口不相加。"]
    for window in cx["account_5h_windows"]:
        reset = datetime.fromtimestamp(window["resets_at"],timezone.utc).isoformat()
        out.append(f'- 重置时间 {reset}，{window["first_percent"]:g}% → {window["last_percent"]:g}%（{window["samples"]} 次观测）。')
    out += ["", "## DS 任务与执行", "",
            f'共 {d["attempts"]} 次尝试，首次建立会话 {d["first_started"]}/{d["tasks"]}，'
            f'任务通过 {d["passed"]}/{d["tasks"]}，计划内已尝试阶段通过 {d["planned_passed"]}/{d["planned"]}。'
            f'会话前失败 {d["failed_before_session"]} 次，启动重试 {d["startup_retries"]} 次，交付返工 {d["delivery_retries"]} 次。',
            "",f'工具明细覆盖 {d["tool_sessions"]}/{d["turns"]} 个执行轮次，'
            f'调用 {fmt(t.get("calls"))} 次，失败 {fmt(t.get("errors"))} 次，其中 ACL 错误 {fmt(t.get("acl_errors"))} 次，涉及 {fmt(t.get("acl_sessions"))} 个会话。',
            "", "| 任务 | 来源 | 上次尝试 | 通道 | 状态 | 步数 | Token | 说明 |",
            "| --- | --- | --- | --- | --- | ---: | ---: | --- |"]
    for r in ds["rows"]:
        issues = [r.get("failure",""),*r["warnings"]]
        acl = r.get("detail",{}).get("acl_errors")
        if acl:
            issues.append(f"ACL × {acl}")
        out.append(f'| {r["id"]} | {r["kind"]} | {r["previous"] or "—"} | {r.get("channel","unknown")} | '
                   f'{r["state"]} | {fmt(r.get("step"))} | {fmt(r.get("tokens"))} | {" ".join(issues).strip() or "—"} |')
    out += ["", "任务通过依据为历史验收状态。内容完整性仍以重新核对原件和最终验收为准。"]
    if "collaboration" in doc:
        out.extend(flow.local_module("coordination").summary(doc))
    return "\n".join(out)


def run(args):
    if args.op == "usage-bind":
        with flow.write_lock():
            changed = attach(**{k:v for k,v in vars(args).items() if k!="op"})
        return flow.dumps(dict(project=args.project, changed=changed))
    doc = report(args.project, not args.no_ds_logs)
    if args.format == "md":
        return markdown(doc)
    if args.format == "brief":
        doc["warnings"] = dict(codex=[(i["label"],i["warnings"]) for i in doc["codex"]["ranges"] if i["warnings"]],
                               ds=[(i["id"],i["warnings"]) for i in doc["ds"]["rows"] if i["warnings"]])
        del doc["ds"]["rows"]
        del doc["codex"]["ranges"]
    return flow.dumps(doc)
