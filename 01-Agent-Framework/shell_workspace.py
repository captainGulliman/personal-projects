"""Use a fresh, ordinary user-owned workspace when the Windows ACL runner needs one."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import hashlib
from pathlib import Path
import shutil

flow = None


def access_error(path):
    # Open a handle only. Never write a security descriptor or change an owner.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    op = kernel.CreateFileW
    op.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                   wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    op.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    # WRITE_DAC | WRITE_OWNER, shared, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS
    handle = op(str(path), 0xC0000, 7, None, 3, 0x02000000, None)
    if handle == wintypes.HANDLE(-1).value:
        return ctypes.get_last_error()
    kernel.CloseHandle(handle)
    return 0


def slot(logical):
    local = flow.plain(flow.LOCAL_DATA)
    flow.require(local.is_absolute() and local.is_dir() and local.resolve()==local,
                 "用户目录无效或已重定向，请核对启动环境")
    key = hashlib.sha256(str(logical.resolve()).casefold().encode("utf8")).hexdigest()
    base = flow.plain(local/"ExperimentDS")
    folder = flow.plain(base/key)
    path = flow.plain(folder/"workspace")
    flow.require(path.resolve()==path and path.is_relative_to(local) and not path.is_relative_to(flow.TASKS),
                 "运行目录存在链接或越界")
    return path


def select(d, mode, full=False):
    if mode!="write" or full:
        return None
    logical = d/"workspace"
    prior = None
    if (d/"employee-link.json").is_file():
        folder,doc,link = flow.local_module("employees").bound(d)
        logical = folder/"workspace"
        if link["strategy"]=="resume":
            last = flow.state(flow.job(link["after"]))
            prior = Path(last.get("runtime_cwd") or last["staff"]["cwd"])
    target = logical
    if flow.SHELL_STAGE and (prior is not None or access_error(d/"workspace")):
        if prior != logical:
            target = slot(logical)
    flow.require(prior is None or prior==target,"续接路径已变化，停止派发。核对原环境或显式改用摘要。")
    if target==logical:
        return None
    flow.require(not target.exists(), "运行目录仍有现场，请先核对原进程和交付，禁止覆盖")
    target.parent.mkdir(parents=True, exist_ok=True)
    sample = target.parent/("probe-"+flow.uuid.uuid4().hex)
    sample.mkdir()
    try:
        flow.require(access_error(sample)==0,"新目录不满足 Harness 隔离要求，未启动模型")
    finally:
        flow.plain(sample).rmdir()
    return str(target)


def log_parent(folder, state):
    """The saved cwd is only used as a key to match DSH log headers, never as a write target."""
    if not state.get("runtime_cwd"):
        return folder
    path = Path(state["runtime_cwd"])
    key = hashlib.sha256(str((folder/"workspace").resolve()).casefold().encode("utf8")).hexdigest()
    flow.require(path.is_absolute() and path.name=="workspace" and path.parent.name==key
                 and path.parent.parent.name=="ExperimentDS","运行目录与日志归属不符")
    return path.parent


@contextmanager
def stage(logical, state):
    if not state.get("runtime_cwd"):
        yield logical
        return
    work = slot(logical)
    flow.require(work==Path(state["runtime_cwd"]) and not work.exists(),"运行目录冲突")
    source = flow.plain(logical/"input")
    dest = flow.plain(logical/"deliverables")
    flow.require(flow.inventory(source)==state["inputs"] and not list(dest.iterdir()),"派发前原件变化")
    work.mkdir()
    flow.require(not access_error(work),"运行目录权限不足，停止执行")
    shutil.copytree(source,work/"input")
    (work/"deliverables").mkdir()
    flow.require(flow.inventory(work/"input")==state["inputs"],"工作副本输入不符")
    yield work
    # On any exception or untrusted changes, leave the isolated copy for inspection.
    flow.require(work==slot(logical) and {p.name for p in work.iterdir()}=={"input","deliverables"},
                 "运行目录结构改变，现场已保留")
    flow.require(flow.inventory(work/"input")==state["inputs"]==flow.inventory(source),
                 "工作副本或原始输入变化，现场已保留")
    files = flow.inventory(work/"deliverables")
    flow.require(not list(flow.plain(dest).iterdir()),"交付目录不再为空，拒绝覆盖")
    for name in files:
        output = dest/name
        output.parent.mkdir(parents=True,exist_ok=True)
        with flow.plain(work/"deliverables"/name).open("rb") as src, output.open("xb") as out:
            shutil.copyfileobj(src,out)
    flow.require(flow.inventory(dest)==files,"交付副本哈希不一致，现场已保留")
    # Remove only an exact, validated copy of files already held in the task directory.
    expected = {f"input/{k}":v for k,v in state["inputs"].items()}
    expected.update({f"deliverables/{k}":v for k,v in files.items()})
    flow.require(work==slot(logical) and work.resolve()==work and flow.inventory(work)==expected,
                 "副本已变化，保留运行目录")
    for name in expected:
        flow.plain(work/name).unlink()
    for child in sorted(work.rglob("*"), key=lambda p:len(p.parts),reverse=True):
        flow.require(child.resolve().is_relative_to(work),"清理路径越界")
        flow.plain(child).rmdir()
    work.rmdir()
