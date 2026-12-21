"""检查任务 JSON 里的依赖和验收覆盖，按可执行批次输出。"""
import json
from pathlib import Path
import sys
import re
from graphlib import TopologicalSorter, CycleError


def ids(values):
    if (not isinstance(values, list) or any(not isinstance(s, str) or not s.strip()
                                            or s != s.strip() for s in values)
            or len(set(values)) != len(values)):
        raise ValueError("编号格式不正确或重复")
    return values


def load(path):
    graph_path = path / "tasks.json" if path.is_dir() else path
    data = json.loads(graph_path.read_text("utf-8-sig"))
    if not path.is_dir():
        return data
    pages = {p.stem: p for p in path.glob("*.md") if p.name != "README.md"}
    if set(pages) != {t["id"] for t in data["tasks"]}:
        raise ValueError("任务文件和图中的编号不一致")
    for task in data["tasks"]:
        page = pages[task["id"]]
        if page.is_symlink() or not page.resolve().is_relative_to(path.resolve()):
            raise ValueError("任务页不能引用外部文件")
        text = page.read_text("utf-8-sig")
        matches = re.findall(r"^```json\n([^\n]+)\n```$", text, re.M)
        if (not text.startswith(f"# {task['id']} · ") or len(matches) != 1
                or json.loads(matches[0]) != task):
            raise ValueError(f"{page.name} 标题或元数据与图不一致")
    return data


def batches(data):
    graph, covered = {}, set()
    for item in data["tasks"]:
        name = item["id"]
        if not isinstance(name, str) or not name.strip() or name.strip() != name or name in graph:
            raise ValueError(f"任务编号为空或重复 {name}")
        if not isinstance(item["depends"], list) or not isinstance(item["covers"], list) or not item["covers"]:
            raise ValueError(f"{name} 的依赖或验收编号格式错误")
        graph[name] = ids(item["depends"])
        covered.update(ids(item["covers"]))
    status = {t["id"]: t.get("status", "pending") for t in data["tasks"]}
    for name, state in status.items():
        if state not in ("pending", "in_progress", "blocked", "done"):
            raise ValueError(f"{name} 未识别的任务状态")
        if state in ("in_progress", "done"):
            unmet = [p for p in graph[name] if p in status and status[p] != "done"]
            if unmet:
                raise ValueError(f"{name} 前置未完成 {unmet}")
    required = set(ids(data["acceptance"]))
    if not graph or not required or required != covered:
        raise ValueError(f"验收遗漏 {sorted(required-covered)}，未知项 {sorted(covered-required)}")
    missing = {d for deps in graph.values() for d in deps} - graph.keys()
    if missing:
        raise ValueError(f"缺少前置任务 {sorted(missing)}")
    sorter = TopologicalSorter(graph)
    try:
        sorter.prepare()
    except CycleError as exc:
        raise ValueError(f"循环依赖 {exc.args[1]}") from exc
    while sorter.is_active():
        ready = sorted(sorter.get_ready())
        yield ready
        sorter.done(*ready)


if __name__ == "__main__":
    try:
        for index, names in enumerate(batches(load(Path(sys.argv[1]))), 1):
            print(f"第 {index} 批", *names)
    except (KeyError, ValueError, OSError, TypeError, IndexError) as exc:
        raise SystemExit(f"任务检查失败 {exc}")
