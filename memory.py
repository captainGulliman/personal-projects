"""Local project handoffs, per-workflow lessons and evidence-based diagnostics."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib

flow = None  # supplied by main.local_module
OPS = ("start", "projects", "context", "note", "history", "finish", "evaluate",
       "lesson", "lessons", "decide")


def commands(sp):
    def project(op, desc):
        p = sp.add_parser(op, help=desc)
        p.add_argument("project")
        return p

    project("start", "建立仅本地的项目记忆").add_argument("--goal", required=True)
    sp.add_parser("projects", help="列出项目编号和流程")
    for op, desc in [("context", "读取轻量摘要"), ("evaluate", "按项目或跨项目复盘")]:
        sp.add_parser(op, help=desc).add_argument("--project")
    project("history", "按序读取项目记忆").add_argument("--last", type=int, default=10)
    p = project("note", "追加交接，旧版本写入会被拒绝")
    if flow.USAGE_ENABLED:
        p.add_argument("--stage",type=flow.clean,help="开始计量下一阶段")
    p.add_argument("--rev", required=True, type=int)
    p.add_argument("--summary", required=True)
    p.add_argument("--next", required=True)
    p.add_argument("--decision")
    p.add_argument("--issue", help="复盘用的通用问题代码，如 csv-format")
    if flow.BRIEF_ENABLED:
        for key in ("interface", "constraints", "accepted", "unresolved"):
            p.add_argument("--"+key)
        for key in ("checkpoint", "artifact", "source"):
            p.add_argument("--"+key, action="append", default=[], help="相对于项目交付目录，可重复")
    p = project("finish", "保存验收结论及本次评估")
    p.add_argument("--rev", required=True, type=int)
    p.add_argument("--verdict", required=True, choices=("passed", "partial", "blocked"))
    p.add_argument("--summary", required=True)
    p.add_argument("--next", default="已完成")
    p = project("lesson", "提交去标识化经验，默认为待审")
    p.add_argument("key")
    p.add_argument("--text", required=True)
    p.add_argument("--evidence", required=True)
    sp.add_parser("lessons", help="查看经验审核队列").add_argument("--flow")
    p = sp.add_parser("decide", help="审核经验或撤回使用")
    p.add_argument("key")
    p.add_argument("action", choices=("approve", "reject", "retire"))
    p.add_argument("--reason", required=True)
    p.add_argument("--digest", required=True)


def brief(value, size=360):
    value = value.strip()
    flow.require(0 < len(value) <= size, f"摘要字段需为 1 至 {size} 个字符")
    return value


def preview(value, size=240):
    return value if len(value) <= size else value[:size-1] + "…"


def digest(p):
    return hashlib.sha256(flow.plain(p).read_bytes()).hexdigest()


def project_dir(project):
    return flow.planner().folder(project)


def projects():
    root = flow.plain(flow.ROOT/"plans")
    if not root.exists():
        return []
    return sorted(d.name for d in root.iterdir() if d.is_dir() and
                  flow.ID.fullmatch(d.name) and not d.is_symlink() and not d.is_junction())


def info(project):
    d = project_dir(project)
    if (d/"plan.json").exists():
        return flow.planner().snapshot(project)
    flow.require((d/"local.json").is_file(), "未找到项目或计划不完整，请查 projects 和 plans 目录")
    spec = flow.load(d/"local.json")
    flow.require(spec["project"] == project and spec["workflow"] == "local", "项目标识不一致")
    return spec


def review_path(project):
    return flow.plain(flow.plain(flow.ROOT/"deliveries")/flow.clean(project))/"FINAL_REVIEW.md"


def journal(project):
    folder = flow.plain(project_dir(project)/"memory")
    rows = []
    for n, p in enumerate(sorted(folder.glob("*.json")), 1):
        item = flow.load(p)
        flow.require(item["rev"] == n and p.name == f"{n:08d}.json" and
                     item["project"] == project, "交接记录不连续或项目编号错误")
        rows.append(item)
    return rows


def status(spec):
    if spec["workflow"] == "local":
        return dict(stages=[], tokens_reported=0, all_stages_passed=None,
                    final_review_recorded=review_path(spec["project"]).is_file())
    return flow.planner().progress(spec["project"])


def conclusion(spec, progress, rows):
    if not rows or rows[-1]["kind"] != "finish":
        return "open"
    last = rows[-1]
    path = review_path(spec["project"])
    if (not path.is_file() or digest(path) != last["review_sha256"]
            or spec["workflow"] != last["workflow"]
            or (last["verdict"] == "passed" and progress["all_stages_passed"] is False)):
        return "recheck"
    return last["verdict"]


def stats(spec, progress, rows):
    # Reuse saved runner records. Count actual attempts, never drafts or billing estimates.
    attempts = []
    first = Counter()
    retries = 0
    issues = Counter(r["issue"] for r in rows if r.get("issue"))
    for stage in progress["stages"]:
        if stage["state"] == "changed":
            issues["upstream-changed"] += 1
        for index, name in enumerate(stage["attempts"]):
            s = flow.state(flow.job(name))
            if s["state"] == "draft":
                continue
            attempts.append(s)
            if index:
                retries += 1
            elif s["state"] in ("passed", "needs_fix", "failed", "timeout"):
                first[s["state"]] += 1
            if s["state"] in ("needs_fix", "failed", "timeout"):
                issues[s["state"]] += 1
    seconds = [round((datetime.fromisoformat(a["ended"]) -
                      datetime.fromisoformat(a["started"])).total_seconds(), 2)
               for a in attempts if a.get("started") and a.get("ended")]
    count = sum(first.values())
    return dict(project=spec["project"], workflow=spec["workflow"],
                version=spec.get("version"), conclusion=conclusion(spec, progress, rows),
                stages=dict(Counter(s["state"] for s in progress["stages"])),
                attempts=len(attempts), retries=retries, first_completed=count,
                first_passed=first["passed"],
                first_pass_rate=round(first["passed"]/count, 3) if count else None,
                tokens_reported=progress["tokens_reported"], timed_attempts=len(seconds),
                worker_seconds=sum(seconds) if seconds else None, issues=dict(issues))


def suggestions(items):
    counts = Counter(key for item in items for key in item["issues"])
    tips = []
    if any(i["conclusion"] == "recheck" or i["stages"].get("changed") for i in items):
        tips.append("复核变更的交付或验收记录，确认来源后再继续。")
    for key, n in counts.most_common():
        if n >= 3:
            tips.append(f"{key} 涉及 {n} 个项目，先抽查失败样本和原因，再评估是否扩展通用工具或流程。")
    if not tips:
        if len(items) == 1:
            tips.append("单项目仅供复盘。请用 evaluate 检查同流程的跨项目趋势。")
        else:
            tips.append("暂无跨三个项目的重复信号。保留样本，重大问题单独处理。")
    return tips


def evaluate(project=None):
    grouped = defaultdict(list)
    errors = {}
    for name in [project] if project else projects():
        try:
            spec = info(name)
            item = stats(spec, status(spec), journal(name))
            if project:
                return dict(metrics=item, recommendations=suggestions([item]))
            grouped[(item["workflow"], item["version"])].append(item)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if project:
                raise
            errors[name] = str(exc)[:160]
    reports = []
    for (key, version), group in grouped.items():
        totals = {k: sum(i[k] for i in group) for k in
                  ("attempts", "retries", "first_passed", "first_completed", "tokens_reported", "timed_attempts")}
        n = totals["first_completed"]
        reports.append(dict(workflow=key, version=version, projects=len(group),
                            conclusions=dict(Counter(i["conclusion"] for i in group)),
                            first_pass_rate=round(totals["first_passed"]/n, 3) if n else None,
                            worker_seconds=sum(i["worker_seconds"] or 0 for i in group)
                            if totals["timed_attempts"] else None,
                            issue_projects=dict(Counter(k for i in group for k in i["issues"])),
                            recommendations=suggestions(group), **totals))
    return dict(groups=reports, unreadable=errors,
                scope="仅统计 plans 中的项目，按流程版本分组。用量为 DS 报告值，工时为执行次数累计。")


def record(args):
    spec = info(args.project)
    rows = journal(args.project)
    flow.require(len(rows) == args.rev, "另一窗口已更新记忆，请重读 context 再合并")
    row = dict(rev=len(rows)+1, project=args.project, workflow=spec["workflow"],
               kind=args.op, time=flow.now(), summary=brief(args.summary), next=brief(args.next))
    if args.op == "note":
        if args.decision:
            row["decision"] = brief(args.decision, 200)
        if args.issue:
            row["issue"] = flow.clean(args.issue).lower()
        if getattr(args, "resume_packet", None):
            row["resume"] = args.resume_packet
    else:
        path = review_path(args.project)
        flow.require(path.is_file() and flow.read(path).strip(), "请先写入非空的 FINAL_REVIEW.md")
        progress = status(spec)
        if args.verdict == "passed":
            flow.require(progress["all_stages_passed"] is not False, "还有阶段未通过或已变化")
        else:
            flow.require(row["next"] != "已完成", "部分完成或受阻须写明 --next")
        row.update(verdict=args.verdict, review_sha256=digest(path))
        metrics = stats(spec, progress, rows+[row])
        row.update(metrics=metrics, recommendations=suggestions([metrics]))
    folder = flow.plain(project_dir(args.project)/"memory")
    folder.mkdir(exist_ok=True)
    target = folder/f"{row['rev']:08d}.json"
    flow.require(not target.exists(), "交接记录冲突")
    flow.save(target, flow.dumps(row))
    return row

def library():
    return flow.plain(flow.plain(flow.ROOT/"knowledge")/"entries")


def lesson_item(key):
    folder = flow.plain(library()/flow.clean(key))
    doc = folder/"lesson.json"
    data = flow.load(doc)
    flow.require(data["key"] == key, "经验编号不匹配")
    data.update(digest=digest(doc), state="pending")
    brief(data["text"], 180)
    brief(data["evidence"])
    flow.clean(data["workflow"])
    datetime.fromisoformat(data["time"])
    for action in ("approve", "reject", "retire"):
        path = folder/(action+".json")
        if path.is_file():
            review = flow.load(path)
            flow.require(review["digest"] == data["digest"], "审核后经验发生变化")
            data.update(state=action, review=review)
    return data


def lessons(workflow=None, approved=False):
    result, invalid = [], []
    for folder in sorted(library().glob("*")):
        if not folder.is_dir() or not flow.ID.fullmatch(folder.name):
            continue
        try:
            item = lesson_item(folder.name)
            if workflow and item["workflow"] != workflow:
                continue
            if approved:
                if item["state"] != "approve":
                    continue
                item = {k: item[k] for k in ("key", "text", "time")}
            result.append(item)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            invalid.append(folder.name)
    return dict(items=sorted(result, key=lambda v: v["time"], reverse=True), invalid=invalid)


def manage_lessons(args):
    key = flow.clean(args.key)
    folder = flow.plain(library()/key)
    if args.op == "lesson":
        spec = info(args.project)
        item = dict(key=key, project=args.project, workflow=spec["workflow"], time=flow.now(),
                    text=brief(args.text, 180), evidence=brief(args.evidence))
        folder.mkdir(parents=True)
        flow.save(folder/"lesson.json", flow.dumps(item))
    else:
        item = lesson_item(key)
        flow.require(item["digest"] == args.digest, "经验内容已变化，请重新检查")
        expected = "approve" if args.action == "retire" else "pending"
        flow.require(item["state"] == expected, "已处理或状态冲突")
        flow.save(folder/(args.action+".json"), flow.dumps(dict(
            time=flow.now(), reason=brief(args.reason), digest=args.digest)))
    return lesson_item(key)


def context(project):
    out = dict(version=flow.VERSION)
    if not project:
        out.update(flows=flow.planner().available(),
                   projects=len(projects()), guide="SYSTEM_INDEX.md",
                   next="新项目用 start 或 plan，恢复用 projects 和 context --project 编号。均不调用 DS。")
        return out
    spec = info(project)
    rows = journal(project)
    progress = status(spec)
    state = conclusion(spec, progress, rows)
    out.update(project=project, goal=preview(spec["goal"]), workflow=spec["workflow"],
               flow_version=spec.get("version"), rev=len(rows), conclusion=state,
               final_review_recorded=progress["final_review_recorded"])
    if rows:
        last = rows[-1]
        out["handoff"] = {k: last[k] for k in ("time", "summary", "next")}
        out["decisions"] = [r["decision"] for r in rows if r.get("decision")][-3:]
        if flow.BRIEF_ENABLED and last.get("kind") == "note":
            packet = next((r for r in reversed(rows) if r.get("resume")), None)
            if packet:
                out["resume"] = flow.local_module("briefing").restore(project, packet, len(rows))
    steps = progress["stages"]
    if steps:
        out["stage_counts"] = dict(Counter(s["state"] for s in steps))
        out["stages"] = {s["stage"]: s["state"] for s in steps[:12]}
        out["tasks"] = [s["attempts"][-1] for s in steps if s["attempts"]][-8:]
        out["detail"] = f"workflow.cmd next {project}"
        out["ready"] = progress["ready"][:12]
        if progress["all_stages_passed"] and state != "passed":
            out["action"] = "阶段已通过，仍须整合成品、独立复验并记录结论。"
    if state == "recheck" or any(s["state"] == "changed" for s in steps):
        out["warning"] = "验收依据有变，请复核。历史交接内容可能已经过时。"
    if any(s["state"] in ("running", "queued") for s in steps):
        out["action"] = "先核实现有进程、状态与产物，勿重复派发。"
    lib = lessons(spec["workflow"], approved=True)
    out["lessons"] = lib["items"][:3]
    if lib["invalid"]:
        out["skipped_lessons"] = len(lib["invalid"])
    return out


def run(args):
    op = args.op
    if op == "context":
        return context(args.project)
    if op == "evaluate":
        return evaluate(args.project)
    if op == "history":
        info(args.project)
        flow.require(1 <= args.last <= 100, "每次读取 1 至 100 条")
        return journal(args.project)[-args.last:]
    if op == "lessons":
        return lessons(args.flow)
    if op == "projects":
        result = []
        for name in projects():
            try:
                spec = info(name)
                result.append(dict(project=name, workflow=spec["workflow"], created=spec["created"]))
            except (ValueError, OSError, KeyError, TypeError):
                result.append(dict(project=name, error="请核对本地计划"))
        return result
    if op == "note" and flow.BRIEF_ENABLED:
        info(args.project)
        # Hashing large checkpoints must not hold the shared journal lock.
        args.resume_packet = flow.local_module("briefing").capture(args)
    with flow.write_lock():
        if op == "start":
            d = project_dir(args.project)
            spec = dict(project=args.project, workflow="local", goal=brief(args.goal, 2000),
                        created=flow.now(), framework=flow.VERSION)
            flow.require(not d.exists(), "项目编号已存在，请读取 context")
            flow.require(not review_path(args.project).parent.exists(), "交付编号已占用，请换一个编号")
            d.mkdir(parents=True)
            flow.save(d/"local.json", flow.dumps(spec))
            return context(args.project)
        if op in ("lesson", "decide"):
            return manage_lessons(args)
        return record(args)
