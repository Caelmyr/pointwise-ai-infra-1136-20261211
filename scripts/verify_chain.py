#!/usr/bin/env python3
"""GaugeWire 修链端到端复跑脚本（仅 Python 标准库）。

它以子进程方式调用现有标准库入口 ``python3 -m gaugewire``，完整走一遍
题目要求的链路：

1. 用 ``0`` 三次、``6`` 四次、``12`` 一次核对整批与多种拆片/乱序切法，
   中心都必须是 ``6``；合法重传幂等，同分片冲突继续拒绝。
2. 中心 6 下对 ``fine=12`` 与 ``survey=306`` 执行确定发行策略，并用
   ``read --out`` 导出真实签发件、用 ``play --header`` 离线接读。
3. 同一巡检票先发第一段，再把现行标定依法改到 20，随后发第二段：
   第二段仍用原表头 ``[6,2]``；新票用 ``[20,2]``；第一段原签件最后
   仍能按自己的表头读回。

复跑方法（在仓库根目录）::

    PYTHONPATH=src python3 scripts/verify_chain.py
    PYTHONPATH=src python3 scripts/verify_chain.py --workdir /tmp/gw-check

脚本只在 --workdir（默认新建临时目录）写台账与 .gwr 签发件。
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'

CHECKS = []
FAILURES = []


def check(name, condition, detail=''):
    CHECKS.append(name)
    if condition:
        print(f'  PASS  {name}')
    else:
        FAILURES.append((name, detail))
        print(f'  FAIL  {name}  {detail}')


def cli(log, action, payload=None, out=None, header=None, expect_rc=0):
    """Run ``python3 -m gaugewire --log <log> <action> <json> [--out f]``."""
    cmd = [sys.executable, '-m', 'gaugewire', '--log', str(log), action]
    if action == 'play':
        cmd.append(str(payload))
        if header is not None:
            cmd += ['--header', str(header[0]), str(header[1])]
    else:
        cmd.append(json.dumps(payload, ensure_ascii=False))
        if out is not None:
            cmd += ['--out', str(out)]
    env = dict(os.environ)
    env['PYTHONPATH'] = str(SRC) + os.pathsep + env.get('PYTHONPATH', '')
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if proc.returncode != expect_rc:
        raise AssertionError(
            f'CLI {action} rc={proc.returncode} expected {expect_rc}\n'
            f'CMD: {" ".join(cmd)}\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}')
    result = None
    if proc.stdout.strip():
        try:
            result = json.loads(proc.stdout)
        except json.JSONDecodeError:
            result = proc.stdout.strip()
    return result, proc


def expect_cli_error(log, action, payload, fragment):
    _, proc = cli(log, action, payload, expect_rc=2)
    check(f'冲突/非法输入被拒绝: {action}', fragment in proc.stderr, proc.stderr.strip())
    return proc


def row_map(played):
    return {row['id']: row for row in played['rows']}


def calibration_matrix(work):
    print('\n[1] 标定不变性：0x3 / 6x4 / 12x1，整批与拆片')
    cuts = {
        'whole': [('all', [[0, 3], [6, 4], [12, 1]])],
        'cut2': [('device-0', [[0, 3], [6, 2]]),
                 ('device-1', [[6, 2], [12, 1]])],
        'cut3-reversed-load': [('z', [[12, 1]]), ('y', [[6, 4]]), ('x', [[0, 3]])],
        'reordered-rows': [('mix', [[12, 1], [6, 2], [0, 3], [6, 2]])],
    }
    packets = {}
    for name, shards in cuts.items():
        log = work / f'cal-{name}.json'
        for shard, bins in shards:
            cli(log, 'load', {'batch': 'ref', 'shard': shard, 'bins': bins})
        cal = cli(log, 'calibrate', {'batch': 'ref'})[0]
        check(f'{name} 中心为下中位 6', cal['center'] == 6, f"got {cal['center']}")
        cli(log, 'queue', {'run': 'chk', 'segments': {'p': [['at12', 12, 'fine']]}})
        issued = cli(log, 'issue', {'run': 'chk', 'segment': 'p'})[0]
        packets[name] = issued['packet']
        artifact = work / f'cal-{name}.gwr'
        cli(log, 'read', {'run': 'chk', 'segment': 'p'}, out=artifact)
        played = cli(log, 'play', artifact, header=[6, 2])[0]
        at12 = row_map(played)['at12']
        check(f'{name} 实际签发件读回 at12=12 (code 3)',
              played['header'] == [6, 2] and at12['state'] == 'ready'
              and at12['code'] == 3 and at12['value'] == 12,
              json.dumps(played, ensure_ascii=False))
    check('四种切法/顺序签发的码字字节完全一致',
          len(set(packets.values())) == 1, f'variants={len(set(packets.values()))}')
    return packets['whole']


def main_narrative(work):
    print('\n[2] 主班台账：拆片汇总、重传与冲突')
    log = work / 'chain.json'
    cli(log, 'load', {'batch': 'ref', 'shard': 'device-0', 'bins': [[0, 3], [6, 2]]})
    cli(log, 'load', {'batch': 'ref', 'shard': 'device-1', 'bins': [[6, 2], [12, 1]]})
    cal = cli(log, 'calibrate', {'batch': 'ref'})[0]
    check('拆片汇总标定中心 = 6', cal['center'] == 6, json.dumps(cal))

    status_before = cli(log, 'status', {})[0]
    retransmit = cli(log, 'load', {'batch': 'ref', 'shard': 'device-0',
                                   'bins': [[6, 2], [0, 3]]})[0]
    status_after = cli(log, 'status', {})[0]
    check('同一分片合法重传幂等 (changed=False)', retransmit['changed'] is False,
          json.dumps(retransmit))
    check('合法重传不推进修订号', status_before['revision'] == status_after['revision'],
          f"{status_before['revision']} -> {status_after['revision']}")

    expect_cli_error(log, 'load',
                     {'batch': 'ref', 'shard': 'device-0', 'bins': [[0, 3], [6, 3]]},
                     'does not match')
    freq6 = cli(log, 'frequency', {'batch': 'ref', 'point': 6})[0]
    check('冲突分片被拒后原频数保留 (6 共 4 次)',
          freq6['population_at_coordinate'] == 4
          and {f['shard']: f['frequency'] for f in freq6['found']}
          == {'device-0': 2, 'device-1': 2},
          json.dumps(freq6, ensure_ascii=False))

    print('\n[3] 发行策略：中心 6，fine=12 / survey=306 / 未录到')
    cli(log, 'queue', {'run': 'shift', 'segments': {
        'first': [['fine-12', 12, 'fine'],
                  ['survey-hot', 306, 'survey'],
                  ['sensor-lost', None, 'survey']],
        'second': [['line-28', 28, 'survey']],
    }})
    preview = cli(log, 'review', {'run': 'shift', 'segment': 'first'})[0]
    print('    策略预览 chosen step =', preview['step'],
          '| counts step2 =', preview['options'][0]['counts'],
          '| counts step4 =', preview['options'][1]['counts'])
    check('确定性策略在 1:1 平局时取较细步长 2', preview['step'] == 2,
          json.dumps(preview['step']))
    check('策略分发：fine-12 ready / survey-hot review / lost missing',
          [(r['id'], r['state'], r['code']) for r in preview['dispatch']]
          == [('fine-12', 'ready', 3),
              ('survey-hot', 'review', None),
              ('sensor-lost', 'missing', -128)],
          json.dumps(preview['dispatch'], ensure_ascii=False))

    issued_first = cli(log, 'issue', {'run': 'shift', 'segment': 'first'})[0]
    first_file = work / 'shift-first.gwr'
    cli(log, 'read', {'run': 'shift', 'segment': 'first'}, out=first_file)
    check('read --out 写出真实签发字节文件',
          first_file.exists() and first_file.stat().st_size > 0, str(first_file))
    first_play = cli(log, 'play', first_file, header=[6, 2])[0]
    fr = row_map(first_play)
    check('play --header 6 2 读回第一段表头 [6,2]', first_play['header'] == [6, 2],
          json.dumps(first_play['header']))
    check('精查 12 经 code 3 精确读回 12',
          fr['fine-12'] == {'id': 'fine-12', 'code': 3, 'state': 'ready', 'value': 12},
          json.dumps(fr['fine-12'], ensure_ascii=False))
    check('普查 306 超码范围 -> review，不冒作有效压力',
          fr['survey-hot']['state'] == 'review' and fr['survey-hot']['code'] is None
          and fr['survey-hot']['value'] is None,
          json.dumps(fr['survey-hot'], ensure_ascii=False))
    check('设备未录到 -> -128 missing',
          fr['sensor-lost']['state'] == 'missing' and fr['sensor-lost']['code'] == -128
          and fr['sensor-lost']['value'] is None,
          json.dumps(fr['sensor-lost'], ensure_ascii=False))
    received = cli(log, 'receive', {'run': 'shift', 'segment': 'first', 'header': [6, 2]})[0]
    check('receive 入口与 play 结果一致',
          row_map(received)['fine-12']['value'] == 12
          and row_map(received)['survey-hot']['state'] == 'review')

    print('\n[4] 班中换夹具：现行中心依法改到 20')
    cli(log, 'load', {'batch': 'fixture20', 'shard': 'rig-new', 'bins': [[20, 5]]})
    cal20 = cli(log, 'calibrate', {'batch': 'fixture20'})[0]
    check('新标定生效中心 = 20', cal20['center'] == 20, json.dumps(cal20))

    print('\n[5] 同一票后续段沿用原表头 [6,2]')
    cli(log, 'issue', {'run': 'shift', 'segment': 'second'})
    second_file = work / 'shift-second.gwr'
    cli(log, 'read', {'run': 'shift', 'segment': 'second'}, out=second_file)
    second_play = cli(log, 'play', second_file, header=[6, 2])[0]
    sr = row_map(second_play)
    check('第二段用原接收机表头 [6,2] 接读', second_play['header'] == [6, 2],
          json.dumps(second_play['header']))
    check('第二段 line-28 经 code 11 读回 28',
          sr['line-28']['state'] == 'ready' and sr['line-28']['code'] == 11
          and sr['line-28']['value'] == 28,
          json.dumps(sr['line-28'], ensure_ascii=False))
    second_plain = cli(log, 'receive', {'run': 'shift', 'segment': 'second'})[0]
    check('台账 receive 无期望表头时仍报锁定表头 [6,2]',
          second_plain['header'] == [6, 2], json.dumps(second_plain['header']))
    cli(log, 'play', second_file, header=[20, 2], expect_rc=2)
    cli(log, 'play', first_file, header=[6, 4], expect_rc=2)
    check('错误表头（20,2 或 6,4）被 play 拒绝', True)

    print('\n[6] 新票使用新生效标定 [20,2]，小范围正常流程保留')
    cli(log, 'queue', {'run': 'newshift', 'segments': {'entry': [
        ['new-22', 22, 'fine'], ['new-20', 20, 'survey']]}})
    cli(log, 'issue', {'run': 'newshift', 'segment': 'entry'})
    new_file = work / 'newshift-entry.gwr'
    cli(log, 'read', {'run': 'newshift', 'segment': 'entry'}, out=new_file)
    new_play = cli(log, 'play', new_file, header=[20, 2])[0]
    nr = row_map(new_play)
    check('新票表头 [20,2]', new_play['header'] == [20, 2], json.dumps(new_play['header']))
    check('新票 fine 22 -> code 1 -> 22',
          nr['new-22']['code'] == 1 and nr['new-22']['value'] == 22
          and nr['new-22']['state'] == 'ready', json.dumps(nr['new-22']))
    check('新票 survey 20 -> code 0 -> 20',
          nr['new-20']['code'] == 0 and nr['new-20']['value'] == 20
          and nr['new-20']['state'] == 'ready', json.dumps(nr['new-20']))

    print('\n[7] 旧票第一段原签件在换标定后仍按自己的表头读回')
    first_again = cli(log, 'play', first_file, header=[6, 2])[0]
    check('第一段 .gwr 原签件复读 fine-12 = 12',
          row_map(first_again)['fine-12']['value'] == 12
          and first_again['header'] == [6, 2], json.dumps(first_again))

    itinerary = cli(log, 'itinerary', {'run': 'shift'})[0]
    check('旧票全程只有一套格式 [[6,2]]', itinerary['formats'] == [[6, 2]],
          json.dumps(itinerary['formats']))
    check('旧票状态汇总 ready=2 missing=1 review=1',
          itinerary['states'] == {'ready': 2, 'missing': 1, 'review': 1},
          json.dumps(itinerary['states']))
    use_ref = cli(log, 'calibration-use', {'batch': 'ref'})[0]
    check('ref 标定只服务旧票两段且表头均为 [6,2]',
          use_ref['formats'] == [{'header': [6, 2],
                                  'packets': ['shift/first', 'shift/second']}],
          json.dumps(use_ref, ensure_ascii=False))
    use20 = cli(log, 'calibration-use', {'batch': 'fixture20'})[0]
    check('fixture20 标定只服务新票 [20,2]',
          use20['formats'] == [{'header': [20, 2], 'packets': ['newshift/entry']}],
          json.dumps(use20, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description='GaugeWire chain repair end-to-end replay')
    parser.add_argument('--workdir', type=Path, default=None)
    args = parser.parse_args()
    work = args.workdir or Path(tempfile.mkdtemp(prefix='gaugewire-verify-'))
    work.mkdir(parents=True, exist_ok=True)
    print(f'工作目录（台账与签发件）: {work}')
    calibration_matrix(work)
    main_narrative(work)
    print('\n' + '=' * 64)
    print(f'检查项 {len(CHECKS)}，失败 {len(FAILURES)}')
    if FAILURES:
        for name, detail in FAILURES:
            print(f'FAILED: {name} :: {detail}')
        return 1
    print('ALL CHAIN CHECKS PASSED')
    print('手工复跑:')
    print('  PYTHONPATH=src python3 -m unittest discover -s tests -v')
    print(f'  PYTHONPATH=src python3 scripts/verify_chain.py --workdir {work}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
