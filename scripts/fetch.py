# -*- coding: utf-8 -*-
"""往候选池里补词（只"送料"，定稿权在优先级，见 build.py）。

为什么不用"抓热搜/爬词库"那一套：
  - jieba 词表的尾部实测全是金庸人名和湖北地名（马朝旭、石首、监利…）；
  - rime-ice 的尾部是论坛抓取残留（收藏本页、超级版主、发表于…）；
  - 微博/抖音热搜没有免费的公开接口，爬取既违规也拿不到稳定数据。
所以自动源只留一个中性、可再分发的 THUOCL IT 类（编程术语，无政治、无品牌为主），
而且优先级排在人工词之后，只在前面的词用光时补位。

来源优先级：inbox(0) > expert(1) > tech(2) > extra(3)
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

# THUOCL（清华大学开放中文词库）· 可直接商用，需注明使用
TECH_URL = "https://raw.githubusercontent.com/thunlp/THUOCL/master/data/THUOCL_IT.txt"
PER_RUN = int(os.environ.get("TECH_PER_RUN", "60"))
MIN_DF = int(os.environ.get("TECH_MIN_DF", "5000"))

FUNC = set("的了着过吗呢吧啊呀哦啦嘛哇么呗")
STOP = ("一个", "一些", "一种", "这个", "那个", "什么", "怎样", "如何", "可以",
        "我们", "你们", "他们", "时候", "方面", "问题", "情况", "东西", "地方",
        "这里", "那里", "怎么", "自己", "大家", "别人", "以后", "之前")

POOL = os.path.join(common.DATA, "pool.tsv")
CORE = os.path.join(common.DATA, "core.tsv")
INBOX = os.path.join(common.DATA, "inbox.tsv")
BLOCK = os.path.join(common.DATA, "blocklist.txt")


def read_pool():
    rows = []
    if not os.path.exists(POOL):
        return rows
    with open(POOL, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if not s.strip() or s.startswith("#"):
                continue
            t = s.split("\t")
            if len(t) < 2:
                continue
            while len(t) < 4:
                t.append("")
            rows.append(t[:4])
    return rows


def read_words(path):
    out = set()
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                out.add(s.split("\t")[0].strip())
    return out


def main():
    today = datetime.date.today().isoformat()
    builtin, chars = common.load_builtin()
    pool = read_pool()
    blocked = read_words(BLOCK)
    known = {r[0] for r in pool} | read_words(CORE) | blocked
    added = []

    def accept(word, source, weight):
        if not common.is_word(word, chars) or word in builtin or word in known:
            return False  # noqa: TRY300
        if common.pinyin_key(word) is None:
            return False
        known.add(word)
        added.append([word, source, today, str(weight)])
        return True

    # 1) 自己投喂的新梗：优先级最高
    for w in read_words(INBOX):
        accept(w, "inbox", 0)

    # 2) THUOCL IT：只做兜底
    try:
        txt = common.fetch_text(TECH_URL)
        cands = []
        for line in txt.splitlines():
            t = line.split("\t")
            if len(t) < 2:
                continue
            w = t[0].strip()
            try:
                df = int(t[1].strip())
            except ValueError:
                continue
            if df < MIN_DF or not (2 <= len(w) <= 4):
                continue
            if any(c in FUNC for c in w) or any(s in w for s in STOP):
                continue
            if w in builtin or w in known:
                continue
            cands.append((df, w))
        cands.sort(key=lambda x: (-x[0], x[1]))
        n = 0
        for df, w in cands:
            if n >= PER_RUN:
                break
            if accept(w, "tech", df):
                n += 1
        print(f"[fetch] THUOCL IT 可用候选 {len(cands)} 条，补给 {n} 条")
    except Exception as exc:  # noqa: BLE001
        print(f"[fetch] THUOCL 拉取失败，用现有词池继续：{exc}")

    # 3) 额外词表（可选）
    for url in [u.strip() for u in os.environ.get("EXTRA_WORDLIST_URLS", "").split(",") if u.strip()]:
        try:
            n = 0
            for line in common.fetch_text(url).splitlines():
                w = line.strip().split("\t")[0].split(" ")[0].strip()
                if w and not w.startswith("#") and accept(w, "extra", 0):
                    n += 1
            print(f"[fetch] extra {url} 补给 {n} 条")
        except Exception as exc:  # noqa: BLE001
            print(f"[fetch] extra 拉取失败 {url}：{exc}")

    if not added:
        print("[fetch] 没有新词可补，词池不变")
        return

    with open(POOL, "w", encoding="utf-8") as f:
        f.write("# 候选池：词\t来源\t入池日期\t参考词频（build.py 按来源优先级挑词）\n")
        f.write("# 来源：inbox 自己投喂 / expert 人工整理 / tech THUOCL 兜底 / extra 自定义\n")
        for r in pool:
            f.write("\t".join(r) + "\n")
        for r in added:
            f.write("\t".join(r) + "\n")
    print(f"[fetch] 本次入池 {len(added)} 条，词池共 {len(pool) + len(added)} 条")


if __name__ == "__main__":
    main()
