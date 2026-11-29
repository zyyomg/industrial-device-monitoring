#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
告警规则回测脚本（backtest）

用途
----
用与 device_simulator.py 完全相同的设备基准值和采样间隔生成数据，注入 4 类
异常工况（每类再分明显 / 临界 / 短时三档），按阈值规则做在线判定，统计
【漏报 / 误报 / 检出延迟】。

为什么分三档
------------
只注入"一眼就能看出"的异常，规则必然 100% 检出，这种回测没有意义——真实现场
的漏报几乎都来自两类：幅度刚过阈值的临界工况，和持续时间不够去抖窗口的短时工况。
把这两类造进去，才知道规则的能力边界在哪。

为什么不连 MQTT 和 InfluxDB
--------------------------
回测只关心「数据 -> 判定」这一段。传输与存储链路已在原型里跑通并留了截图。

判定规则与 Grafana 保持一致：连续超阈 12 条（= 60 秒）才触发，避免单点毛刺误报。
"""

import random
from collections import Counter, defaultdict
from dataclasses import dataclass

random.seed(20261129)

# ---------- 与 device_simulator.py 对齐 ----------
SAMPLE_INTERVAL = 5
N_PER_DEVICE = 4000
DEVICES = [
    {"id": "motor_01", "name": "电机", "base_temp": 65.0, "base_vib": 2.5, "base_cur": 12.0},
    {"id": "pump_01",  "name": "泵",   "base_temp": 45.0, "base_vib": 1.8, "base_cur": 8.0},
    {"id": "fan_01",   "name": "风机", "base_temp": 55.0, "base_vib": 3.2, "base_cur": 5.5},
]

# ---------- 判定阈值 ----------
TEMP_ALARM = 80.0
TEMP_HOLD = 12          # 连续 12 条 = 60s
VIB_ALARM = 4.5
VIB_HOLD = 12
CUR_HOLD = 12
GAP_CYCLES = 3

# ---------- 注入参数 ----------
INJECT_PER_TYPE = 10
INJECT_LEN = (12, 20)
LEVELS = ["obvious", "marginal", "short"]
LEVEL_W = [0.7, 0.2, 0.1]
LEVEL_NAME = {"obvious": "明显", "marginal": "临界", "short": "短时"}

SEGMENTS = {"temp": (100, 1000), "vib": (1000, 1900),
            "cur": (1900, 2800), "gap": (2800, 3900)}
KIND_NAME = {"temp": "超温", "vib": "振动超标", "cur": "电流异常", "gap": "数据中断"}


@dataclass
class Row:
    seq: int
    device_id: str
    temp: float | None
    vib: float | None
    cur: float | None


@dataclass
class Event:
    device_id: str
    kind: str
    start: int
    end: int
    level: str = "obvious"


@dataclass
class Alarm:
    device_id: str
    kind: str
    seq: int


def normal_row(seq: int, dev: dict) -> Row:
    return Row(
        seq=seq, device_id=dev["id"],
        temp=round(dev["base_temp"] + random.uniform(-5, 10), 2),
        vib=round(dev["base_vib"] + random.uniform(-0.5, 1.5), 2),
        cur=round(dev["base_cur"] + random.uniform(-1, 2), 2),
    )


def build_series(dev: dict) -> tuple[list[Row], list[Event]]:
    rows = [normal_row(i, dev) for i in range(N_PER_DEVICE)]

    # 真实工况漂移：满负荷时段电流整体上浮到 1.16~1.24 倍（属正常负载变化，不是故障）
    for _ in range(2):
        s = random.randint(20, N_PER_DEVICE - 200)
        for i in range(s, s + random.randint(100, 150)):
            rows[i].cur = round(rows[i].cur * random.uniform(1.16, 1.24), 2)

    events: list[Event] = []
    for kind, (lo, hi) in SEGMENTS.items():
        span = (hi - lo) // INJECT_PER_TYPE
        for k in range(INJECT_PER_TYPE):
            level = random.choices(LEVELS, LEVEL_W)[0]
            length = random.randint(7, 11) if level == "short" else random.randint(13, 20)
            base = lo + k * span
            start = random.randint(base, base + span - length - 1)
            end = start + length - 1
            events.append(Event(dev["id"], kind, start, end, level))

            for i in range(start, end + 1):
                r = rows[i]
                if kind == "temp":
                    r.temp = round(random.uniform(78.5, 82.5) if level == "marginal"
                                   else random.uniform(88, 95), 2)
                elif kind == "vib":
                    r.vib = round(random.uniform(4.3, 4.9) if level == "marginal"
                                  else random.uniform(5.5, 7.0), 2)
                elif kind == "cur":
                    f = (random.uniform(1.28, 1.36) if level == "marginal"
                         else random.uniform(1.45, 1.65))
                    r.cur = round(dev["base_cur"] * f, 2)
                else:  # gap
                    r.temp = r.vib = r.cur = None

    return rows, events


def judge(rows: list[Row], cur_factor: float) -> list[Alarm]:
    alarms: list[Alarm] = []
    cnt = {"temp": 0, "vib": 0, "cur": 0, "gap": 0}
    fired = {"temp": False, "vib": False, "cur": False, "gap": False}
    base_cur = {d["id"]: d["base_cur"] for d in DEVICES}

    for r in rows:
        if r.temp is None:
            cnt["gap"] += 1
            if cnt["gap"] >= GAP_CYCLES and not fired["gap"]:
                alarms.append(Alarm(r.device_id, "gap", r.seq))
                fired["gap"] = True
            continue
        cnt["gap"] = 0
        fired["gap"] = False

        for kind, hit, hold in (
            ("temp", r.temp > TEMP_ALARM, TEMP_HOLD),
            ("vib", r.vib > VIB_ALARM, VIB_HOLD),
            ("cur", r.cur > base_cur[r.device_id] * cur_factor, CUR_HOLD),
        ):
            if hit:
                cnt[kind] += 1
                if cnt[kind] >= hold and not fired[kind]:
                    alarms.append(Alarm(r.device_id, kind, r.seq))
                    fired[kind] = True
            else:
                cnt[kind] = 0
                fired[kind] = False
    return alarms


def evaluate(events: list[Event], alarms: list[Alarm]) -> dict:
    idx = defaultdict(list)
    for a in alarms:
        idx[(a.device_id, a.kind)].append(a)

    tp, fn, used = 0, 0, set()
    lat, by_level = [], defaultdict(lambda: [0, 0])   # [命中, 总数]
    for ev in events:
        by_level[ev.level][1] += 1
        hit = None
        for a in idx.get((ev.device_id, ev.kind), []):
            if id(a) not in used and ev.start <= a.seq <= ev.end + 1:
                hit = a
                break
        if hit:
            used.add(id(hit))
            tp += 1
            by_level[ev.level][0] += 1
            lat.append((hit.seq - ev.start) * SAMPLE_INTERVAL)
        else:
            fn += 1

    return {
        "tp": tp, "fn": fn, "fp": sum(1 for a in alarms if id(a) not in used),
        "total": len(events), "by_level": by_level,
        "avg_lat": sum(lat) / len(lat) if lat else 0.0,
        "max_lat": max(lat) if lat else 0.0,
    }


def run_case(all_rows, all_events, cur_factor: float, label: str) -> None:
    alarms = judge(all_rows, cur_factor)
    res = evaluate(all_events, alarms)
    print(f"\n【{label}】电流阈值 = 额定 × {cur_factor:.2f}")
    print(f"  检出 / 注入      {res['tp']} / {res['total']}"
          f"　召回 {res['tp'] / res['total']:.1%}")
    print(f"  漏报 / 误报      {res['fn']} / {res['fp']} 次")
    print(f"  平均 / 最大延迟  {res['avg_lat']:.0f}s / {res['max_lat']:.0f}s")
    parts = []
    for lv in LEVELS:
        ok, tot = res["by_level"][lv]
        parts.append(f"{LEVEL_NAME[lv]} {ok}/{tot}")
    print("  按工况难度       " + "　".join(parts))


def main() -> None:
    all_rows, all_events = [], []
    for dev in DEVICES:
        rows, evs = build_series(dev)
        all_rows.extend(rows)
        all_events.extend(evs)

    total = len(all_rows)
    print("=" * 62)
    print("告警规则回测 · 工业设备数字孪生原型")
    print("=" * 62)
    print(f"样本总数    {total} 条（{len(DEVICES)} 台 × {N_PER_DEVICE} 条 × {SAMPLE_INTERVAL}s"
          f" = {total / len(DEVICES) * SAMPLE_INTERVAL / 3600:.1f} 小时/台）")
    print(f"注入事件    {len(all_events)} 次（4 类 × {INJECT_PER_TYPE} 次 × {len(DEVICES)} 台）")
    print(f"工况难度    明显 70% / 临界 20% / 短时 10%")
    print(f"判定规则    连续超阈 12 条（60s）触发；中断 3 周期（15s）触发")

    run_case(all_rows, all_events, 1.30, "基准")
    run_case(all_rows, all_events, 1.15, "收紧")
    print("\n" + "=" * 62)


if __name__ == "__main__":
    main()
