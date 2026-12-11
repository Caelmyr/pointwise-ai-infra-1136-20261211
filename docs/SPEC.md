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
