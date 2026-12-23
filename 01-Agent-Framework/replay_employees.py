"""Compare three offline handoff policies with the same two datasets and reviewer.
DS counters are invented test inputs solely for validating turn accounting.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_employees import EmployeeTests
import main as flow


def replay(export=None):
    reference=None
    runs=[]
    for strategy in ("fresh","summary","resume"):
        test=EmployeeTests()
        test.setUp()
        try:
            stats=test.replay(strategy)
            pictures=[(test.dir/"snapshots"/name/"deliverables"/"plot.png").read_bytes()
                      for name in ("one","two","three")]
            if reference is None:
                reference=pictures
            flow.require(reference==pictures,"不同交接方式输出图像不一致")
            # Sum of prompts supplied to the simulated session up to each turn, no model outputs.
            lengths=[row["prompt_bytes"] for row in stats["turns"]]
            stats["session_prompt_history_bytes"]=[
                sum(lengths[:i+1]) if strategy=="resume" else n for i,n in enumerate(lengths)]
            stats["fixture_ms"]=sum(row["fixture_ms"] for row in stats["turns"])
            stats["codex_takeovers"]=flow.local_module("quality").module_report("demo")["codex_takeovers"]
            runs.append(stats)
        finally:
            test.tearDown()
    if export:
        folder=flow.plain(flow.plain(flow.plain(flow.ROOT/"deliveries")/"v32")/"D")/flow.clean(export)
        folder.mkdir(parents=True)
        for filename,data in zip(("first.png","revised.png","second.png"),reference):
            with (folder/filename).open("xb") as f:
                f.write(data)
    return dict(version=flow.VERSION,simulated=True,identical_across_strategies=True,
                sample_hashes=[hashlib.sha256(data).hexdigest() for data in reference],
                note="模拟计数器只测试增量去重。时间含临时执行器和本地核验，不代表 DS 耗时。"
                     "历史字节仅含测试提示文本。介入次数按脚本固定，不能推断实际额度或人力。",
                real_ds_tokens=None,real_codex_tokens=None,quota=None,runs=runs)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--export",help="可选，导出至 deliveries/v32/D 下不存在的子目录")
    print(flow.dumps(replay(parser.parse_args().export)))
