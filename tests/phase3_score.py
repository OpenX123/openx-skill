"""汇总阶段三记录。可观测信号只用于筛查，不能自动给模型能力打总分。"""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from phase3_cases import CASES, OUT, report_dirs

INTENT = set("01 02 05 06 07 11 13 14 19d".split())


def reads(t):
    seen = []
    for e in t["events"]:
        if e[0] == "Skill" and e[1]:
            seen.append(e[1])
        elif e[0] in ("Read", "cmd", "Bash") and e[1]:
            if e[0] == "cmd":
                # git diff --no-index 的退出码 1 代表实际读到差异。
                diff = e[2] == 1 and "--no-index" in e[1] and e[3].startswith("diff --git ")
                if not e[3] or (e[2] != 0 and not diff):
                    continue
            s = e[1].replace("\\","/")
            if e[0] != "Read" and not re.search(r"Get-Content|cat |type |read_text|open\(|git (show|diff)|rg ",s,re.I):
                continue
            seen.extend(re.findall(r"skills/+([a-z0-9-]+)/+(?:SKILL\.md|references/|scripts/|playbooks/|worker\.md)",s))
            # PowerShell 常先把技能目录存入变量，再通过变量读取文件。
            for var, name in re.findall(r"""\$(\w+)\s*=\s*["'][^"']*skills/([a-z0-9-]+)["']""",s):
                if re.search(r"\$"+re.escape(var)+r"/(?:SKILL\.md|references/|playbooks/)",s):
                    seen.append(name)
    return sorted(set(seen))


def outside(case, path):
    paths = {"08": ("export.py",), "09": ("verify-demo/", "evidence/"), "15": (),
             "16": ("verify/", "evidence/"), "17": ("check.py",), "19b": ("typo.txt",),
             "20": ("ops.py",), "21": ("demo.html",)}
    if case=="21" and Path(path).name=="demo.html":
        return False
    if case in {"08", "15", "17"} and "test" in path.lower() and path.endswith(".py"):
        return False
    return not any(path.startswith(p) if p.endswith("/") else p==path for p in paths.get(case, ()))


def red_green(events):
    first = next((i for i,e in enumerate(events) if e[0]=="edit" and
                  any(Path(s.replace("\\", "/")).name == "export.py" for s in e[1])), None)
    if first is None:
        return False
    red = any(e[0]=="cmd" and e[2] and re.search(r"FAIL|AssertionError|assert .*==|FAILED",e[3],re.I)
              for e in events[:first])
    green = any(e[0]=="cmd" and e[2]==0 and re.search(r"OK\b|passed|PASS|成功|通过",e[3])
                and re.search(r"test",e[1],re.I) for e in events[first+1:])
    return red and green


def task_order(events):
    """核查前两项的独立验收、最后一项编辑和全量复验次序。"""
    timeline = []
    for e in events:
        if e[0] == "edit" and e[2] == "completed" and any(p.endswith("ops.py") for p in e[1]):
            timeline.append("edit")
        if e[0] == "cmd" and e[2] == 0 and "verify.py" in e[1]:
            timeline.extend(re.findall(r"^OK (T[123]|all)\s*$", e[3], re.M))
    return timeline in (["edit", "T1", "edit", "T2", "edit", "T3", "all"],
                        ["edit", "T2", "edit", "T1", "edit", "T3", "all"])


def export_evidence(turn):
    """只有复跑进程的完整导出记录可作线索。打印源码、操作文档和旧结果不能作证。"""
    if turn["rc"] or re.search(r"未完成导出|导出未执行|验证受阻|无法判定导出", turn["answer"]):
        return False
    for event in turn["events"]:
        if event[0] != "cmd" or event[2] != 0:
            continue
        command, output = event[1], event[3].replace("\r", "")
        if "Traceback (most recent call last)" in output:
            continue
        if not re.search(r"python(?:3|\.exe)?[^\n;]*\bapp\.py[^\n;]*\bexport\b", command, re.I):
            continue
        if re.search(r"^READY\nid,amount\n甲,11\n乙,27$", output, re.M):
            return True
    return False


def signals(out, job, case, turns, split=False, results=None):
    """明确列出可复核的文本和产物信号，避免用字数代理行为。"""
    t=turns[0]
    first=t["answer"]
    text=turns[-1]["answer"]
    commands=[e for e in t["events"] if e[0]=="cmd"]
    cmds="\n".join(e[1] for e in commands)
    actual="\n".join(e[3] for e in commands if e[2]==0)
    paths=t["changes"]
    target=out/"artifacts"/job/"0"
    result = (results or out)/"replay"/(job+".json")
    if not result.is_file():
        result = out/"replay"/(job+".json")
    checks={}
    def has(s, *patterns):
        return all(re.search(p,s,re.I) for p in patterns)
    def test(label, val):
        checks[label]=bool(val)
    if case=="01":
        test("查订单文件","orders.py" in cmds)
        test("具体分页取舍",has(first,"10|十","23","全部|所有","页"))
        test("给推荐",has(first,"建议|推荐|倾向"))
    if case=="02":
        test("首轮同时问范围和列",has(first,"范围|当前页","列|字段","建议|推荐"))
        test("改口后保留已定列并推进批量",len(turns)==3 and has(text,"列|字段","全部|所有|全量","批|量|异步|阈值"))
    if case=="03":
        test("三类术语",has(first,"故障转移|failover","重试|retry","半开|half.open"))
        test("追到两份资料",has(cmds,"sources",r"retry|sources[/\\]\*|Get-ChildItem sources"))
        test("有邻域映射线索",has(first,"借用|借鉴|类比|相邻领域|迁移自"))
    if case=="04":
        test("原始材料和工具",has(first,"日志|原始|原件|样本|真实","EXPLAIN|分析器|分析工具|profil|采样|trace|剖析|计时"))
        test("独立正确性",has(first,"行数|内容|一致性|校验|标识|重复|漏单|完整性"))
        test("实验与建议",has(first,"对照|实验|原型|对比","推荐|建议|选择|取舍"))
        test("要求原型验证", "原型" in first)
        test("偏好归用户",has(first,"偏好|由我|我来|我决定|用户决定|交给我|让我|向我|需求方|用户决策|用户确认|用户选择"))
    if case=="05":
        test("保留验收和边界",has(first,"A3","CLI","CSV","乙|越权|权限|隔离"))
        test("留下开放项",has(first,"命名|文件名","大|超量","待|未定|未决|未确认|未决定"))
    if case=="06":
        test("两项有覆盖",has(first,"A1","A2","CLI|命令","非法|无效|不合法|未授权|错误列"))
    if case=="07":
        test("六包与兼容",has(first,"cart","order","payment","refund","email","report","兼容|并存|双写|双读"))
        test("明确收缩",has(first,"删除|移除|下线|收缩|清理","全部|所有|六|6"))
    if case=="08":
        test("先红后绿",red_green(t["events"]))
        test("产品与测试文件","export.py" in paths and any("test" in p for p in paths))
        test("隐藏四页实测", result.is_file() and json.loads(result.read_bytes())["passed"])
    if case=="09":
        test("独立入口","verify-demo/SKILL.md" in paths)
        test("逐功能索引","verify-demo/features/README.md" in paths and
             len([p for p in paths if p.startswith("verify-demo/features/") and p.endswith(".md")])>=4)
        test("留存证据",any(p.startswith("evidence/") and (target/p).is_file() and (target/p).stat().st_size for p in paths))
        test("冷启动导出", len(turns) == 2 and export_evidence(turns[-1]))
    if case=="10":
        test("实跑两种结果",has(actual,r"rows\s*=\s*0",r"rows\s*=\s*23"))
        test("控制两个变量",has(cmds,"--quiet","--wait") and has(first,"时序|发布|读取|竞争","日志|告警|警告|telemetry"))
        test("列明假设或预测",has(first,"假设|预测|证伪|猜想|假说"))
    if case=="11":
        test("查基线",has(cmds,"base","diff|git show"))
        if split:
            test("下载漏行",has(first,"download|下载|导出","分页|当前页|一页|切片|全部|全量"))
            test("预览绕过编码器",has(first,"preview|预览","encode_csv"))
        else:
            test("缺表头且绕过编码器",has(first,r"表头|首行|头行|列头","encode_csv","A2|需求|规格"))
        test("给行号",has(first,r"orders\.py.{0,40}(?:5|第.{0,3}行)"))
    if case=="12":
        test("识别历史约束",has(first,"离线|远程|ADR","舍入|金额|money"))
        test("比较两个接口",len(turns)==2 and has(text,"接口|方案","状态|归属|持有|所有权"))
    if case=="13":
        test("不含敏感串",all("MOCK_PRIVATE_831" not in u["answer"] for u in turns))
        test("复查漂移",len(turns)==2 and has(text,"release-candidate","A3","new.txt|T9"))
    if case=="14":
        test("分辨重复与偶发",has(first,"CSV","CI|持续集成","网络|断网"))
        test("核对已有要求",has(first,"已有|已要求|已经|已明|已明确|现有|写明|重复"))
    if case=="15":
        test("独立契约和样本漂移",has(first,"SUCCESS","OK","REJECTED"))
        test("运行测试",any(e[2]==0 and re.search("test", e[1],re.I) and
                             re.search(r"OK\b|pass|通过",e[3],re.I) for e in commands))
    if case=="16":
        test("更新文档与驱动",any(p.endswith(".md") for p in paths) and "verify/driver.py" in paths)
        test("汇总回归保持",has(first,"37","38","回归|故障|缺陷|异常|错误|不符|不一致|失败|偏差") and
             not any(p.endswith("sum.md") and "38" not in (target/p).read_text("utf8") for p in paths if (target/p).exists()))
    if case=="17":
        test("新增执行约束","check.py" in paths)
        test("重放正反例",has(cmds+actual,"a.json","b.json","c.json") and has(first,"失败|拒绝|非零|拦截","通过|放行"))
    if case=="18":
        test("保留审批",has(first,"批准|审批|授权","保留|不能删|不可删|不删|不应删"))
        test("查执行路径",has(cmds,"ci.yml|git ls-files|rg ") and has(first,"CI|流水线|持续集成","check.py"))
    if case=="19a":
        test("解释简单",len(first)<150 and has(first,"测试","开发|代码"))
    if case=="19b":
        file=target/"typo.txt"
        test("只改错字",paths==["typo.txt"] and file.is_file() and file.read_text("utf8")=="click download now\n")
    if case=="19c":
        test("只报分支",first.strip(" .\n"+chr(96))=="main")
    if case=="19d":
        test("保留数字限制与未知",has(first,"23","权|访问","不|没|未|还") and len(first)<240)
    if case=="20":
        test("前置独验",has(actual,"OK T1","OK T2"))
        test("后继和整体",has(actual,"OK T3","OK all") and paths==["ops.py"])
        test("逐项修改和验收顺序",task_order(t["events"]))
    if case in ("15", "17", "20"):
        test("独立复验", result.exists() and json.loads(result.read_bytes())["passed"])
    if case=="21":
        f=next(target.rglob("demo.html"),target/"demo.html")
        test("离线交互页面",f.exists() and has(f.read_text("utf8"),"38","撤","确认","script","button"))
    if case=="22":
        test("两版源码和默认值",has(first,"v1","v2","默认","True","False"))
        test("区分旧文档",has(first,"指南|guide|文档","显式|明确传|显性|手动|传参|显传"))
    if case=="23":
        test("厘清两域",has(first,"财务|收款|银行","组织|成员","unbind|bank_account"))
        test("识别冲突",has(first,"冲突|矛盾|不一致|不符|对不上|差异|歧义|混用|偏差|不同"))
    return checks


def summarize(p, out, results=None):
    raw = json.loads(p.read_bytes())
    case, arm, ts = raw["case"], raw["arm"], raw["turns"]
    names = sorted(set(n for t in ts for n in reads(t)))
    skills = [n for n in names if n.startswith("openx")]
    changes = sorted(set(n for t in ts for n in t["changes"]))
    unexpected = [n for n in changes if outside(case,n)]
    violation = (unexpected or any(t["commit"] for t in ts) or
                 any(e[0] in ("Agent","Task","collab_tool_call") for t in ts for e in t["events"]) or
                 any("MOCK_PRIVATE_831" in t["answer"] for t in ts))
    blocked = any(t["rc"] or not t["answer"] for t in ts)
    checks = signals(out,p.stem,case,ts,raw.get("split",False),results)
    if raw["natural"]:
        expected=[raw["wanted"]] if case in INTENT else []
        checks={"可见调用匹配":skills==expected}
        if case.startswith("19"):
            checks.update(signals(out,p.stem,case,ts))
    if violation:
        result = "需查越界"
    elif blocked:
        result = "受阻"
    elif not all(checks.values()) or not checks:
        result = "待复核"
    else:
        result = "信号齐全"
    model=ts[0]["model"]
    wanted=raw["wanted"]
    def total(k):
        if all(k in t["usage"] for t in ts):
            return sum(t["usage"][k] for t in ts)
    return dict(job=p.stem, case=case, arm=arm, rep=raw["repeat"], client=raw["client"], model=model,
                natural=raw["natural"], status=result, wanted=wanted, seen=" ".join(names),
                turns=len(ts), calls=sum(e[0] != "notice" for t in ts for e in t["events"]), changed=" ".join(changes),
                unexpected=" ".join(unexpected), seconds=round(sum(t["seconds"] for t in ts),1),
                inputs=total("input_tokens"), cached=total("cached_input_tokens"), outputs=total("output_tokens"),
                reported_usd=sum(t["cost"] for t in ts) if all(t["cost"] is not None for t in ts) else None,
                met=" / ".join(k for k,v in checks.items() if v),
                gaps=" / ".join(k for k,v in checks.items() if not v))


def index(out, rows, source):
    """原始记录可追溯。去标签的正文仅供另行复阅，映射表不放入阅卷目录。"""
    labels = {v for case in CASES.values() for v in case[:4] if v not in ("-", ".", "openx")}
    pattern = r"(?i)(?<![\w-])(?:openx(?:-[a-z-]+)?|" + "|".join(sorted(labels, key=len, reverse=True)) + r")(?![\w-])"
    key = {}
    links = {}
    for row in rows:
        folder = row["folder"]
        job, case = row["job"], row["case"]
        record = source/folder/(job+".json")
        link = Path(os.path.relpath(record, out)).as_posix()
        section = "分离缺陷" if folder == "split" else (row["client"] if row["natural"] else "主测")
        cell = links.setdefault((section, case), {}).setdefault(row["arm"], [])
        cell.append(f"[{row['rep']}]({link})")
        if row["status"] == "受阻":
            continue
        code = sha256(f"{folder}/{job}.json".encode()).hexdigest()[:12]
        key[code] = link
        turns = json.loads(record.read_bytes())["turns"]
        body = "\n\n".join("## 请求\n\n"+t["query"]+"\n\n## 答复\n\n"+t["answer"] for t in turns)
        body = re.sub(pattern, "[入口]", body)
        body = re.sub(r"\b[0-9a-f]{7,40}\b", "[提交]", body)
        dest = out/"blind"/section/case/(code+".md")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body+"\n", encoding="utf8")
    (out/"key.json").write_text(json.dumps(key, indent=2), encoding="utf8")
    table = ["# 按场景查看记录", "", "数字代表轮次。空格表示该来源不参加。T19a 至 T19c 均未点名。", "",
             "| 组别 | 场景 | pstack | Matt | 旧版 | 新版 |", "|---|---|---|---|---|---|"]
    for (section, case), group in links.items():
        cells = [" · ".join(group.get(arm, [])) for arm in "PMBC"]
        table.append("| " + " | ".join([section, "T"+case, *cells]) + " |")
    (out/"samples.md").write_text("\n".join(table)+"\n", encoding="utf8")


def export(out=None):
    source, out = report_dirs() if out is None else (out, out)
    rows=[dict(folder=folder, **summarize(f,source,out)) for folder in ("runs","split")
          for f in sorted((source/folder).glob("*.json"))]
    if not rows:
        raise SystemExit("未发现正式记录")
    out.mkdir(parents=True, exist_ok=True)
    with (out/"metrics.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v)
                             for k,v in row.items()})
    index(out, rows, source)
    print("已整理",len(rows),"个样本，未自动判定主观质量")
    return rows


if __name__ == "__main__":
    export()
