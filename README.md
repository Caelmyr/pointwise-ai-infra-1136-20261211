# GaugeWire · 巡检差压标定与记录签发

## 本机纯 Python

使用 Python 3.11 标准库，在项目根目录运行：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m gaugewire demo
PYTHONPATH=src python3 -m gaugewire bench --size 1000
PYTHONPATH=src python3 -m gaugewire fault-replay --size 16 --seed 51
```

`--log` 选择可写的本地台账。业务命令接收 JSON 对象或 `@文件名`。`read` 和 `issue` 能用 `--out` 导出字节文件；脱离台账运行 `play 文件 --header 中心 步长` 可复核接收。`PYTHONPATH=src python3 -m gaugewire serve` 提供 `/healthz`、`/routes` 和 `POST /records/<业务命令>`。见 [字段约定](docs/SPEC.md) 和 [工程设计](docs/DESIGN.md)。

## 可选 Docker Compose

用 `docker compose up --build` 启动单个应用，本机 23250 映射容器 8080，台账位于独立数据卷。
