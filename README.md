# 轻盈 Skill (`qingying-skill`)

用 AI 做项目久了，文件夹里会攒一堆废稿和过时规矩。AI 干活前翻半天，还老照着旧要求办事。

这个 Skill 就是拿来收拾这个的。丢进去先扫一遍，哪儿占地方，哪条规矩过期，或者哪个脚本早删了还在喊它跑，都会给你列出来。改东西之前会先把旧版另存一份，你确认了才动。改完拉张对照表，文件少了多少，清掉了几个错，一眼看明白。改完不顺手，把备份拷回来就行。

![轻盈 Skill 实测前后对比输出](assets/demo_compare.jpg)

## 实测案例（真实瘦身数据）

刚拿它扫了我自己跑了两周的 AI 账号工作区：

| 指标 | 清理前 | 清理后 |
| :--- | :--- | :--- |
| 规则 / Skill 体积 | 9,067 B（74 行） | 4,088 B（41 行，-54.9%） |
| 死脚本引用 | 2 个 | 0 个 |
| 过期冲突指令 | 17 处 | 0 处 |
| 现行核心工具命中 | 0 / 5 | 5 / 5 |
| 工作区历史冗余归档 | 1,873 个废文件 | 985 MB 已移入归档隔离 |

## 目录结构

```text
qingying-skill/
├── SKILL.md                  # 4 步瘦身工作流（≤65 行，开箱即用）
├── scripts/
│   └── qingying_audit.py     # 零依赖 Python 3 体检脚本（scan / audit / compare）
├── assets/
│   └── demo_compare.jpg      # 真实 compare 输出效果图
├── LICENSE                   # MIT
└── README.md
```

## 快速开始（Python 3.9+，无需安装任何第三方库）

```bash
# 1. 扫项目里最胖的目录和超重规则文档
python3 scripts/qingying_audit.py scan --root /path/to/your-project --top 10

# 2. 给单个 SKILL.md 或规则文件做体检
python3 scripts/qingying_audit.py audit \
  --file /path/to/SKILL.md \
  --root /path/to/your-project \
  --stale "旧账号名,已停用脚本.py,旧手册" \
  --core "AGENTS.md,preflight.py,ledger.csv"

# 3. 改完跑一次真实前后对比
python3 scripts/qingying_audit.py compare \
  --old /path/to/SKILL.md.bak \
  --new /path/to/SKILL.md \
  --root /path/to/your-project \
  --stale "旧账号名,已停用脚本.py,旧手册" \
  --core "AGENTS.md,preflight.py,ledger.csv"
```

## 开源与安全提醒

本仓库不包含任何 API Key、Token 或本机私有路径。你在自己项目里跑完想发截图分享前，记得检查路径和账号信息是否已脱敏。

MIT License © 2026 LydiaNotesAI
