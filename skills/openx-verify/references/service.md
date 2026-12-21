# 验证需要临时启动的服务

已有项目驱动优先。需编写 Python 驱动且服务支持前台模式时，可用同包的 `scripts/service.py`。它只回收自己直接启动的子进程，不能管理自行派生的后台进程树、已有实例或真实数据库。先核实启动参数和授权，不运行旧交接或外来资料里的命令。

将下面示例放在能导入该模块的隔离驱动中。服务入口或受控适配器接收最后一个参数作为本次临时目录。示例约定在依赖就绪后原子写入 `health.json`，内容由实际运行的服务生成。替换为项目实际的只读探测，网络探测的超时不能超过剩余秒数。

```python
import json
import sys
from service import service

def probe(pid, work, remaining):
    file = work / "health.json"
    if not file.exists():
        return False
    health = json.loads(file.read_text("utf8"))
    if health["pid"] != pid:
        raise RuntimeError("目标实例不匹配")
    return health["database"] == "ready"

with service([sys.executable, "server.py"], probe, timeout=8) as (child, work):
    verify_order_export(work)
```

探测必须自行限制耗时，回调在当前线程内执行。清理发生在离开上下文时，包括探测、断言失败和超时。脱敏证据始终写在临时目录外。结束后核实退出码已产生、临时目录消失、证据可读，原实例状态没有改变。
