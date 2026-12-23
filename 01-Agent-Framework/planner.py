"""Local plans for the existing task runner. No network, model or script execution."""
from pathlib import Path

flow = None  # Injected by main.planner() so CLI, MCP and tests share the runner.


def expect(value, message):
    if not value:
        raise ValueError(message)


def text_field(obj, field):
    value = obj.get(field)
    expect(isinstance(value, str) and value.strip(), f"缺少有效的 {field}")
    return value.strip()


def validate(spec):
    expect(isinstance(spec, dict), "工作流必须为 JSON 对象")
    for field in ("title", "version", "accept"):
        text_field(spec, field)
    stages = spec.get("stages")
    expect(isinstance(stages, list) and stages, "工作流缺少阶段")
    seen = set()
    for step in stages:
        expect(isinstance(step, dict), "阶段必须为对象")
        key = flow.clean(step.get("id"))
        expect(key == key.lower() and key not in seen, "阶段编号须小写且不重复")
        flow.clean(step.get("role"))
        expect(step.get("mode") in ("read", "write"), "阶段只支持 read 或 write")
        for field in ("title", "output", "check"):
            text_field(step, field)
        deps = step.get("needs")
        expect(isinstance(deps, list) and all(isinstance(k, str) and k in seen for k in deps)
               and len(set(deps)) == len(deps), f"{key} 的依赖须为此前已定义的阶段且不能重复")
        seen.add(key)
    return spec


def template(name):
    folder = flow.plain(flow.plain(flow.ROOT/"workflows")/flow.clean(name))
    spec = validate(flow.load(folder/"workflow.json"))
    for step in spec["stages"]:
        role_path = flow.plain(flow.ROOT/"agents")/(step["role"]+".md")
        step["instructions"] = flow.read(role_path).strip()
        text_field(step, "instructions")
    return spec


def folder(project):
    return flow.plain(flow.plain(flow.ROOT/"plans")/flow.clean(project))


def snapshot(project):
    spec = validate(flow.load(folder(project)/"plan.json"))
    expect(spec["project"] == project, "项目编号与计划不一致")
    return spec


def create_plan(project, name, goal):
    expect(name.lower() != "local", "local 保留给无阶段的本地项目")
    spec = template(name)
    expect(goal.strip(), "请填写本次目标")
    spec.update(project=project, workflow=name, goal=goal.strip(), created=flow.now(), framework=flow.VERSION)
    dest = folder(project)
    local = dest/"local.json"
    if not dest.exists():
        expect(not (flow.plain(flow.ROOT/"deliveries")/project).exists(), "交付编号已占用，请换一个编号")
    if dest.exists():
        expect(local.is_file() and not (dest/"plan.json").exists(), "项目计划已经存在，使用 next 查看")
        previous = flow.load(local)
        expect(previous["project"] == project and previous["goal"] == goal.strip(), "已有本地项目，请使用原编号与目标或另建项目")
    lines = [f'# {spec["title"]} · {project}', "", goal.strip(), "",
             f'流程 {name} / {spec["version"]} · 仅做本地规划，未派发', "", "## 执行安排", ""]
    for step in spec["stages"]:
        key = step["id"]
        task = flow.job(f"{project}-{key}")
        expect(not task.exists(), "任务编号冲突 "+task.name)
        deps = "、".join(step["needs"]) or "无"
        lines.extend([f'### {key} · {step["title"]}', "",
                      f'- 角色 {step["role"]}，模式 {step["mode"]}，依赖 {deps}',
                      f'- 交付 {step["output"]}', f'- 复核 {step["check"]}', ""])
    lines.extend(["## Codex 最终验收", "", spec["accept"], "",
                  "整合、优化并复验成品。子任务全部通过后仍须独立定稿。",
                  "本文件为创建时的计划，执行进度请用 workflow.cmd next "+project+" 查看。"])
    dest.mkdir(parents=True, exist_ok=local.is_file())
    (dest/"attempts").mkdir()
    flow.save(dest/"PLAN.md", "\n".join(lines)+"\n")
    flow.save(dest/"plan.json", flow.dumps(spec))
    return progress(project)


def ledger(project, key):
    return flow.plain(folder(project)/"attempts")/(flow.clean(key)+".json")


def history(project, key):
    p = ledger(project, key)
    if not p.exists():
        return []
    ids = flow.load(p)
    expect(isinstance(ids, list) and ids and all(flow.clean(i) for i in ids), "任务记录无效")
    return ids


def progress(project):
    spec = snapshot(project)
    rows = {}
    tokens = 0
    for step in spec["stages"]:
        key = step["id"]
        attempts = history(project, key)
        missing = [k for k in step["needs"] if rows[k]["state"] != "passed"]
        row = dict(stage=key, mode=step["mode"], waiting_for=missing,
                   attempts=attempts, state="blocked" if missing else "ready")
        if attempts:
            for attempt in attempts:
                d = flow.job(attempt)
                link = flow.load(d/"plan-link.json")
                expect(link.get("project") == project and link.get("stage") == key,
                       "阶段与任务关联不一致，请检查 "+attempt)
                s = flow.state(d)
                tokens += s.get("tokens", 0)
            row["state"] = s["state"]
            if s["state"] == "passed":
                try:
                    expect((d/"review.md").is_file(), "缺少验收记录")
                    expect(flow.check(d, s)["files"] == s["files"], "已验收文件发生变化")
                    if s.get("reply_sha256"):
                        expect(flow.reply_digest(d) == s["reply_sha256"], "已验收答复发生变化")
                except (OSError, ValueError, KeyError) as exc:
                    row.update(state="changed", error=str(exc))
            if missing:
                row["state"] = "blocked"
        rows[key] = row
    return dict(project=project, plan=str(folder(project)/"PLAN.md"),
                stages=list(rows.values()), tokens_reported=tokens,
                ready=[key for key, r in rows.items() if r["state"] == "ready"],
                all_stages_passed=all(r["state"] == "passed" for r in rows.values()),
                final_review_recorded=(flow.ROOT/"deliveries"/project/"FINAL_REVIEW.md").is_file())


def stage_info(project, key):
    flow.clean(key)
    spec = snapshot(project)
    stage = next((s for s in spec["stages"] if s["id"] == key), None)
    expect(stage, f"计划中没有阶段 {key}")
    row = next(r for r in progress(project)["stages"] if r["stage"] == key)
    expect(not row["waiting_for"], "上游尚未通过验收 "+", ".join(row["waiting_for"]))
    return stage, row


def prepare(args):
    project, key = args.project, args.stage
    stage, row = stage_info(project, key)
    expect(row["state"] == "ready", "阶段已经准备，不能重复创建")
    brief = flow.read(args.brief).strip()
    expect(brief, "任务书为空")
    checks = flow.local_module("quality").strict(flow.read(args.checks)) if args.checks else None
    if args.checks:
        flow.validate_rules(checks, stage["mode"])
    names = set()
    for src in args.input:
        p = flow.plain(Path(src))
        expect(p.is_file() and p.name.casefold() not in names, "材料不存在或重名")
        names.add(p.name.casefold())
    prompt = "\n\n".join([text_field(stage, "instructions"), "# 本次任务", brief,
                          "## 阶段交付\n"+stage["output"], "## 验收要求\n"+stage["check"]])
    task = project+"-"+key
    flow.create(task, prompt, args.input, checks)
    d = flow.job(task)
    binding = dict(project=project, stage=key)
    if getattr(args,"employee",None):
        binding["employee"] = flow.clean(args.employee)
    flow.save(d/"plan-link.json", flow.dumps(binding))
    flow.save(ledger(project, key), flow.dumps([task]))
    flow.preflight(d, stage["mode"])
    return dict(task=task, mode=stage["mode"], submitted=False, brief=str(d/"task.md"))


def check_submission(d, mode):
    link = flow.load(d/"plan-link.json")
    step, row = stage_info(link["project"], link["stage"])
    expect(step["mode"] == mode, "派发模式与项目计划不符")
    expect(row["attempts"] and row["attempts"][-1] == d.name, "仅能使用该阶段当前的任务编号")


def replace_attempt(old, new):
    link = flow.load(old/"plan-link.json")
    project, key = link["project"], link["stage"]
    ids = history(project, key)
    expect(ids and ids[-1] == old.name, "已有关联的返工任务")
    flow.save(new/"plan-link.json", flow.dumps(link))
    flow.save(ledger(project, key), flow.dumps(ids+[new.name]))


def available():
    library = flow.plain(flow.ROOT/"workflows")
    return [dict(flow=d.name, title=template(d.name)["title"])
            for d in sorted(library.iterdir()) if d.is_dir() and (d/"workflow.json").is_file()]


def run(args):
    if args.op == "flows":
        return available()
    if args.op == "plan":
        return create_plan(args.project, args.flow, args.goal)
    if args.op == "prepare":
        return prepare(args)
    return progress(args.project)
