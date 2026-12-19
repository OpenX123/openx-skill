"""检查任务 JSON 里的依赖和验收覆盖，按可执行批次输出。"""
import json
from pathlib import Path
import sys
from graphlib import TopologicalSorter, CycleError


def batches(data):
    graph, covered = {}, set()
    for item in data["tasks"]:
        name = item["id"]
        if not isinstance(name, str) or not name.strip() or name in graph:
            raise ValueError(f"任务编号为空或重复 {name}")
        if not isinstance(item["depends"], list) or not isinstance(item["covers"], list) or not item["covers"]:
            raise ValueError(f"{name} 的依赖或验收编号格式错误")
        graph[name] = item["depends"]
        covered.update(item["covers"])
    required = set(data["acceptance"])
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
        for index, names in enumerate(batches(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))), 1):
            print(f"第 {index} 批", *names)
    except (KeyError, ValueError, OSError, TypeError, IndexError) as exc:
        raise SystemExit(f"任务检查失败 {exc}")
