#!/usr/bin/env python3
"""从 OpenAlex 抓取新发表的论文，追加到 data/papers.json。

只收录来源在白名单内的正式发表论文（会议/期刊），排除 arXiv 等预印本仓库。
只用标准库，无需安装依赖。
OpenAlex 自 2026-02-13 起需要免费 API Key（没有 Key 时每天只有 100 次额度，
本脚本每次约 7 次请求，也够用）。Key 在 https://openalex.org/settings/api 免费获取。
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CN = datetime.timezone(datetime.timedelta(hours=8))
DATA = Path(os.environ.get("DATA_PATH") or Path(__file__).resolve().parent.parent / "data" / "papers.json")
API = "https://api.openalex.org/works"
KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
MAILTO = os.environ.get("OPENALEX_MAILTO", "").strip()
DAYS_BACK = int(os.environ.get("DAYS_BACK", "90"))   # 回溯天数；首次想多抓一些可设 365
MAX_NEW = int(os.environ.get("MAX_NEW", "300"))      # 单次最多新增条数
SLEEP = float(os.environ.get("SLEEP", "1"))

# (检索短语, 页面里的方向标签)，按需修改
KEYWORDS = [
    ("unsupervised speech recognition", "无监督语音识别"),
    ("speech translation", "语音翻译"),
    ("unsupervised machine translation", "无监督翻译"),
    ("self-supervised speech", "自监督表示"),
    ("phoneme recognition", "音素转写"),
    ("low-resource speech", "多语言语音"),
    ("endangered language", "多语言语音"),
]

# (来源名称的正则（小写匹配）, 显示名, 类型：会/刊)，越具体的越靠前
VENUES = [
    (r"findings.*emnlp|empirical methods in natural language processing", "EMNLP", "会"),
    (r"findings.*naacl|north american chapter of the association", "NAACL", "会"),
    (r"findings.*eacl|european chapter of the association", "EACL", "会"),
    (r"annual meeting of the association for computational linguistics|findings of the association for computational linguistics", "ACL", "会"),
    (r"international conference on computational linguistics|^coling", "COLING", "会"),
    (r"spoken language translation", "IWSLT", "会"),
    (r"interspeech", "Interspeech", "会"),
    (r"icassp|conference on acoustics, speech,? and signal processing", "ICASSP", "会"),
    (r"speech and language intelligence|audio, speech,? and language intelligence|\basli\b", "IEEE ASLI", "会"),
    (r"automatic speech recognition and understanding", "IEEE ASRU", "会"),
    (r"spoken language technology workshop", "IEEE SLT", "会"),
    (r"international conference on learning representations|^iclr", "ICLR", "会"),
    (r"neural information processing systems|^neurips", "NeurIPS", "会"),
    (r"international conference on machine learning(?! and)", "ICML", "会"),
    (r"aaai conference on artificial intelligence", "AAAI", "会"),
    (r"transactions on audio, speech,? and language processing", "IEEE/ACM TASLP", "刊"),
    (r"^transactions of the association for computational linguistics", "TACL", "刊"),
    (r"^computational linguistics$", "Computational Linguistics", "刊"),
    (r"^speech communication", "Speech Communication", "刊"),
    (r"journal of selected topics in signal processing", "IEEE JSTSP", "刊"),
    (r"^journal of machine learning research", "JMLR", "刊"),
]
BAD_TYPES = {"preprint", "dataset", "paratext", "peer-review", "erratum", "retraction", "editorial", "letter"}


LAST_ERR = ""


def fetch_json(url, tries=3):
    global LAST_ERR
    for i in range(tries):
        try:
            headers = {"User-Agent": "personal-paper-desk/1.0" + (f" (mailto:{MAILTO})" if MAILTO else "")}
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            LAST_ERR = f"HTTP {e.code}"
            print(f"  请求失败（{i + 1}/{tries}）：HTTP {e.code} {e.read()[:200]!r}", file=sys.stderr)
        except Exception as e:
            LAST_ERR = str(e)[:120]
            print(f"  请求失败（{i + 1}/{tries}）：{e}", file=sys.stderr)
        time.sleep(3 * (i + 1))
    return None


def match_venue(name):
    v = (name or "").strip().lower()
    for pat, disp, kind in VENUES:
        if re.search(pat, v):
            return disp, kind
    return None


def norm(t):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t.lower()).strip()


CUES = re.compile(r"\b(we (propose|introduce|present|develop|show|find|demonstrate)|novel|new (method|approach|framework|model)|outperform\w*|state-of-the-art|first)\b", re.I)


def hint(w):
    """从摘要里挑出含“提出/新方法/优于”等线索词的句子，作为创新点线索（原文节选，非总结）。"""
    inv = w.get("abstract_inverted_index") or {}
    words = sorted((i, wd) for wd, idxs in inv.items() for i in idxs)
    sents = re.split(r"(?<=[.!?])\s+", " ".join(wd for _, wd in words))
    return " ".join([s for s in sents if CUES.search(s)][:2])[:400]


def parse(w, topic, today):
    if w.get("is_paratext") or w.get("type") in BAD_TYPES:
        return None
    src = (w.get("primary_location") or {}).get("source") or {}
    name = src.get("display_name") or ""
    if src.get("type") == "repository" or "arxiv" in name.lower():
        return None
    m = match_venue(name)
    title = (w.get("display_name") or w.get("title") or "").strip().rstrip(".")
    if not m or not title or not w.get("publication_year"):
        return None
    names = [((a or {}).get("author") or {}).get("display_name") for a in w.get("authorships") or []]
    names = [n for n in names if n]
    authors = (names[0] + (" 等" if len(names) > 1 else "")) if names else "未知"
    link = next((u for u in (w.get("doi"), (w.get("primary_location") or {}).get("landing_page_url")) if u and u.startswith("https://")), "")
    # [标题, 作者, 场所, 年份, 类型, 方向, 经典, 要点, 新增日期, 链接, 创新点线索]
    return [title, authors, m[0], int(w["publication_year"]), m[1], topic, 0, "自动抓取，待阅读。", today, link, hint(w)]


def write_status(st):
    (DATA.parent / "status.json").write_text(json.dumps(st, ensure_ascii=False, indent=0) + "\n", encoding="utf8")


def main():
    papers = json.loads(DATA.read_text(encoding="utf8")) if DATA.exists() else []
    seen = {norm(p[0]) for p in papers}
    status = {"lastRun": datetime.datetime.now(CN).strftime("%Y-%m-%d %H:%M"), "keySet": bool(KEY), "ok": False, "new": 0, "total": len(papers), "queriesOk": 0, "queriesFail": 0, "error": ""}
    today = datetime.datetime.now(CN).date()  # 用北京时间，GitHub 服务器默认是 UTC，比北京晚 8 小时
    since = (today - datetime.timedelta(days=DAYS_BACK)).isoformat()
    found, ok, fail = [], 0, 0
    for kw, topic in KEYWORDS:
        params = {
            "search": f'"{kw}"',
            "filter": f"from_publication_date:{since}",
            "sort": "publication_date:desc",
            "per-page": 200,
            "select": "display_name,publication_year,doi,type,is_paratext,primary_location,authorships,abstract_inverted_index",
        }
        if KEY:
            params["api_key"] = KEY
        if MAILTO:
            params["mailto"] = MAILTO
        print(f"检索：{kw}")
        data = fetch_json(API + "?" + urllib.parse.urlencode(params))
        time.sleep(SLEEP)
        if data is None:
            fail += 1
            continue
        ok += 1
        for w in data.get("results") or []:
            p = parse(w, topic, today.isoformat())
            if p and norm(p[0]) not in seen:
                seen.add(norm(p[0]))
                found.append(p)
    status.update(queriesOk=ok, queriesFail=fail, error=LAST_ERR if fail else "")
    if ok == 0:
        write_status(status)
        print("所有请求都失败了，本次不更新。", file=sys.stderr)
        sys.exit(1)
    found = found[:MAX_NEW]
    if found:
        papers.extend(found)  # 追加到末尾，保证网页里“收藏”的序号不变
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in papers) + "\n]\n", encoding="utf8")
    status.update(ok=True, new=len(found), total=len(papers))
    write_status(status)
    print(f"完成：新增 {len(found)} 篇，共 {len(papers)} 篇。")


if __name__ == "__main__":
    main()
