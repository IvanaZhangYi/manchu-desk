#!/usr/bin/env python3
"""从 DBLP 抓取新发表的论文，追加到 data/papers.json。

只收录正式发表的会议论文和期刊论文，排除 CoRR（arXiv 预印本）和非论文条目。
只用标准库，无需安装依赖。
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(os.environ.get("DATA_PATH") or Path(__file__).resolve().parent.parent / "data" / "papers.json")
API = "https://dblp.org/search/publ/api"
YEARS_BACK = int(os.environ.get("YEARS_BACK", "0"))   # 0 = 只抓今年；1 = 今年和去年
MAX_NEW = int(os.environ.get("MAX_NEW", "300"))       # 单次最多新增条数，防止首次运行刷屏
SLEEP = float(os.environ.get("SLEEP", "2"))           # 请求间隔（秒），对 DBLP 友好一点

# (检索关键词, 页面里的方向标签)，按需修改
KEYWORDS = [
    ("unsupervised speech recognition", "无监督语音识别"),
    ("speech translation", "语音翻译"),
    ("unsupervised machine translation", "无监督翻译"),
    ("self-supervised speech", "自监督表示"),
    ("phoneme recognition", "音素转写"),
    ("low-resource speech", "多语言语音"),
    ("endangered language speech", "多语言语音"),
]

# (DBLP venue 的正则, 显示名, 类型：会/刊)，按需增删
VENUES = [
    (r"^acl\b", "ACL", "会"), (r"^naacl", "NAACL", "会"), (r"^eacl", "EACL", "会"),
    (r"^emnlp", "EMNLP", "会"), (r"^coling", "COLING", "会"),
    (r"^interspeech", "Interspeech", "会"), (r"^icassp", "ICASSP", "会"),
    (r"^asru", "IEEE ASRU", "会"), (r"^slt\b", "IEEE SLT", "会"),
    (r"^iclr", "ICLR", "会"), (r"^(neurips|nips)", "NeurIPS", "会"),
    (r"^icml", "ICML", "会"), (r"^aaai", "AAAI", "会"),
    (r"^ieee acm trans\. audio speech lang", "IEEE/ACM TASLP", "刊"),
    (r"^trans\. assoc\. comput\. linguistics", "TACL", "刊"),
    (r"^comput\. linguistics", "Computational Linguistics", "刊"),
    (r"^speech commun", "Speech Communication", "刊"),
    (r"^ieee j\. sel\. top", "IEEE JSTSP", "刊"),
    (r"^j\. mach\. learn\. res", "JMLR", "刊"),
]
OK_TYPES = {"Conference and Workshop Papers", "Journal Articles"}


def fetch_json(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "personal-paper-desk/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # 网络波动时重试
            print(f"  请求失败（{i + 1}/{tries}）：{e}", file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def as_list(x):
    return x if isinstance(x, list) else [] if x is None else [x]


def match_venue(venue):
    v = (venue or "").strip().lower()
    if not v or v.startswith("corr"):
        return None
    for pat, name, kind in VENUES:
        if re.search(pat, v):
            return name, kind
    return None


def norm(t):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t.lower()).strip()


def parse(info, topic, today):
    if info.get("type") not in OK_TYPES:
        return None
    venue = (as_list(info.get("venue")) or [""])[0]
    m = match_venue(venue)
    if not m:
        return None
    title = (info.get("title") or "").strip().rstrip(".")
    if not title or title.lower().startswith(("proceedings", "front matter")):
        return None
    names = [re.sub(r"\s\d{4}$", "", a.get("text", "")) for a in as_list((info.get("authors") or {}).get("author"))]
    names = [n for n in names if n]
    authors = (names[0] + (" 等" if len(names) > 1 else "")) if names else "未知"
    link = next((u for u in as_list(info.get("ee")) if str(u).startswith("https://")), "")
    # [标题, 作者, 场所, 年份, 类型, 方向, 经典, 要点, 新增日期, 链接]
    return [title, authors, m[0], int(info["year"]), m[1], topic, 0, "自动抓取，待阅读。", today, link]


def main():
    papers = json.loads(DATA.read_text(encoding="utf8")) if DATA.exists() else []
    seen = {norm(p[0]) for p in papers}
    today = datetime.date.today().isoformat()
    year = datetime.date.today().year
    found, ok = [], 0
    for kw, topic in KEYWORDS:
        for y in range(year - YEARS_BACK, year + 1):
            url = API + "?" + urllib.parse.urlencode({"q": f"{kw} {y}", "h": 1000, "format": "json"})
            print(f"检索：{kw} {y}")
            data = fetch_json(url)
            time.sleep(SLEEP)
            if data is None:
                continue
            ok += 1
            for hit in as_list(((data.get("result") or {}).get("hits") or {}).get("hit")):
                info = hit.get("info") or {}
                if str(info.get("year")) != str(y):
                    continue
                p = parse(info, topic, today)
                if p and norm(p[0]) not in seen:
                    seen.add(norm(p[0]))
                    found.append(p)
    if ok == 0:
        print("所有请求都失败了，本次不更新。", file=sys.stderr)
        sys.exit(1)
    found = found[:MAX_NEW]
    if found:
        papers.extend(found)  # 追加到末尾，保证网页里“收藏”的序号不变
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in papers) + "\n]\n", encoding="utf8")
    print(f"完成：新增 {len(found)} 篇，共 {len(papers)} 篇。")


if __name__ == "__main__":
    main()
