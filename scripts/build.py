# -*- coding: utf-8 -*-
"""生成 hotwords.tsv：常驻核心 + 最近 N 批轮换词。

规则（这决定了"文件永远不大、每两周换一批"）：
  - core.tsv      常驻核心，永远在表里，不会被清理
  - 轮换          每次运行从 pool.tsv 里挑 BATCH_SIZE 条新词入役，
                  超过 KEEP_BATCHES 批时，最老的一批整批退役、让位给新的一批
  - 所以文件行数恒定 ≈ core + BATCH_SIZE * KEEP_BATCHES，不随时间膨胀
"""
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "70"))
KEEP_BATCHES = int(os.environ.get("KEEP_BATCHES", "3"))

CORE = os.path.join(common.DATA, "core.tsv")
POOL = os.path.join(common.DATA, "pool.tsv")
STATE = os.path.join(common.DATA, "state.json")
OUT = os.path.join(common.ROOT, "hotwords.tsv")
SUM = os.path.join(common.ROOT, "hotwords.sha256")

PRIORITY = {"inbox": 0, "expert": 1, "tech": 2, "extra": 3}


def read_tsv(path, min_fields=2):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if not s.strip() or s.startswith("#"):
                continue
            t = s.split("\t")
            if len(t) >= min_fields:
                rows.append(t)
    return rows


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"version": 1, "seq": 0, "batches": [], "used": []}


def main():
    builtin, chars = common.load_builtin()
    state = load_state()
    batches = state.get("batches", [])[-KEEP_BATCHES:]
    used = set(state.get("used", []))

    core = []
    core_set = set()
    for t in read_tsv(CORE):
        w = t[0].strip()
        if not common.is_word(w, chars) or w in builtin or w in core_set:
            continue
        key = common.pinyin_key(w)
        if key is None:
            continue
        try:
            weight = int(t[1]) if len(t) > 1 and t[1].strip() else 8000
        except ValueError:
            weight = 8000
        core.append((key, w, weight))
        core_set.add(w)

    in_service = core_set | {w for b in batches for w in b["words"]}
    pool = read_tsv(POOL, min_fields=3)
    cands = []
    for idx, t in enumerate(pool):
        w = t[0].strip()
        src = t[1].strip() or "jieba"
        if w in in_service or not common.is_word(w, chars) or w in builtin:
            continue
        key = common.pinyin_key(w)
        if key is None:
            continue
        try:
            freq = int(t[3]) if len(t) > 3 and t[3].strip() else 0
        except (ValueError, IndexError):
            freq = 0
        cands.append((PRIORITY.get(src, 9), -idx, w, key, w in used))

    # 先按来源优先级，再按"入池越新越先上"；没用过的词优先，不够数才回收已退役的词
    cands.sort(key=lambda x: (x[4], x[0], x[1], x[2]))
    fresh = cands[:BATCH_SIZE]

    if fresh:
        today = datetime.date.today().isoformat()
        seq = int(state.get("seq", 0)) + 1
        state["seq"] = seq
        batches.append({
            "id": f"B{seq:03d}-{today}",
            "date": today,
            "words": [c[2] for c in fresh],
        })
        batches = batches[-KEEP_BATCHES:]
        used |= {c[2] for c in fresh}

    # 输出：核心按权重降序，批次从新到旧
    lines = [
        "# 静键输入法热词表 · 由 GitHub Actions 自动生成，请勿手工编辑",
        f"# 生成于 {datetime.date.today().isoformat()} · 核心 {len(core)} 条 + 轮换 {len(batches)}×{BATCH_SIZE} 条",
        "# 格式：拼音(空格分音节)<TAB>词语<TAB>权重",
    ]
    body = [(k, w, wt) for k, w, wt in sorted(core, key=lambda x: (-x[2], x[1]))]
    for age, b in enumerate(reversed(batches)):
        base = 7300 - age * 200
        for pos, w in enumerate(b["words"]):
            key = common.pinyin_key(w)
            if key is None:
                continue
            body.append((key, w, base - pos * 6))
    lines += [common.render(k, w, wt) for k, w, wt in body]

    data = ("\n".join(lines) + "\n").encode("utf-8")
    if len(body) > common.MAX_LINES or len(data) > common.MAX_BYTES:
        sys.exit(f"拒绝写出：{len(body)} 行 / {len(data)} 字节，超出 App 上限")

    with open(OUT, "wb") as f:
        f.write(data)
    digest = hashlib.sha256(data).hexdigest()
    with open(SUM, "w", encoding="utf-8") as f:
        f.write(f"{digest}  hotwords.tsv\n")

    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "seq": state.get("seq", 0), "batches": batches,
                   "used": sorted(used)}, f,
                  ensure_ascii=False, indent=1)

    print(f"[build] 写出 {len(body)} 行 / {len(data) / 1024:.1f} KB")
    print(f"[build] 核心 {len(core)} 条，在役批次 {len(batches)} 个")
    for b in batches:
        print(f"        {b['id']} {b['date']} {len(b['words'])} 词：{'、'.join(b['words'][:8])}…")
    print(f"[build] SHA-256 {digest}")


if __name__ == "__main__":
    main()
