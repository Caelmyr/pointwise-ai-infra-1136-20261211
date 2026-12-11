# GaugeWire · 巡检差压标定与记录签发

## 本机纯 Python

使用 Python 3.11 标准库，在项目根目录运行：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m gaugewire demo
PYTHONPATH=src python3 -m gaugewire bench --size 1000
PYTHONPATH=src python3 -m gaugewire fault-replay --size 16 --seed 51
PYTHONPATH=src python3 scripts/verify_chain.py            # 修链端到端核对（可选 --workdir DIR）
```

`scripts/verify_chain.py` 只用标准库，以子进程调用上面的现有入口，核对：`0`×3/`6`×4/`12`×1 在整批与各种拆片、乱序、合法重传下中心恒为 `6`（冲突分片仍拒绝）；中心 `6` 下精查 `12` 与普查 `306` 的确定发行分发（平局取步长 `2`：`12` 以 code 3 精确交付，`306` 超码范围转 `review` 复测，未录到为 `-128`）；同一票首段签发后把现行标定改到 `20`，后续段仍用原表头 `[6,2]`，新票用 `[20,2]`，并经 `read --out` 导出、`play --header` 离线接读三段签发件。

发行策略（详见 [字段约定](docs/SPEC.md)）：每张巡检票在首次签发时，对整票排程按步长 `2`/`4` 分别用同一合规闸门（未裁剪码在 `-127..127` 内、读回误差 `fine≤1`/`survey≤2`）评分，取可交付记录最多的步长，平局取较细的 `2`；不合规实读记 `review`（无码，转台面复测），缺录记 `missing`/`-128`。票头 `[center,step]` 首次签发后锁定，班中更换标定不影响该票未发段，新票才用新生效标定。

`--log` 选择可写的本地台账。业务命令接收 JSON 对象或 `@文件名`。`read` 和 `issue` 能用 `--out` 导出字节文件；脱离台账运行 `play 文件 --header 中心 步长` 可复核接收。`PYTHONPATH=src python3 -m gaugewire serve` 提供 `/healthz`、`/routes` 和 `POST /records/<业务命令>`。见 [字段约定](docs/SPEC.md) 和 [工程设计](docs/DESIGN.md)。

## 可选 Docker Compose

用 `docker compose up --build` 启动单个应用，本机 23250 映射容器 8080，台账位于独立数据卷。
