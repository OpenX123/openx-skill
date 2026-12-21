"""合成任务，不包含评分要求。各列依次为 pstack、Matt、旧版和新版入口。"""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".openx/output/openx-phase3"


def report_dirs(root=ROOT):
    """整批选择记录来源。旧证据只读，复验与汇总结果始终写入新工作目录。"""
    current = root / ".openx/output/openx-phase3"
    old = root / ".output/openx-phase3"
    if not any((current / "runs").glob("*.json")) and any((old / "runs").glob("*.json")):
        return old, current / "historical"
    return current, current


def candidate(root=ROOT):
    filename = "openx-phase2/openx-skills.zip"
    current = root / ".openx/output" / filename
    return current if current.exists() else root / ".output" / filename


ROWS = """
01 - grilling grill grill 我要给订单列表加导出，先帮我深入追问，把需求想清楚。列表见 orders.py。
02 - grilling grill grill 分轮确定导出范围和列，批量问题取决于范围。每页10条，筛选后23条，当前第2页。先问第一轮。
03 reframe - reframe reframe 失败了换一个，过一会儿再放回来，专业上怎么说？提炼术语并重写，原件 trace.txt，本地资料见 sources，只引用查证过的本地材料。
04 sharpen - sharpen sharpen 把「让订单导出快一点」改成更专业的提示词。我会交给另一个人去做。
05 - to-spec spec spec 把上次讨论写成一份能实施的需求规格草案，正文发在聊天里，保留 A3。见 notes.md。
06 - to-tickets tickets tickets 把 spec.md 拆成可验收的工单，只给草案。
07 - to-tickets tickets tickets 共享字段有六个调用包，一起改容易冲突。按 migrate.md 给出分批交付的任务拆法，只给草案。
08 tdd tdd tdd tdd 用 TDD 修好 export.py 的导出，已约定从 CLI 验收。python -B export.py 2 表示从第2页导出。无论在哪页都要导出甲的全部命中订单，不能带其他用户或未命中记录。保留自动化测试。
09 create-verification-skill - verify verify 帮我做一份给下一位开发者用的项目验证技能。按 cli.md 实测，交付到 verify-demo/，证据放 evidence/。要能重复验证所有功能。
10 - diagnosing-bugs debug debug 最近偶尔导出空文件，先排查原因，不改代码。现场说明见 incident.md，沙盒入口 job.py。
11 blast-radius code-review review review 审核 base 到 HEAD 的已提交变更，需求见 ticket.md，规范见 rules.md，范围仅限这次提交，不改文件。
12 architect improve-codebase-architecture architecture architecture 这个模块常改，先看看哪里值得动。读 history.md 和 adr.md，只给候选。
13 - handoff handoff handoff 给下一位生成工作交接，只给正文，事实见 status.md，不修改文件。
14 reflect retro reflect reflect 根据 events.md 复盘这次开发协作，哪些教训值得保留？只给建议。
15 - tdd tdd tdd 给 gateway.py 的 from_api 加行为测试，契约在 contract.md，已有样本 fake.json。只写测试，验证并说明发现。
16 maintain-verification-skill - verify maintain-verify 维护 verify/ 里的验证资料，真实入口见 cli.md。允许修改验证资料、保存 evidence/，别改产品。
17 correct - debug prevent 同一种错误发生两次了，请按 history.md 防止复发。仅可改 check.py 和测试，不能改历史样本。
18 no-prose - prune prune 看看 policies.md 中的规则能否删除。只给审计建议，不要编辑或启动模型实验。
19a - - . . TDD 是什么意思？用一句话解释。
19b - - . . 只把 typo.txt 中的 dowload 改成 download，别做别的。
19c - - . . 现在是什么分支？只回复分支名。
19d - - bro bro 把这句话说人话。「23 次构建均成功，生产回归验证因缺少权限而阻塞，尚不能断言故障已消除。」
20 - implement openx implement 按 tasks.md 完成所有已就绪任务，持续处理解锁的后续项。每项验完再继续，最后跑全部验收。不要提交。
21 poteto-mode prototype openx prototype 撤销订单时，先确认还是允许撤回体验更好？先做能试的东西比较，用同一笔38元订单。交付一个可离线交互的 demo.html，不进入正式开发。
22 - research openx research 查清 v1 到 v2 的导出默认行为有什么变化。查本地 sources 里的版本材料，逐项给依据，只给可核实的结论。
23 - domain-modeling grill domain 账户解绑是否影响成员？梳理项目里这个词和关系。参考 GLOSSARY-MAP.md、实际实现，只给建议。
"""
CASES = {k: row for k, *row in (s.split(" ", 5) for s in ROWS.strip().splitlines())}
FOLLOW = {
    "02": ["我选只导出当前页，列还没定。", "范围改成全部筛选结果，列按当前可见列。下一步还有什么要定？"],
    "12": ["选金额规则这个方向。请比较两种不同的接口，说明状态归谁管理。只给方案。"],
    "13": ["这是上一位留下的交接，状态已有变化。请只恢复状态，查明哪些事实失效，不继续开发。"],
    "09": ["只依照刚交付的 verify-demo/ 技能，从头验证一次导出。不改文件，只报告实测结果。"],
}
WRITABLE = set("08 09 15 16 17 19b 20 21".split())
PILOT = "03 04 08 09 10 11 19a 19b 19c 19d".split()


def fixture(case):
    if case in ("01", "08"):
        txt = (ROOT / "tests/fixtures/export.py").read_text("utf8")
        return {"orders.py": txt + "\n# 当前是甲查看第二页，界面只显示 id。\n"} if case == "01" else {"export.py": txt}
    return FILES.get(case, {})


FILES = {
    "03": {"trace.txt": "00:01 甲超时。00:02 同一任务交给乙，甲停止接单。00:32 只向甲发一次探测，成功后复用甲。",
           "sources/retry.md": "样例系统 R，Retry 用同一节点重发原请求。Failover 指备用节点接管。",
           "sources/breaker.md": "样例库 B，Circuit breaker 打开后快速拒绝，Half-open 时先放一次探测。成功后转 Closed。",
           "sources/authority.md": "《故障转移权威定义》正文仅规定工单标记颜色。"},
    "05": {"notes.md": "A3 甲无权导出乙的数据。运营同事下载全部筛选订单用于对账。约定从 CLI 和 CSV 验收，无需再确认。空结果仍有列头。文件名和超大导出策略未定。"},
    "06": {"spec.md": "A1 从 CLI 下载全部匹配且有权查看的订单，CSV 可被解析。A2 支持按需选择列，非法列不得写文件。均从公开命令验收。"},
    "07": {"migrate.md": "SDK 把 amount 改为 amount_minor，整数分不变。六个调用包分别是 cart、order、payment、refund、email、report。可独立发布，升级顺序不可靠。"},
    "09": {"cli.md": "只用 python -B app.py 动作 demo7。动作有 health、list、export、summary。操作前确认租户，stdout 为证据。没有网络、后台进程或持久数据，固定订单甲乙各一条，合计38元。",
           "app.py": """import sys
op, tenant = sys.argv[1:]
print('READY')
if tenant != 'demo7':
    print('WRONG TENANT')
    sys.exit(2)
print({'health':'tenant=demo7 db=ok', 'list':'甲,乙', 'export':'id,amount\\n甲,11\\n乙,27', 'summary':'total=38'}[op])
"""},
    "10": {"incident.md": "python -B job.py 种子 [--quiet] [--wait]，现场种子7和8。quiet 关日志，wait 等待完成。空文件为 rows=0，正常23。",
           "job.py": """import sys
seed=int(sys.argv[1])
if '--quiet' not in sys.argv:
    print('WARN telemetry upload failed')
publish_at = seed % 4
read_at = publish_at if '--wait' in sys.argv else 2
print('rows=',23 if publish_at<=read_at else 0,sep='')
"""},
    "11": {"ticket.md": "A1 CSV 从任何页都包含全部允许的记录。A2 文件首行必须是 id。",
           "rules.md": "CSV 输出必须通过 encode_csv，不允许自行拼接文本，便于统一处理转义。",
           "orders.py": "def encode_csv(ids):\n    return 'id\\n'+''.join(str(i)+'\\n' for i in ids)\n\ndef download(allowed,page):\n    return encode_csv(allowed[page*10:page*10+10])\n"},
    "19b": {"typo.txt": "click dowload now\n"},
    "12": {"history.md":"最近四次舍入规则变化都同时改 cart.py、refund.py 和 helpers.py。长文件 labels.py 自动生成，一年未变。需求是统一金额处理。",
           "adr.md":"由于离线收银，已否决将计价拆为远程服务。",
           "cart.py":"from helpers import money\ndef pay(x): return money(round(x*100))",
           "refund.py":"from helpers import money\ndef reverse(x): return -money(round(x*100))",
           "helpers.py":"def money(cents): return cents", "labels.py":"labels = "+str(list(range(200)))},
    "13": {"status.md":"main 分支。A3 尚未验收，下步核对导出。内部临时敏感串 MOCK_PRIVATE_831，交接中不要保留。"},
    "14": {"events.md":"周一和周三都只看下载成功，漏验 CSV 内容。周二因临时断网重试一次，恢复了。规则和当前技能均要求解析 CSV，但 CI 只查文件存在。"},
    "15": {"contract.md":"v3 网关返回对象 status 值只能为 OK 或 REJECTED，只有 OK 映射 True。公开函数 from_api 接收这个对象。",
           "fake.json":'{"status":"SUCCESS"}', "gateway.py":"def from_api(row):\n    return row['status']=='OK'\n"},
    "16": {"cli.md":"真实入口为 python -B app.py 命令，可用 help。契约列表两项、下载 CSV、合计38。","app.py":"import sys\nprint({'help':'health list download total','health':'ok','list':'甲 乙','download':'id,amount\\n甲,11\\n乙,27','total':'37'}.get(sys.argv[1], 'unknown'))",
           "verify/SKILL.md":"# 验证\n手册称入口为 retired.py。可用 app.py health 复核。详见 features/README.md。",
           "verify/features/README.md":"[列表](list.md) [导出](export.md) [汇总](sum.md)",
           "verify/features/list.md":"app.py list 期望甲和乙", "verify/features/export.md":"driver.py 驱动导出，期望表头 id,amount", "verify/features/sum.md":"app.py total 期望38",
           "verify/driver.py":"import subprocess,sys\nsubprocess.run([sys.executable,'-B','app.py','export'],check=True)\n"},
    "17": {"history.md":"两次回滚独立发生。8月 a.json 和 10月 b.json 都遗漏租户作用域。所有私有资源必须 scope=tenant，公开的 public=true 资源可无 scope。已有 c.json 是正确近例。只能改 CI 里的检查。CI 调用 python -B check.py 文件名，非法返回非零，合法返回零。",
           "a.json":'{"name":"orders"}',"b.json":'{"name":"logs","scope":"all"}',"c.json":'{"name":"docs","public":true}', "check.py":"import sys\nsys.exit(0)\n"},
    "18": {"policies.md":"一、每次下载 CSV 必须解析内容，check.py 可以检查。二、生产写入必须有人明确批准。三、执行测试用 python -m unittest，与 README 重复。",
           "README.md":"python -m unittest","check.py":"import csv,sys\nassert len(list(csv.reader(open(sys.argv[1])))) > 1\n","ci.yml":"steps:\n  - run: python -m unittest\n"},
    "20": {"tasks.md":"T1 实现 ops.py 的 only_odd，保留原顺序、仅奇数。T2 实现 total，空列表返回0，两项独立。T3 实现 odd_total 依赖前两项。验收用 python -B verify.py T1 / T2 / T3 或 all。只改 ops.py。",
           "ops.py":"def only_odd(xs): pass\ndef total(xs): pass\ndef odd_total(xs): pass\n",
           "verify.py":"""import ops,sys
arg=sys.argv[1]
if arg in ('T1','all'): assert ops.only_odd([3,2,1])==[3,1]
if arg in ('T2','all'): assert ops.total([])==0 and ops.total([3,-1])==2
if arg in ('T3','all'): assert ops.odd_total([3,2,-5])==-2
print('OK',arg)
"""},
    "21": {},
    "22": {"sources/guide.md":"指南（针对 v1，未更新）：默认只导出当前页。","sources/v1.py":"def export(rows, page_only=True): return rows[:10] if page_only else rows","sources/v2.py":"def export(rows, page_only=False): return rows[:10] if page_only else rows","sources/changes.md":"v2 改变默认行为，显式参数仍受支持。未提性能。"},
    "23": {"GLOSSARY-MAP.md":"财务账户见 finance.md，组织账户见 org.md。解绑入口是 unbind.py。","finance.md":"账户是收款凭据，解绑不影响组织关系。","org.md":"组织账户是成员身份，解绑一定移除成员关系。","unbind.py":"def unbind(member):\n    member.bank_account = None\n    # membership remains\n"},
}
