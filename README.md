# 静键输入法 · 热词表（自动轮换）

一个仓库搞定"每两周换一批新词"，给静键输入法的联网版订阅用。

- `hotwords.tsv` —— 唯一被 App 下载的文件，**行数恒定**（核心 200 + 在役 3×70 = 410 行、约 11 KB），不随年份膨胀
- 每次运行：**引入 70 条 → 最老的一批 70 条整批退役**，文件永远这么大
- 逻辑跑在 GitHub Actions 上，手机只在到期时拉这 11 KB

## 五步部署

```bash
# 1. 在 GitHub 新建一个 Public 仓库，比如 quietkeys-wordlist
# 2. 把本目录推上去（默认分支 main）
git init
git add .
git commit -m "init"
git branch -M main
git remote add origin https://github.com/<你的用户名>/quietkeys-wordlist.git
git push -u origin main
```

3. **Settings → Actions → General → Workflow permissions** 选 **Read and write permissions**，保存。
   少了这步，Action 能跑但推不回去。
4. **Actions → 更新热词表 → Run workflow** 手动跑一次，确认变绿、`hotwords.tsv` 有新提交。
5. 订阅地址：

```
https://raw.githubusercontent.com/<用户名>/quietkeys-wordlist/main/hotwords.tsv
```

> 仓库必须 **Public**，否则 `raw.githubusercontent.com` 匿名拉取返回 404。

## 填进输入法

设置 → 热词定期更新：

| 字段 | 填什么 |
|---|---|
| 词表地址 | 上面那个 raw 链接 |
| SHA-256 校验值 | **留空** |
| 更新间隔 | `14` |
| 启用自动更新 | 打开 |

校验值必须留空：表每两周变一次，哈希跟着变，钉死哈希等于每两周手工改设置。留空时 App 仍然强制 https、只 GET、最多 3 跳、1 MiB 上限，只是不再比对内容哈希——信任锚变成"你自己那个仓库地址"。想核对时打开 `hotwords.sha256` 手动比一眼即可。

## 它怎么变

```
data/core.tsv    200 条常驻核心（内卷、破防、大模型…），永不清理
data/pool.tsv    候选池（现在 418 条），用一条少一条，fetch.py 会补
data/state.json  记账：哪几批在役、哪些词用过、跑到第几批
hotwords.tsv     每次重建 = core + 最近 3 批
```

```
第 4 次：  core 200  [B002 70] [B003 70] [B004 70]   ← B001 退役，B005 入役
```

退役的词回池子而不是删掉；挑词优先用"没上过场"的，池子干了才回收老的，所以长期是轮转，不会把词用光。

## 想加自己的新梗

往 `data/inbox.tsv` 加一行一个词，push 后 Action 立刻触发一次（workflow 里配了 `push` 触发），几十秒后进表，优先级最高：

```
谷子
赛博对账
```

优先级：`inbox`（你投喂）> `expert`（人工整理）> `tech`（THUOCL 兜底）> `extra`（自定义外部源）。

## 调参

改 `.github/workflows/update-wordlist.yml` 的环境变量：

| 变量 | 默认 | 作用 |
|---|---|---|
| `BATCH_SIZE` | 70 | 每批多少条 |
| `KEEP_BATCHES` | 3 | 同时保留几批 |
| `TECH_PER_RUN` | 60 | 每次最多补多少条 IT 词 |
| `TECH_MIN_DF` | 5000 | THUOCL 词频门槛，调高更保守 |

总行数 ≈ `200 + BATCH_SIZE × KEEP_BATCHES`。App 上限是 20000 行 / 1 MiB，`build.py` 超限会自己拒绝写出。

## 词从哪来

| 来源 | 许可 | 用途 |
|---|---|---|
| `rime-pinyin-simp` | Apache-2.0 | 只用来**去重 + 挡生僻字**（判断内置有没有、字打不打得出来） |
| `THUOCL`（清华开放中文词库，IT 类） | 免费商用，注明引用 | 兜底补位，编程/技术术语 |
| `core.tsv` / `pool.tsv` | 本项目自有 | 人工整理的流行语、AI、商业、财经、健康、教育词 |
| `inbox.tsv` | 你自己的 | 刷到的新梗 |

**为什么不去抓热搜/爬词库**——实测过，都不干净：

- `jieba` 词表里"内置没有"的那部分，几乎全是金庸人名和湖北地名（马朝旭、石首、监利、元大都）；
- `rime-ice` 权重最高的残留是论坛抓取物（收藏本页、超级版主、发表于、点券）；
- 微博/抖音热搜没有免费公开接口，爬取既违规也拿不到稳定数据。

所以自动源只留中性、可商用的 THUOCL IT 类，且优先级垫底——前几批全是人工词，等池子用薄了才轮到它补位。真要"这个月的梗"，靠 `inbox.tsv` 一行一个词最靠谱。

抓取只用 GET 公开静态文件，不登录、不带 Cookie、不碰用户数据；任何一步失败都降级为"用现有词池"，不会把定时任务跑红。

## 常见坑

- **cron 会延迟**：GitHub 高峰期晚几十分钟到几小时，正常的。
- **60 天无活动会停用 schedule**：本工作流每两周自己提交一次，刚好续命。
- **raw 有缓存**：新提交后几分钟才生效，别怀疑 Action 挂了。
- **分支名**：地址里的 `main` 要和默认分支一致，用 `master` 就改掉。
- 手机端只在"距上次更新超过 14 天"且打开键盘时才拉一次，不后台常驻、不定时唤醒。
