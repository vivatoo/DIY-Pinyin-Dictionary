# -*- coding: utf-8 -*-
"""静键输入法 · 热词表公共工具：拼音注音、格式校验、内置词库读取。

只依赖标准库 + pypinyin；不读任何个人数据，不访问除公开词库以外的地址。
"""
import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
WORK = os.path.join(ROOT, ".work")  # 缓存目录，已在 .gitignore 里

RIME_URL = "https://raw.githubusercontent.com/rime/rime-pinyin-simp/master/pinyin_simp.dict.yaml"
RIME_CACHE = os.path.join(WORK, "pinyin_simp.dict.yaml")

HAN_RE = re.compile(r"^[\u4e00-\u9fff]+$")
SYL_RE = re.compile(r"^[a-z]{1,6}$")

MAX_SYLLABLES = 8
MAX_KEY = 18
MAX_WORD = 8
MAX_BYTES = 1024 * 1024
MAX_LINES = 20000


def fetch_text(url, timeout=40, retries=3):
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QuietKeys-Wordlist/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last


def load_builtin():
    """读取内置词库（与 App assets/dict/pinyin.tsv 同源）。

    返回 (词 -> 权重, 单字集合)。单字集合用来挡掉 IME 打不出来的生僻字。
    """
    os.makedirs(WORK, exist_ok=True)
    if not os.path.exists(RIME_CACHE):
        with open(RIME_CACHE, "w", encoding="utf-8") as f:
            f.write(fetch_text(RIME_URL))
    with open(RIME_CACHE, encoding="utf-8") as f:
        lines = f.read().splitlines()

    words = {}
    started = False
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if not started:
            if s == "...":
                started = True
            continue
        t = re.split(r"\t+", s)
        if len(t) < 2:
            continue
        try:
            freq = int(t[2]) if len(t) > 2 and t[2].strip() else 1
        except ValueError:
            freq = 1
        words[t[0]] = freq
    chars = {w for w in words if len(w) == 1}
    return words, chars


def pinyin_key(word):
    """返回空格分音节的拼音串；不合规返回 None。ü 统一写 v，lue/nue 归一为 lve/nve。"""
    from pypinyin import lazy_pinyin, Style

    try:
        raws = lazy_pinyin(word, style=Style.NORMAL, errors=lambda x: "?")
    except Exception:  # noqa: BLE001
        return None
    sylls = []
    for s in raws:
        s = s.lower().replace("ü", "v")
        if s == "lue":
            s = "lve"
        elif s == "nue":
            s = "nve"
        if not SYL_RE.match(s):
            return None
        sylls.append(s)
    if len(sylls) > MAX_SYLLABLES:
        return None
    key = " ".join(sylls)
    if len("".join(sylls)) > MAX_KEY:
        return None
    return key


def is_word(word, chars=None):
    """词本身是否可入表：纯汉字、1-8 字、字都在内置单字集合里。"""
    if not word or len(word) > MAX_WORD or not HAN_RE.match(word):
        return False
    if chars is not None and any(ch not in chars for ch in word):
        return False
    return True


def render(key, word, weight):
    return f"{key}\t{word}\t{int(weight)}"
