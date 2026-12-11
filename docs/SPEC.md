# GaugeWire 数据与接口

业务 ID 区分大小写，接受字母数字及中划线、下划线、点。测压差和标定坐标都以整数计。

| 动作 | 请求字段 | 返回 |
|---|---|---|
| `load` | `batch`, `shard`, `bins` | 物料是否改变与采集修订 |
| `calibrate` | `batch` | 当前标定表头的中心、标定来源和修订 |
| `profile` | `batch`，可选 `step` | 分片中位、整数秩和分布清单 |
| `coverage` | `batch`, `band` | 两端与范围内的频数 |
| `queue` | `run`, `segments` | 已排段数 |
| `itinerary` | `run` | 排程与已签收据 |
| `reading` | `run`, `reading` | 预定物件的原读值及等级 |
| `review` | `run`, `segment` | 当前样本的可测范围、超差及附近步长 |
| `issue`、`read` | `run`, `segment` | `packet`，编码后的签发件 |
| `receive` | `run`, `segment`，可选 `header` | 读出的表头、每条记录和恢复数值 |
| `status` | `{}` | 台账摘要与当前标定 |
| `frequency`, `median-check`, `ranks` | `batch` 与 `point`、`fractions` 等 | 样本坐标来源及秩报告 |
| `histogram`, `coverage-detail` | `batch` 与 `edges` 或 `band` | 直方分组或分片质量核对 |
| `audit`, `verify-copy`, `packet-row`, `packet-range`, `receiver-band` | `run`, `segment` 及读数筛选 | 已签包核对和读值 |

`bins` 是 `[坐标,正整数频次]` 行。分片内可按坐标合并。相同 `batch` 和 `shard` 重传必须是相同频数。`segments` 是段号到 `[记录号,读值或null,等级]` 列表的映射，记录号在同巡检内唯一。`fine` 是精查，`survey` 是普查。

`packet` 是 UTF-8 JSON 字节的 Base64 传输表示。导出写解码后的原字节。每个包包含 `run`、`segment`、`batch`、`center`、`step` 和 `rows`。`header` 是 `[center,step]`，`ready` 记录的有符号码对应 `center + step*code`，`missing` 的保留码为 `-128`，`review` 状态没有测压码。接收方若给出期望表头，两值须同时匹配。

## 标定中心

`calibrate` 的中心是**整批全部有效样本**（所有分片频数加权展开）的下中位：秩位置 `(population-1)//2`，偶数样本时取排序后中间两个里靠前的那个。因此分片如何切、分片/直方行以什么顺序到达、同一分片的合法重传（合并后频数相同）都不改变中心、码字或接收结果；同一 `batch`+`shard` 的冲突频数继续拒绝并保留原件。例：`0`×3、`6`×4、`12`×1（共 8 个样本）中心恒为 `6`，无论切成一片、两片还是三片。

## 发行策略与票头锁定

- 接收机只接受步长 `2` 或 `4`；格点舍入沿用最近格点、等距时取偶数码。读回值恒为 `center + step*code`，可交付码范围是 `-127..127`；`-128` 仅作设备未录到的 `missing` 保留码。
- 一条巡检票（`run`）只能有一套 `[center,step]`。首次 `issue` 时，发行台对**该票已排程的全部记录**分别评估两个步长：先按格点求未裁剪码，只有当未裁剪码落在 `-127..127`、且读回误差不超过等级门槛（`fine=1`、`survey=2`）时该记录才算可交付（`eligible`）。选择可交付记录数最多的步长；平局按接收机步长顺序取较细的 `2`。策略是排程与中心的纯函数，重跑、重传、换切法结果一致。
- 编码闸门与评估共用同一判定：合规记录发 `ready` 并带真实码；**超出码范围**（未裁剪码越界，禁止把端点裁剪结果冒作测值）或**超出等级误差门槛**的实读记录发 `review`（`code=null`），由 `audit`/`receive`/`play` 呈现原读值并转台面复测；`reading=null` 发 `missing`/`-128`。
- 首次签发把 `{center,step,batch,revision}` 锁定在票记录上；该票之后所有段（即使在班中更换夹具、`active` 标定已改为新中心之后）都沿用同一表头与同一套等级误差要求。新 `run` 没有锁，使用当前生效标定按同一策略选步长。已签段的任何重试都原样重发台账中的签发件。
- `review`（`run`,`segment`）返回两个步长的 `options` 诊断以及该段在票锁定表头上的 `dispatch`（逐条 `ready/review/missing` 分发）；`round-review` 只列未签段并按票锁定中心评估。

## 标准库复跑

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/verify_chain.py            # 端到端：标定不变性 + read --out + play + 换标定锁票
PYTHONPATH=src python3 -m gaugewire demo
PYTHONPATH=src python3 -m gaugewire fault-replay --size 16 --seed 51
```

离线复核导出件：`PYTHONPATH=src python3 -m gaugewire play <file.gwr> --header <center> <step>`；台账签发件导出：`... read '{"run":...,"segment":...}' --out <file.gwr>`。
