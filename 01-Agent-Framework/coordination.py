"""Project accounting and work allocation. Never dispatches or grants permissions."""
import json
import os
import sys
from datetime import datetime, timezone
from uuid import UUID

flow = None
ERRORS = (ValueError, OSError, KeyError, TypeError, AttributeError, StopIteration)


def commands(sp):
    p = sp.add_parser("track", help="从本轮恢复项目计量，或保存阶段边界")
    p.add_argument("project", type=flow.clean)
    p.add_argument("--stage", type=flow.clean, default="work", help="下一阶段编号")
    p.add_argument("--stop", action="store_true")
    p = sp.add_parser("team", help="登记职责或接手原因，不派发")
    p.add_argument("project", type=flow.clean)
    for key in ("make","consult","lead"):
        p.add_argument("--"+key, action="append", type=flow.clean, default=[])
    p.add_argument("--takeover", action="append", default=[], metavar="MODULE=原因")


def pointer(u):
    sid = str(UUID(os.environ.get("CODEX_THREAD_ID","")))
    folder = flow.plain(u.index_path("index").parent/"active")
    return sid, flow.plain(folder/(sid+".json"))


def current_turn(u,sid):
    # Match this thread only. A directory name or a title never establishes ownership.
    paths = list(u.CODEX_ROOT.glob("*/*/*/rollout-*-"+sid+".jsonl"))
    flow.require(len(paths)==1,"当前会话日志缺失或不唯一")
    day = "-".join(paths[0].parts[-4:-1])
    src = u.source_file(dict(day=day,session=sid))
    start = None
    with src.open("rb") as f:
        u.check_header(json.loads(f.readline()),sid)
        for line in f:
            if b'task_started' not in line or not line.endswith(b'\n'):
                continue
            row = json.loads(line)
            if row["type"]=="event_msg" and row["payload"].get("type")=="task_started":
                start = u.instant(row["timestamp"])
    flow.require(start is not None,"缺少本轮起点，请按时间手动绑定")
    return day,start


def checkpoint(project,stage=None,stop=False,require_active=False):
    u = flow.local_module("usage")
    u.read_spec(project)
    sid,path = pointer(u)
    day,start = current_turn(u,sid)
    with flow.write_lock():
        old = flow.load(path) if path.exists() else {}
        same = old.get("project")==project
        if require_active and not same:
            raise ValueError("未开启该项目计量")
        until = datetime.now(timezone.utc)
        if same:
            start = u.instant(old["until"])
        else:
            # Never backfill a gap across project switches or a stopped interval.
            if old:
                start = max(start,u.instant(old["until"]))
            for doc in path.parent.parent.glob("*.json"):
                for item in flow.load(doc)["sessions"]:
                    if item["session"]==sid:
                        start = max(start,u.instant(item["until"]))
        label = old["stage"] if same else stage or "work"
        u.attach(project,session=sid,day=day,start=start.isoformat(),
                 until=until.isoformat(),label=label)
        path.parent.mkdir(exist_ok=True)
        flow.save(path,flow.dumps(dict(project=None if stop else project,
                  stage=stage or label,until=until.isoformat())))
        result = dict(saved=label,active=not stop,until=until.isoformat())
        if old.get("project") and not same:
            result["warning"]="已切换项目，上个项目仅计至上次保存点，请核对间隔"
        return result


def owner(task):
    u = flow.local_module("usage")
    try:
        _,path = pointer(u)
    except ValueError:
        path = None
    project = flow.load(path)["project"] if path and path.exists() else None
    matches = [p for p in flow.local_module("memory").projects()
               if task.casefold().startswith(p.casefold()+"-")]
    if not project:
        # Without an active window only accept a unique explicit team assignment.
        if len(matches)==1 and task[len(matches[0])+1:] in u.index(matches[0]).get("roles",{}):
            return matches[0]
        print("提示：任务未登记，请用 --project 或 usage-bind 指定归属。",file=sys.stderr)
        return None
    if matches != [project]:
        raise ValueError("独立任务归属不明确，请指定 --project 和 --module")
    return project


def module_name(project,task):
    roles = flow.local_module("usage").index(project).get("roles",{})
    if task.casefold().startswith(project.casefold()+"-"):
        suffix = task[len(project)+1:]
        if suffix in roles:
            return suffix
    return task


def check_assignment(project,label):
    doc = flow.local_module("usage").index(project)
    if label not in doc.get("roles",{}):
        print("提示：独立任务未列入职责表，请核对 team 分工及模块编号。",file=sys.stderr)


def preflight(d,mode):
    """Show what would be attributed before spending a model call, including MCP."""
    u = flow.local_module("usage")
    try:
        link = d/"plan-link.json"
        if link.exists():
            meta = flow.load(link)
            project,label = meta["project"],meta["stage"]
        else:
            bindings = []
            for path in u.index_path("index").parent.glob("*.json"):
                doc = flow.load(path)
                if d.name in doc["tasks"]:
                    bindings.append((doc["project"],doc["tasks"][d.name]["label"]))
            if len(bindings)!=1:
                return dict(alert="任务未唯一登记，请用 usage-bind 核对归属")
            project,label = bindings[0]
        roles = u.index(project).get("roles",{})
        role = roles.get(label)
        out = dict(project=project,module=label,role=role)
        if not role:
            out["alert"]="未登记职责，请先核对 team 分工"
        elif role=="lead" or (role=="make") != (mode=="write"):
            out["alert"]="派发模式与原分工不符"
        elif "make" not in roles.values():
            out["alert"]="当前未安排 DS 制作模块"
        return out
    except ERRORS:
        return dict(alert="无法确认分工索引")


def register(args):
    u = flow.local_module("usage")
    u.read_spec(args.project)
    with flow.write_lock():
        doc = u.index(args.project)
        roles = doc.setdefault("roles",{})
        reasons = doc.setdefault("takeovers",{})
        for kind in ("make","consult","lead"):
            for label in getattr(args,kind):
                flow.require(roles.get(label,kind)==kind,"已登记的职责不可改写")
                roles[label]=kind
        for entry in args.takeover:
            label,sep,reason = entry.partition("=")
            reason = reason.strip()
            flow.require(roles.get(label) in ("make","consult") and sep and
                         0<len(reason)<=240 and reason.isprintable(),"请给出 DS 模块编号和简短接手原因")
            flow.require(reasons.get(label,reason)==reason,"已有接手原因，不覆盖历史")
            reasons[label]=reason
        flow.require(roles,"请先登记至少一项职责")
        path = u.index_path(args.project)
        path.parent.mkdir(exist_ok=True)
        flow.save(path,flow.dumps(doc))


def compare(project,rows):
    doc = flow.local_module("usage").index(project)
    roles = doc.get("roles",{})
    reasons = doc.get("takeovers",{})
    actual,alerts = {},[]
    for row in rows:
        key = row["label"]
        item = actual.setdefault(key,dict(attempts=0,accepted=False,takeover=False,
                                         write=False,delivered=False))
        if row["state"]=="draft":
            continue
        item["attempts"]+=1
        item["write"] |= row.get("mode")=="write"
        item["takeover"] |= bool(row.get("takeover"))
        if row["state"]=="passed":
            item["accepted"]=True
            item["delivered"] |= row.get("mode")=="write" and bool(row.get("files"))
    if rows and not roles:
        alerts.append("缺少职责表，无法对照原计划")
    if roles and "make" not in roles.values():
        alerts.append("未安排 DS 制作模块，请核对 Codex 制作负担")
    executed = [r for r in rows if r["state"]!="draft"]
    if executed and all(r.get("mode")=="read" for r in executed):
        alerts.append("DS 仅收到只读任务，未承担文件制作")
    result = []
    for label in sorted(set(roles)|set(actual)):
        plan = roles.get(label,"unplanned")
        a = actual.get(label,{})
        takeover = a.get("takeover") or label in reasons
        if takeover and label not in reasons:
            alerts.append(label+" 缺少接手原因")
        if plan=="unplanned" and roles:
            alerts.append(label+" 未列入分工")
        if plan=="lead" and a:
            alerts.append(label+" 原定 Codex，已有 DS 任务")
        if plan=="consult" and a.get("write"):
            alerts.append(label+" 原定只读，实际可写")
        if plan=="make" and not a.get("delivered") and not takeover:
            alerts.append(label+" 未见验收通过的文件交付")
        if plan=="consult" and not a.get("accepted") and not takeover:
            alerts.append(label+" 未见通过的咨询")
        status = ("Codex 接手" if takeover else "文件通过" if a.get("delivered") else
                  "答复通过" if a.get("accepted") else "未通过或进行中" if a.get("attempts")
                  else "无 DS 执行记录")
        result.append(dict(label=label,plan=plan,actual=status,attempts=a.get("attempts",0),
                           reason=reasons.get(label)))
    return dict(modules=result,alerts=alerts,
                accepted_deliveries=sum(x["actual"]=="文件通过" for x in result),
                takeovers=sum(x["actual"]=="Codex 接手" for x in result))


def summary(doc):
    c = doc["codex"]["metrics"] or {}
    team = doc["collaboration"]
    lines = ["","## 协作复盘","",
             f'Codex 调用记录 {c.get("recorded_calls","未知")} 条，有效用量增量 {c.get("samples","未知")}，单次输入峰值 {c.get("peak_input") or "未知"}。存在缺口时调用数仅供参考。',
             f'DS 通过的文件模块 {team["accepted_deliveries"]}，Codex 接手 {team["takeovers"]}。未记录接手不代表 DS 独立完成。',""]
    for label,m in doc["codex"]["stages"].items():
        lines.append(f'- {label} · {m["total"] if m["samples"] else "未知"} Token，{m["samples"]} 次有效增量，缺失或告警区间 {m["warnings"]}')
    lines.extend(["","| 模块 | 原计划 | 实际记录 | 尝试 | 接手原因 |","|---|---|---|---:|---|"])
    names = dict(make="DS 制作",consult="DS 咨询",lead="Codex",unplanned="未登记")
    for row in team["modules"]:
        reason = (row["reason"] or "—").replace("|","／").replace("<","＜")
        lines.append(f'| {row["label"]} | {names[row["plan"]]} | {row["actual"]} | {row["attempts"]} | {reason} |')
    lines.append("")
    lines.extend("- "+alert for alert in team["alerts"])
    return lines


def preview(project,out):
    try:
        u = flow.local_module("usage")
        doc = u.index(project)
        if doc.get("roles") or doc["tasks"] or u.read_spec(project).get("stages"):
            report = compare(project,u.ds_report(project,False)["rows"])
            out["team"] = dict(planned=len(doc.get("roles",{})),alerts=report["alerts"][:6])
    except ERRORS:
        out["team_warning"]="请检查分工索引和任务状态"


def after(args,out):
    # The project transaction has succeeded. A metering error must not invite a retry.
    try:
        stage = getattr(args,"stage",None)
        out["tracking"]=checkpoint(args.project,stage,args.op=="finish",args.op in ("note","finish"))
    except ERRORS:
        out["tracking_warning"]="当前区间未自动登记，请检查会话、目录和区间，用 usage-bind 补录"
    if args.op!="finish":
        preview(args.project,out)
        return
    try:
        u = flow.local_module("usage")
        doc = u.report(args.project,False)
        path = flow.plain(flow.planner().folder(args.project)/f'efficiency-{out["rev"]}.md')
        warning = out.get("tracking_warning","")
        with path.open("x",encoding="utf-8") as f:
            f.write(u.markdown(doc)+"\n"+warning+"\n")
        out["efficiency"]=str(path)
        out["alerts"]=doc["collaboration"]["alerts"]
    except ERRORS:
        out["report_warning"]="结项已登记，报告生成失败，请用 usage --format md 复核"


def run(args):
    result = dict(project=args.project)
    if args.op=="track":
        result["tracking"]=checkpoint(args.project,args.stage,args.stop,require_active=args.stop)
    else:
        register(args)
        after(args,result)
        u = flow.local_module("usage")
        result["team"]=compare(args.project,u.ds_report(args.project,False)["rows"])
    return result
