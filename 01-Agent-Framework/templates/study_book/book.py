"""Study Book 1.0.0. Build a portable course using only Python's standard library."""
import argparse
import base64
import html
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parent
READER = ROOT / "reader"
VERSION = "1.0.0"


def read(path):
    return path.read_text(encoding="utf-8-sig")


def encode(value):
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


def data_url(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def build(folder, target):
    folder = folder.resolve()
    config = json.loads(read(folder / "course.json"))
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", config["id"]):
        raise ValueError("课程 id 使用小写英文字母开头的英文编号")
    if target.suffix.lower() != ".html" or target.resolve().is_relative_to(ROOT):
        raise ValueError("输出应为模板目录之外的 .html 文件")
    config.setdefault("aliases", [])
    config.setdefault("subtitle", "考前精讲与速记")
    config.setdefault("pageLabel", "PDF")
    if any(not isinstance(v, str) for v in config["aliases"]):
        raise ValueError("aliases 每组使用一个字符串")
    pages, images, ids, groups = [], {}, set(), set()
    for file in sorted((folder / "chapters").glob("*.md")):
        volume, order, chapter = file.stem.split("-")
        group = volume + "-" + chapter
        if not re.fullmatch(r"[1-9]\d*-\d{2,}-[a-zA-Z0-9_]+", file.stem) or group in groups:
            raise ValueError(f"{file.name} 文件名或章节编号冲突")
        if group not in config["groups"] or volume not in config["volumes"]:
            raise ValueError(f"{file.name} 未在 course.json 登记")
        groups.add(group)
        blocks = re.split("(?m)^## ", read(file))
        if blocks[0].strip() or len(blocks) < 2:
            raise ValueError(f"{file.name} 必须以 ## 页块开始")
        for block in blocks[1:]:
            head, _, body = block.partition("\n")
            key, number, title, source = map(str.strip, head.split("|", 3))
            uid = volume + "-" + key
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or uid in ids:
                raise ValueError(f"无效或重复页号 {uid}")
            if not body.strip() or not title or int(number) < 1:
                raise ValueError(f"空标题、空正文或错误页码 {uid}")
            ids.add(uid)
            pages.append(dict(id=uid, v=volume, g=group, i=int(number), t=title,
                              s=source, b=body.strip(), practice=key.startswith("ex-")))
            for line in body.splitlines():
                line = line.strip()
                if line.startswith("$$") and not line[2:].endswith("$$"):
                    raise ValueError(f"{uid} 独立公式应在同一行闭合")
                if not line.startswith("!["):
                    continue
                match = re.fullmatch(r"!\[.*?\]\(assets/([\w.-]+\.(jpg|jpeg|png|webp))\)", line, re.ASCII)
                if not match:
                    raise ValueError(f"{uid} 图片路径格式错误")
                name, ext = match.groups()
                path = (folder / "assets" / name).resolve()
                if not path.is_relative_to(folder) or not path.is_file():
                    raise ValueError(f"{uid} 缺图 {name}")
                if name not in images:
                    images[name] = data_url(path, "image/" + ("jpeg" if ext == "jpg" else ext))
    if not pages or groups != set(config["groups"]) or set(config["volumes"]) != {p["v"] for p in pages}:
        raise ValueError("课程配置和实际章节不一致")
    config.setdefault("shortcuts", [p["id"] for p in pages[:5]])
    refs = set(config["shortcuts"])
    for p in pages:
        refs.update(p["v"] + "-" + k for k in re.findall(r"\[([a-zA-Z0-9_-]+)／", p["b"]))
    if refs - ids:
        raise ValueError(f"找不到跳转目标 {sorted(refs - ids)}")
    assets = READER / "assets"
    css = re.sub(r"url\(fonts/([^)]*\.woff2)\)[^}]+",
                 lambda m: "url(" + data_url(assets / m[1], "font/woff2") + ') format("woff2")',
                 read(assets / "katex.min.css"))
    sizes = folder / "sizes.json"
    script = read(READER / "app.js").replace("@@SIZES@@", encode(json.loads(read(sizes)) if sizes.exists() else {}))
    parts = {"@@TITLE@@": html.escape(config["name"] + " · " + config["subtitle"]),
             "/*MATH*/": css, "/*STYLE*/": read(READER / "reader.css"),
             "/*LIB*/": read(assets / "katex.min.js"),
             "/*APP*/": script.replace("@@COURSE@@", encode(config)),
             "@@BOOK@@": encode(pages), "@@MEDIA@@": encode(images)}
    result = re.sub("|".join(map(re.escape, parts)), lambda m: parts[m[0]], read(READER / "layout.html"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(result, encoding="utf8")
    return len(pages), len(images)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init").add_argument("folder", type=Path)
    make = sub.add_parser("build")
    make.add_argument("folder", type=Path)
    make.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "init":
        shutil.copytree(ROOT / "example", args.folder)
        (args.folder / "assets").mkdir(exist_ok=True)
    else:
        print("页块、配图", build(args.folder, args.output))

