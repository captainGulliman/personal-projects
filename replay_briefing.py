"""Reproduce V3.2-B offline checks, or compare pre-bound matched Codex intervals."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main as flow
import briefing

briefing.flow = flow


def wire(obj, compact=True):
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if compact else flow.dumps(obj)
    return len((text+"\r\n").encode("utf8"))


def replay_log(folder, scenario):
    """Baseline reads the last 20 lines every tick. Same tick schedule in watch."""
    log = folder/(scenario+".log")
    pending = []
    for tick in range(12):
        rows = [f"epoch {tick+1} batch {j+1} loss=0.10 accuracy=0.94\n" for j in range(1000)]
        if scenario == "middle" and tick == 5:
            rows[500] = "RuntimeError: invalid batch 501\n"
        if tick == 11 and scenario != "interrupted":
            rows.append("WORKFLOW_EXIT demo " + ("7\n" if scenario == "exit7" else "0\n"))
        pending.append("".join(rows).encode("utf8"))
    tails = [b"".join(data.splitlines(keepends=True)[-20:]) for data in pending]
    clock = [0]

    def advance(_=0):
        with log.open("ab") as f:
            f.write(pending[clock[0]])
        clock[0] += 1

    advance()
    args = SimpleNamespace(project="sample",log=log.name,run="demo",task=None,timeout=11)
    with patch.object(briefing.time,"sleep",advance), patch.object(briefing.time,"monotonic",lambda:clock[0]):
        result = briefing.watch(args)
    expected = dict(normal="completed", middle="error_signal", exit7="failed", interrupted="timeout")
    flow.require(result["event"] == expected[scenario], "unexpected replay event")
    if scenario == "middle":
        flow.require(result["signals"][0][0] == 5501 and not any(b"RuntimeError" in t for t in tails),
                     "middle error not isolated")
    # The producer can continue after an early alert. Verify the complete evidence.
    while clock[0] < len(pending):
        advance()
    flow.require(log.read_bytes() == b"".join(pending), "evidence changed")
    return dict(before_calls=len(tails), before_bytes=sum(map(len,tails)), after_calls=1,
                after_bytes=wire(result), local_checks=result["local_checks"], event=result["event"],
                signal_lines=[v[0] for v in result["signals"]])


def replay():
    source = flow.ROOT
    with tempfile.TemporaryDirectory(dir=source) as tmp, patch.object(flow, "ROOT", Path(tmp)):
        for name in ("memory.py","briefing.py","planner.py"):
            shutil.copyfile(source/name,flow.ROOT/name)
        mem = flow.local_module("memory")
        mem.run(SimpleNamespace(op="start",project="sample",goal="复核训练结果与指标"))
        folder = flow.ROOT/"deliveries"/"sample"
        folder.mkdir(parents=True)
        logs = {k: replay_log(folder,k) for k in ("normal","middle","exit7","interrupted")}
        data = folder/"results.csv"
        data.write_bytes(b"epoch,loss\n" + b"".join(f"{i},0.10\n".encode() for i in range(5000)))
        args = SimpleNamespace(project="sample",path=data.name,task=None,lines=None,find=None,column=1)
        initial = data.read_bytes()
        first = briefing.peek(args)
        repeat = briefing.peek(args)
        data.write_bytes(initial.replace(b"\n2500,0.10\n",b"\n2500,0.11\n"))
        diff = briefing.peek(args)
        flow.require(repeat["state"]=="unchanged" and diff["changes"][0]["new_start"]==2502, "bad diff")
        reads = dict(before_bytes=2*len(initial)+data.stat().st_size,
                     after_bytes=sum(wire(x) for x in (first,repeat,diff)), calls_each=3,
                     first=wire(first), unchanged=wire(repeat), changed=wire(diff))
        checkpoint = folder/"model.bin"
        checkpoint.write_bytes(b"fixture-v1")
        note = mem.run(SimpleNamespace(op="note",project="sample",rev=0,summary="第 12 轮已结束",
            next="复核第 2502 行",interface="epoch,loss",constraints="保留原始记录",accepted="fixture-v1",
            unresolved="检查 loss 变化",checkpoint=[checkpoint.name],artifact=[data.name],source=[],
            decision=None,issue=None))
        context = mem.context("sample")
        flow.require(not context["resume"]["issues"], "fresh packet failed")
        args.lines="2501:2503"
        detail = briefing.peek(args)
        resume = dict(note_bytes=wire(note,False), context_bytes=wire(context,False), evidence_bytes=wire(detail))
        resume["handoff_and_reload_bytes"] = sum(resume.values())
        resume["continue_evidence_bytes"] = wire(detail)
        checkpoint.write_bytes(b"fixture-v2")
        data.write_bytes(initial)
        resume["detected"] = mem.context("sample")["resume"]["issues"]
        flow.require(set(resume["detected"])=={"artifact_changed","checkpoint_changed"}, "missed change")
        return dict(version=flow.VERSION, simulated=True, logs=logs, reads=reads, resume=resume,
                    codex_tokens=None, quota=None)


def compare(project):
    """Three explicit, non-overlapping A labels. No selection based on arbitrary conversations."""
    flow.require(flow.USAGE_ENABLED, "需先启用 A 的用量统计")
    usage=flow.local_module("usage")
    usage.read_spec(project)
    labels=("continue","handoff","reload")
    spans=[x for x in usage.index(project)["sessions"] if x["label"] in labels]
    flow.require(set(labels)=={x["label"] for x in spans}, "需分别绑定 continue、handoff、reload 区间")
    saved = [x for x in spans if x["label"]=="handoff"]
    loaded = [x for x in spans if x["label"]=="reload"]
    flow.require({x["session"] for x in saved}.isdisjoint(x["session"] for x in loaded)
                 and max(usage.instant(x["until"]) for x in saved)
                 <= min(usage.instant(x["start"]) for x in loaded), "交接应早于另一个会话中的恢复")
    doc=usage.codex_report(spans)
    stages={k:Counter() for k in labels}
    for part in doc["ranges"]:
        flow.require(not part["warnings"] and part["metrics"].get("samples"), "区间缺测或有警告，无法比较")
        stages[part["label"]].update(part["metrics"])
    combined=stages["handoff"].copy()
    combined.update(stages["reload"])
    return dict(project=project, metrics=stages, including_reload=combined,
                token_difference=combined["total"]-stages["continue"]["total"], quota=None,
                scope="需另核对相同起点、目标和验收结果。差值为交接加恢复减原会话继续。")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--compare-project")
    args=parser.parse_args()
    try:
        print(flow.dumps(compare(args.compare_project) if args.compare_project else replay()))
    except (ValueError,OSError) as exc:
        sys.exit(str(exc))
