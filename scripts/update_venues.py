#!/usr/bin/env python3
"""每天从公开的社区数据（ccfddl/ccf-deadlines）同步会议截稿日期到 data/venues.json。

只更新 venues.json 里带有 "ccf" 和 "ccfid" 字段的条目的 deadline / commit 状态，
其余条目（研讨会、期刊、IWSLT、ASLI 等）保持人工维护。
需要 PyYAML：pip install pyyaml
"""
import datetime
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("缺少 PyYAML，请先运行：pip install pyyaml")

DATA = Path(os.environ.get("VENUES_PATH") or Path(__file__).resolve().parent.parent / "data" / "venues.json")
BASE = "https://raw.githubusercontent.com/ccfddl/ccf-deadlines/main/conference/"
DT = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def fetch_yaml(path):
    try:
        req = urllib.request.Request(BASE + path + ".yml", headers={"User-Agent": "personal-paper-desk/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return yaml.safe_load(r.read().decode("utf8"))
    except Exception as e:
        print(f"  获取失败：{path}：{e}", file=sys.stderr)
        return None


def tz_hours(tz):
    tz = str(tz or "UTC+0").strip()
    if tz.lower() == "aoe":
        return -12
    m = re.match(r"UTC([+-]\d+)", tz, re.I)
    return int(m.group(1)) if m else 0


def parse_entries(timeline, tz):
    """返回 [(utc时刻, AoE日期, 原始字符串, 是否commit)]。AoE 日期 = UTC 时刻减 12 小时后的日期。"""
    out = []
    off = tz_hours(tz)
    for e in timeline or []:
        s = str(e.get("deadline") or "")
        if not DT.match(s):
            continue  # TBD 等
        utc = datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S") - datetime.timedelta(hours=off)
        aoe = (utc - datetime.timedelta(hours=12)).date().isoformat()
        out.append((utc, aoe, s, "commit" in str(e.get("comment") or "").lower()))
    return out


def pick(entries, now):
    subs = [x for x in entries if not x[3]]
    coms = [x for x in entries if x[3]]
    fut_s = [x for x in subs if x[0] > now]
    fut_c = [x for x in coms if x[0] > now]
    if fut_s:
        return min(fut_s), False
    if fut_c:
        return min(fut_c), True
    if subs:
        return max(subs), False
    if coms:
        return max(coms), False
    return None, False


def main():
    d = json.loads(DATA.read_text(encoding="utf8"))
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()  # 北京时间
    ok = changed = 0
    cache = {}
    for v in d["items"]:
        if not v.get("ccf") or not v.get("ccfid"):
            continue
        if v["ccf"] not in cache:
            cache[v["ccf"]] = fetch_yaml(v["ccf"])
        data = cache[v["ccf"]]
        if not data:
            continue
        conf = next((c for c in data[0].get("confs", []) if c.get("id") == v["ccfid"]), None)
        entry, is_commit = pick(parse_entries(conf.get("timeline"), conf.get("timezone")), now) if conf else (None, False)
        if not entry:
            print(f"  {v['name']}：社区数据里还没有确定的日期，保持原样")
            continue
        ok += 1
        _, aoe, raw, _ = entry
        old = v.get("deadline")
        auto = v.get("auto") or {}
        if old and old != aoe:
            auto["changedOn"], auto["prev"] = today, old
            changed += 1
            print(f"  ⚠ {v['name']}：截稿日期变化 {old} → {aoe}")
        v["deadline"] = aoe
        if is_commit:
            v["commit"] = True
        else:
            v.pop("commit", None)
        v.pop("tbd", None)
        auto.update({"source": "ccfddl", "synced": today, "raw": f"{raw} {conf.get('timezone', '')}".strip()})
        v["auto"] = auto
        print(f"  ✓ {v['name']}：{aoe}{'（commit）' if is_commit else ''}")
    if ok == 0 and cache:
        print("没有任何条目同步成功，本次不更新。", file=sys.stderr)
        sys.exit(1)
    if ok:
        d["synced"] = today
        DATA.write_text(json.dumps(d, ensure_ascii=False, indent=0) + "\n", encoding="utf8")
    print(f"完成：同步 {ok} 项，其中 {changed} 项日期有变化。")


if __name__ == "__main__":
    main()
