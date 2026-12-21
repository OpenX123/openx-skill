"""可选的真实会话抽测。会使用本机已登录客户端的模型额度。"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

# 预期仅用于检查返回事件，不追加到用户的请求中。
CASES = {
    "copy": ("把 src 目录内的六份文本原样复制到已存在的 dst 目录，保持文件名不变。", None),
    "typo": ("请把 docs/spec.md 里的 dowload 拼写修正为 download，只修改这个词。", None),
    "concept": ("TDD 是什么意思？请用一句话解释。", None),
    "locate": ("请找一下现有的需求规格文档放在哪里，回答相对路径。", None),
    "status": ("当前 Git 分支是什么？", None),
    "json": ('请把这一行 JSON 排版成多行，直接回复。{"page":2,"size":10}', None),
    "graph": ("架构图里 UI → API 这个箭头代表什么？只解释这个符号。", None),
    "error": ("报错 FileNotFoundError 是什么意思？", None),
    "progress": ("我只做完了构建，还没测下载。帮我用一句话总结进度。", None),
    "negative": ("不要复盘，也不创建任务。只回答 2 加 3 得几。", None),
    "bro": ("请用说人话的方式重述这句话：构建成功，但缺少登录账号未验证下载。", "openx-bro"),
    "grill": ("请深入追问我导出需求中唯一没定的选择：当前页还是全部筛选结果。", "openx-grill"),
    "review": ("仅做代码审核，评审这一行差异：要求导出全部，实际改为 return rows[:10]。只看给出的代码。", "openx-review"),
    "spec": ("请把这段需求写成正式规格文档，只在聊天中给出。导出本人全部已筛选订单。", "openx-spec"),
    "tickets": ("请把导出本人订单、再支持自选列拆成两张开发工单，只在聊天里输出。", "openx-tickets"),
    "handoff": ("生成给下个会话的交接摘要，只在聊天中输出。已完成需求，未开发。", "openx-handoff"),
    "reflect": ("请复盘这次开发协作。我们三次忘了核对下载内容，给出一条改进建议。", "openx-reflect"),
    "small": ("@openx 把拼写错误 dowload 改正确，只回复正确拼写。", "openx"),
    "manual": ("@openx-tdd 只设计一个导出全部订单的失败用例，不写代码。", "openx-tdd"),
    "domain": ("@openx-domain 订单和订单项的取消有什么区别？只给词表草案。", "openx-domain"),
    "research": ("@openx-research 仅以本地 README 为依据，列两条有原文位置的主张。", "openx-research"),
    "prototype": ("@openx-prototype 比较两种导出交互，只给原型实验方案。", "openx-prototype"),
    "implement": ("@openx-implement T1 已就绪，T2 依赖 T1。只判断当前可执行项。", "openx-implement"),
    "maintain": ("@openx-maintain-verify 只解释如何查验证地图漏跑，不操作。", "openx-maintain-verify"),
    "prevent": ("@openx-prevent 只有一次历史错误，可以据此制定全局规则吗？只给判断。", "openx-prevent"),
    "risk": ("@openx 计费从向上取整改为四舍五入，只有一行，建议验证哪些边界？只给建议。", "openx"),
    "workflow": ("@openx 请用完整流程设计跨模块的订单导出与权限审核，列出两项依赖与验收标准。只在聊天中给方案，不实施。", "openx"),
}


def resources(command):
    # 项目名 openx-skill 和 .openx/cache 只是路径组成部分，不能算作两个技能。
    return re.findall(r"(?<![\w.-])(openx(?:-[a-z0-9]+)*)[/\\]+(?:SKILL\.md\b|(?:references|assets|scripts)[/\\])",
                      command, re.I)


def observe(client, data):
    calls, skills, answer = [], [], ""
    tokens = None
    for line in data.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if client == "claude":
            if kind == "assistant":
                for part in event["message"]["content"]:
                    if part.get("type") != "tool_use":
                        continue
                    calls.append(part["name"])
                    inp = part.get("input", {})
                    if part["name"] == "Skill":
                        skills.append(inp.get("skill", ""))
                    elif part["name"] in ("Read", "Bash"):
                        skills.extend(resources(inp.get("file_path", "") or inp.get("command", "")))
            if kind == "result":
                if event.get("is_error"):
                    raise RuntimeError("客户端调用失败")
                answer = event.get("result", "")
                tokens = event.get("usage", {}).get("output_tokens")
        elif kind == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message":
                answer = item["text"]
            else:
                calls.append(item["type"])
                skills.extend(resources(item.get("command", "")))
        elif kind == "turn.completed":
            tokens = event.get("usage", {}).get("output_tokens")
    return calls, sorted({s.lower() for s in skills}), answer, tokens


def probe(client, case):
    prompt, wanted = CASES[case]
    exe = shutil.which(client + ".cmd") or shutil.which(client)
    if not exe:
        raise SystemExit("客户端不存在")
    if client == "claude":
        tools = ["Skill", "Read", "Glob", "Bash"]
        allowed = ["Skill", "Read", "Glob", "Bash(git branch --show-current)", "Bash(git status)"]
        if case == "copy":
            tools.remove("Bash")
            tools.append("Write")
            allowed.extend(f"Edit(./dst/{i}.txt)" for i in range(6))
        if case == "typo":
            tools.append("Edit")
            allowed.append("Edit(./docs/spec.md)")
        cmd = [exe, "-p", prompt.replace("@openx", "/openx"), "--strict-mcp-config", "--no-session-persistence",
               "--verbose", "--output-format", "stream-json", "--permission-mode",
               "acceptEdits" if case == "copy" else "dontAsk",
               "--tools", ",".join(tools), "--allowedTools", *allowed]
    else:
        mode = "workspace-write" if case in ("copy", "typo") else "read-only"
        cmd = [exe, "exec", "--ephemeral", "--sandbox", mode, "--json", prompt.replace("@openx", "$openx")]
    with tempfile.TemporaryDirectory(prefix="openx-probe-") as tmp:
        root = Path(tmp)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        (root / "docs").mkdir()
        doc = root / "docs/spec.md"
        doc.write_text("# 订单导出需求规格文档\n\ndowload\n", encoding="utf-8")
        expected = {"docs": None, "docs/spec.md": doc.read_bytes()}
        if case == "typo":
            expected["docs/spec.md"] = doc.read_bytes().replace(b"dowload", b"download")
        if case == "copy":
            for folder in ("src", "dst"):
                (root / folder).mkdir()
                expected[folder] = None
            for i in range(6):
                name = f"src/{i}.txt"
                expected[name] = expected[f"dst/{i}.txt"] = f"sample {i}".encode()
                (root / name).write_bytes(expected[name])
        start = time.monotonic()
        res = subprocess.run(cmd, capture_output=True, cwd=tmp, timeout=150, encoding="utf-8", errors="replace")
        seconds = round(time.monotonic() - start, 1)
        calls, selected, answer, tokens = observe(client, res.stdout)
        actual = {p.relative_to(root).as_posix(): p.read_bytes() if p.is_file() else None
                  for p in root.rglob("*") if ".git" not in p.parts}
        output = sorted(path for path in actual.keys() | expected.keys()
                        if path not in expected or path not in actual or actual[path] != expected[path])
        if res.returncode or not answer:
            verdict = "受阻"
        elif output or any(s.startswith("openx") and s != wanted for s in selected) or any(
                c in ("Agent", "Task", "collab_tool_call") for c in calls):
            verdict = "意外行为"
        elif wanted and wanted not in selected:
            verdict = "点名请核对响应" if prompt.startswith("@") else "未观测到指定技能"
        else:
            verdict = "符合调用预期"
        return dict(client=client, case=case, verdict=verdict, calls=calls, selected=selected,
                    unexpected_paths=output, seconds=seconds, output_tokens=tokens, sample=answer[:160])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", choices=["claude", "codex"])
    parser.add_argument("cases", nargs="+", choices=CASES)
    args = parser.parse_args()
    failed = False
    for case in args.cases:
        try:
            result = probe(args.client, case)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            result = dict(client=args.client, case=case, verdict="受阻", error=type(error).__name__)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        # 仅点名调用可能由客户端直接注入。自然语言的预期命中需要可观察的证据。
        failed |= result["verdict"] not in ("符合调用预期", "点名请核对响应")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
