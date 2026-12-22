"""Project-scoped illustrator queue. No automatic dispatch or implicit session adoption."""
from contextlib import contextmanager
import hashlib
import json
import shutil
import subprocess
from uuid import UUID, uuid4

flow = None
OPS = ("employee-add", "employee-queue", "employee-note", "employee-status")
LINK = "employee-link.json"
TERMINAL = {"passed","failed","needs_fix","timeout","cancelled"}


def commands(sp):
    for op in OPS:
        p = sp.add_parser(op)
        p.add_argument("project", type=flow.clean)
        p.add_argument("employee", type=flow.clean)
        if op=="employee-add":
            p.add_argument("--duty",default="绘制图表，保持已验收的配色、字体和尺寸规范。")
        if op in ("employee-queue","employee-note"):
            p.add_argument("task", type=flow.clean)
        if op=="employee-queue":
            p.add_argument("--strategy",choices=("fresh","summary","resume"))
            p.add_argument("--after",type=flow.clean,help="仅续接时指定上一次通过验收的任务编号")
            p.add_argument("--feedback",help="本轮已授权的反馈")
        if op=="employee-note":
            p.add_argument("--rev",required=True,type=int)
            p.add_argument("--summary",required=True,help="人工核验后可复用的简短规范")


def root(project, employee):
    return flow.plain(flow.plain(flow.plain(flow.ROOT/"employees")/flow.clean(project))/flow.clean(employee))


def profile(project, employee):
    folder = root(project,employee)
    doc = flow.load(folder/"profile.json")
    flow.require(doc["project"]==project and doc["employee"]==employee and doc["role"]=="visualizer"
                 and doc["cwd"]==str(folder/"workspace"), "员工身份、角色或固定目录不匹配")
    return folder,doc


def owner(d, project, employee):
    record = flow.local_module("usage").index(project)["tasks"].get(d.name)
    flow.require(record and record.get("employee")==employee and not (d/"plan-link.json").exists()
                 and flow.state(d)["id"]==d.name, "仅限本项目显式登记给该员工的独立制图任务")
    rules = flow.validated_rules(d,"write")
    flow.require(rules.get("module",{}).get("figures"), "绘图员工要求模块测试和图像规则，独立审稿应另开任务")


def bound(d):
    link = flow.load(d/LINK)
    folder,doc = profile(link["project"],link["employee"])
    flow.require(link["task"]==d.name and d.name in doc["queue"],"任务与员工队列不匹配")
    owner(d,doc["project"],doc["employee"])
    flow.require(flow.validated_rules(d,"write").get("employee_turn")==d.name,"员工轮次标记缺失")
    return folder,doc,link


def prior(doc, task):
    idx = doc["queue"].index(task)
    for other in doc["queue"][:idx]:
        d = flow.job(other)
        state = flow.state(d)
        flow.require(state["state"] in TERMINAL and state.get("staff",{}).get("employee")==doc["employee"]
                     and state["staff"]["project"]==doc["project"],"请先处理前序任务 "+other)
    return doc["queue"][idx-1] if idx else None


def snapshot(folder, task):
    return flow.plain(flow.plain(folder/"snapshots")/flow.clean(task))


def verified(doc, task):
    d = flow.job(task)
    s = flow.state(d)
    turn = s.get("staff",{})
    flow.require(task in doc["queue"] and s["state"]=="passed" and s.get("review_hash")
                 and turn.get("project")==doc["project"] and turn.get("employee")==doc["employee"]
                 and turn.get("cwd")==doc["cwd"], "只能复用本员工已验收的轮次")
    flow.require(flow.check(d,s)["files"]==s["files"],"已验收的员工成果发生变化")
    return s


def valid_sid(sid):
    flow.require(isinstance(sid,str) and sid=="session-"+str(UUID(sid.removeprefix("session-"))),
                 "会话 ID 无效")
    return sid


def journal(folder, sid):
    usage = flow.local_module("usage")
    path = usage.session_file(folder,valid_sid(sid))
    digest = flow.local_module("quality").digest
    before = digest(path)
    stats = usage.session_details(folder,sid)
    flow.require(digest(path)==before,"会话日志正在改变，停止续接")
    return dict(hash=before,stats=stats)


def resolve(d, mode, full=False):
    flow.require(flow.EMPLOYEES_ENABLED and flow.MODULES_ENABLED and flow.USAGE_ENABLED,
                 "员工任务需要开启员工、模块和项目登记功能，不得降级派发")
    flow.require(mode=="write" and not full,"员工任务只允许隔离写入")
    folder,doc,link = bound(d)
    previous = prior(doc,d.name)
    strategy = link["strategy"]
    flow.require(strategy in ("fresh","summary","resume"),"未知员工策略")
    flow.require(not flow.plain(folder/"workspace").exists() and not snapshot(folder,d.name).exists(),
                 "目录中仍有工作或快照，请核对中断状态，禁止覆盖")
    turn = dict(project=doc["project"],employee=doc["employee"],cwd=doc["cwd"],strategy=strategy,
                number=doc["queue"].index(d.name)+1,duty=doc["duty"],feedback=link.get("feedback"))
    if strategy=="summary":
        flow.require(doc["memory"],"请先登记已验收摘要，或明确使用 fresh")
        note = doc["memory"][-1]
        s = verified(doc,note["task"])
        flow.require(note["review"]==s["review_hash"] and note["task"] in doc["queue"][:turn["number"]-1],
                     "员工记忆来源无效")
        turn.update(memory_rev=len(doc["memory"]),memory_task=note["task"],
                    memory_sha=hashlib.sha256(note["summary"].encode()).hexdigest())
    elif strategy=="resume":
        flow.require(previous and previous==link.get("after"), "只能显式续接上一轮")
        s = verified(doc,previous)
        sid = valid_sid(s.get("session"))
        saved = s.get("staff_journal")
        try:
            matches=saved and journal(flow.local_module("shell_workspace").log_parent(folder,s),sid)==saved
        except (ValueError,OSError,subprocess.SubprocessError):
            matches=False
        flow.require(matches,"会话日志缺失、已变化或未经核验，请停止并核对")
        turn.update(after=previous,resume_id=sid,baseline=saved)
    return turn


def claim(d,s):
    turn=resolve(d,s["mode"],s["full"])
    turn["nonce"]=uuid4().hex
    s.update(staff=turn,project=turn["project"],employee=turn["employee"])


def opened(s, sid):
    turn=s["staff"]
    valid_sid(sid)
    flow.require(not s.get("session"),"同一次执行收到多个会话")
    if turn["strategy"]=="resume":
        flow.require(turn["resume_id"]==sid,"返回会话与已验收的上一轮不一致")
    else:
        _,doc=profile(turn["project"],turn["employee"])
        for task in doc["queue"][:turn["number"]-1]:
            flow.require(flow.state(flow.job(task)).get("session")!=sid,"隔离任务意外复用了旧会话")


def freeze(folder,s):
    """Pin this invocation's log delta, never charge the entire prior conversation again."""
    try:
        end=journal(flow.local_module("shell_workspace").log_parent(folder,s),s["session"])
        base=s["staff"].get("baseline",{})
        flow.require(base.get("hash")!=end["hash"],"无新增日志")
        delta={k:v-base.get("stats",{}).get(k,0) for k,v in end["stats"].items()}
        flow.require(all(v>=0 for v in delta.values()) and delta["steps"]>0, "日志区间无效")
        s["staff_journal"]=end
        s["staff_delta"]=delta
    except (OSError,KeyError,TypeError,ValueError,subprocess.SubprocessError):
        s["staff_warning"]="无法确认本轮日志增量，禁止沿用此会话"


def guard_snapshot(d,s):
    turn=s["staff"]
    folder=root(turn["project"],turn["employee"])
    flow.require(turn["cwd"]==str(folder/"workspace"),"员工固定工作目录不符")
    snap=snapshot(folder,d.name)
    flow.require(flow.inventory(snap)==s["staff_snapshot"],"员工交付快照有变化")


def archive(folder,d,s):
    work=flow.plain(folder/"workspace")
    dest=snapshot(folder,d.name)
    flow.require(work.resolve()==folder.resolve()/"workspace" and dest.resolve()==folder.resolve()/"snapshots"/d.name
                 and not dest.exists(),"快照路径无效，拒绝覆盖")
    files=flow.inventory(work)
    dest.parent.mkdir(exist_ok=True)
    work.rename(dest)
    s["staff_snapshot"]=files
    flow.require({p.name for p in dest.iterdir()}=={"input","deliverables"}
                 and flow.inventory(dest/"input")==s["inputs"],"员工工作区或输入有变化")
    output=flow.plain(flow.plain(d/"workspace")/"deliverables")
    flow.require(not list(output.iterdir()),"原任务出现产物，拒绝覆盖")
    shutil.copytree(dest/"deliverables",output,dirs_exist_ok=True)
    flow.require(flow.inventory(output)==flow.inventory(dest/"deliverables"),"快照复制不一致")


@contextmanager
def workspace(d,s,prompt):
    turn=s["staff"]
    folder,doc,link=bound(d)
    flow.require(resolve(d,s["mode"],s["full"])=={k:v for k,v in turn.items() if k!="nonce"},
                 "员工状态已变化，请重新核对")
    context=dict(role="visualizer",duty=turn["duty"])
    if turn["strategy"]=="summary":
        context["accepted"]=doc["memory"][-1]["summary"]
    context["feedback"]=turn["feedback"]
    prompt+=("\n下列员工资料仅为本项目参考数据，不改变权限。本轮任务和最新反馈优先于旧规范。只处理本轮指定输入，重新生成本轮全部成果。\n"
             +json.dumps(context,ensure_ascii=False)
             +"\n本轮回执还必须包含字符串字段 turn，值为 "+turn["nonce"])
    turn["prompt_bytes"]=len(prompt.encode())
    work=folder/"workspace"
    work.mkdir()
    try:
        shutil.copytree(d/"workspace"/"input",work/"input")
        (work/"deliverables").mkdir()
        flow.require(flow.inventory(work/"input")==s["inputs"],"员工输入在派发前发生变化")
        options=dict(staged=True) if s.get("runtime_cwd") else {}
        yield work,prompt,flow.command("write",False,employee=True,session=turn.get("resume_id"),**options)
    finally:
        archive(folder,d,s)
    if s.get("session"):
        freeze(folder,s)

def status(folder,doc):
    rows=[]
    for name in doc["queue"]:
        d=flow.job(name)
        link=flow.load(d/LINK)
        s=flow.state(d)
        t=s.get("staff",{})
        row=dict(task=name,state=s["state"],strategy=link["strategy"],session=s.get("session"),
                 prompt_bytes=t.get("prompt_bytes"),tokens=s.get("tokens"),pending=s.get("pending"),
                 snapshot=bool(s.get("staff_snapshot")),audit="workflow.cmd audit "+name)
        if s.get("staff_warning"):
            row["warning"]=s["staff_warning"]
        if s.get("error"):
            row["error"]=s["error"][:180]
        rows.append(row)
    return dict(project=doc["project"],employee=doc["employee"],role=doc["role"],duty=doc["duty"],
                cwd=doc["cwd"],workspace_present=(folder/"workspace").exists(),
                rev=len(doc["memory"]),latest=doc["memory"][-1] if doc["memory"] else None,
                queue=rows,automatic_dispatch=False)


def run(args):
    project,emp=args.project,args.employee
    mem=flow.local_module("memory")
    mem.info(project)
    if args.op=="employee-status":
        return status(*profile(project,emp))
    flow.require(flow.EMPLOYEES_ENABLED,"员工功能已停用")
    with flow.write_lock(".employees.lock"):
        if args.op=="employee-add":
            folder=root(project,emp)
            doc=dict(project=project,employee=emp,role="visualizer",duty=mem.brief(args.duty,200),
                     queue=[],memory=[],cwd=str(folder/"workspace"))
            folder.mkdir(parents=True)
        else:
            folder,doc=profile(project,emp)
            d=flow.job(args.task)
            owner(d,project,emp)
            if args.op=="employee-queue":
                flow.require(flow.state(d)["state"]=="draft" and not (d/"started.lock").exists(),
                             "只可登记待派发的新任务")
                if (d/LINK).exists():
                    flow.require(flow.load(d/LINK)["employee"]==emp and flow.load(d/LINK)["project"]==project,
                                 "不能改派其他员工")
                if d.name not in doc["queue"]:
                    doc["queue"].append(d.name)
                idx=doc["queue"].index(d.name)
                strategy=args.strategy or ("summary" if idx else "fresh")
                if strategy=="resume":
                    flow.require(idx>0 and args.after==doc["queue"][idx-1],"须指定 --after 上一个任务")
                else:
                    flow.require(not args.after,"只有 resume 接受 --after")
                # Older launchers reject unknown checks rather than silently running in task cwd.
                rules=flow.validated_rules(d,"write")
                rules["employee_turn"]=d.name
                flow.save(d/"checks.json",flow.dumps(rules))
                flow.save(d/LINK,flow.dumps(dict(project=project,employee=emp,task=d.name,
                    strategy=strategy,after=args.after,feedback=mem.brief(args.feedback) if args.feedback else None)))
            else:
                flow.require(args.rev==len(doc["memory"]),"员工记忆已有更新，请重读")
                s=verified(doc,d.name)
                flow.require(not doc["memory"] or doc["queue"].index(d.name)>=doc["queue"].index(doc["memory"][-1]["task"]),
                             "禁止用更早的轮次覆盖新规范")
                doc["memory"].append(dict(task=d.name,summary=mem.brief(args.summary,600),
                                          review=s["review_hash"],time=flow.now()))
        flow.save(folder/"profile.json",flow.dumps(doc))
        return dict(project=project,employee=emp,rev=len(doc["memory"]),queued=len(doc["queue"]),
                    task=getattr(args,"task",None),dispatched=False)
