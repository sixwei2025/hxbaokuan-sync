<div align="center">

<img src="assets/showcase/hero-banner.jpg" alt="汇芯爆款桌面端连接器 hxbaokuan-sync — WorkBuddy / Claude Code / Codex 一键直连本地内容获客工作台" width="100%" />

# 汇芯爆款桌面端连接器（WorkBuddy / AI 助手专用）
### `hxbaokuan-sync` · 让本地 AI 智能体做完视频与长文，零暗号自动归档进桌面工作台

[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Specification-C8102E?style=flat-square)](https://agentskills.io)
[![Runtime](https://img.shields.io/badge/Runtime-Python%203%20%C2%B7%20Zero%20Deps-18181B?style=flat-square)](#二一句话快速开始)
[![Platforms](https://img.shields.io/badge/Sync-Video%20%C2%B7%20Article%20%C2%B7%20Tasks-B45309?style=flat-square)](#三流水线架构与自动分流规则)
[![License](https://img.shields.io/badge/License-MIT-059669?style=flat-square)](LICENSE)

> 🔴 **作者：袁六伟 · 台州汇芯**｜一人 AI 公司创业者，学员 7000+，客户 100+，得到 / 华为分享老师  
> 📮 更多 AI 工具实测与自动化实战，关注 **公众号 / 视频号：袁六伟** ｜ 桌面端官网：**[hxbaokuan.com](https://hxbaokuan.com)**

**打通「本地 AI 写稿出片」与「可视化审片 + 多平台一键分发」的最后一公里。**  
如果你已经在电脑上用 **WorkBuddy、Claude Code、Codex 或 Antigravity** 创作内容，装上这个零依赖开源连接器，AI 每做好一条 16:9 原声视频或一篇爆款文章，就会自动带着标题、短标题、简介、标签与封面归档到 [**汇芯爆款桌面端**](https://hxbaokuan.com)（支持 macOS / Windows / Linux），无需手动来回复制粘贴。

```bash
# 方式 A：通过 skills CLI 一键安装（推荐）
npx skills add sixwei2025/hxbaokuan-sync

# 方式 B：克隆仓库
git clone https://github.com/sixwei2025/hxbaokuan-sync.git
```

[为什么需要它](#一痛点与正反对比表) · [快速开始](#二一句话快速开始) · [流水线与自动分流](#三流水线架构与自动分流规则) · [核心亮点](#四为什么坚持本地解耦架构) · [仓库结构与边界](#五仓库目录结构与诚实边界)

</div>

## 版本记录

当前版本：`v1.0.0` · 2026-12-07  
完整变化记录见 [CHANGELOG.md](CHANGELOG.md)。

---

## 新手安装：把链接发给 AI

打开 **WorkBuddy、Codex、Claude Code** 或其他支持技能安装的 AI 智能体，把下面这段话直接发到对话框，让它帮你安装：

```text
帮我安装这个仓库里的技能：
https://github.com/sixwei2025/hxbaokuan-sync
```

不需要自己先敲安装命令，按 AI 的提示完成即可。安装后可以接着问：“这个技能怎么用？帮我检查本地汇芯爆款桌面端是否连通。”

> 说明：本仓库提供的是 **Agent 连接器 Skill**（MIT 免费开源）；配套的可视化桌面工作台（支持 6 大平台本地隔离保活一键直发与数据复盘）需另行从官网 [https://hxbaokuan.com](https://hxbaokuan.com) 下载安装。

---

## 一、痛点与正反对比表

| 对比维度 | 传统手工来回搬运 | 装上 `hxbaokuan-sync` + 汇芯爆款桌面端 |
| :--- | :--- | :--- |
| **AI 做好成品后** | 自己在文件夹翻 `.mp4`、`.md` 和配图，逐个找出来 | **AI 完工即自动归档**：视频进「视频中心」，文章进「文章中心」 |
| **配图与封面兼容** | 本地相对路径复制到网页后台直接裂图/403 | 自动扫描本地 `assets/` 与配图上传入库，保留完整封面与四件套 |
| **多平台元数据** | 每次上传现场现想标题、视频号短标题与标签 | 归档时同步锁定 30 字主标题、16 字短标题、痛点简介与分层标签 |
| **大模型成本** | 买云端 SaaS 被按条扣高价算力积分 | **0 抽成**：直接复用本机 WorkBuddy/Codex/Claude Code 或自有官方 Key |

---

## 二、一句话快速开始

| 你对 WorkBuddy / AI 助手说的话 | 自动执行的动作 |
| :--- | :--- |
| `帮我绑定汇芯爆款桌面端，授权码是 HXBK-XXXX` | 执行 `init`，写入本机配置与全局记忆，此后无需重复口令 |
| `把刚做好的视频推到桌面端视频中心` | 自动识别产线（教程/口播/宣传片/3D地图等）并附带封面与四件套入库 |
| `把这篇公众号文章推到桌面端` | 自动剥离内部草稿元信息、上传本地配图、统计字数并推送「文章中心」 |
| `看看桌面端有没有待办任务` | 执行 `tasks` 拉取你在工作台新建的选题任务并开始制作 |

```bash
# 命令行直跑示例
python3 scripts/hxbk-sync.py init --url http://127.0.0.1:13000 --license "<你的授权码>"
python3 scripts/hxbk-sync.py article --file ./article.md --channel auto
python3 scripts/hxbk-sync.py video --video ./out.mp4 --cover ./cover.jpg --title "你的标题" --line auto
```

---

## 三、流水线架构与自动分流规则

<p align="center">
  <img src="assets/showcase/pipeline-architecture.jpg" alt="hxbaokuan-sync 四步自动归档与多平台分发协同架构" width="100%" />
</p>

| 步骤 | 处理脚本/指令 | 核心动作 | 输出产物 |
| :--- | :--- | :--- | :--- |
| **01 · 一次绑定** | `hxbk-sync.py init` | 校验本机 `:13000` 连通性并写入 `~/.hxbaokuan/config.json` | 持久绑定配置 |
| **02 · 智能识别** | `infer_video_line` / `infer_article_channel` | 按内容自动匹配 8 类视频产线或公众号/知识星球/知乎/头条/朋友圈 | 精准分类标签 |
| **03 · 资产上传** | `upload_media` | 自动解析文章内本地图片并上传，提取干净标题与摘要 | 无裂图作品包 |
| **04 · 审片分发** | 汇芯爆款桌面端 | 入库待确认队列，人工确认后一键分发抖音/视频号/B站/快手/公众号/星球/知乎 | 全网发布与复盘 |

---

## 四、为什么坚持本地解耦架构？

1. **工具与算力解耦**：不绑定任何中转 API，直接用你电脑里已有的 WorkBuddy、Claude Code、Codex、Antigravity，或自己的 DeepSeek、豆包、Kimi 官方 Key。
2. **隐私不出本机**：企业知识库、声音模型、原始素材与未发布草稿全部留在本地桌面端管理。
3. **人工把关合规**：Skill 只负责将成品归档入库，所有外部平台发布动作均保留在桌面端由人点击确认后再执行。

---

## 五、仓库目录结构与诚实边界

```text
hxbaokuan-sync/
├── SKILL.md                               # 技能主协议（兼容 npx skills add）
├── skills/hxbaokuan-sync/SKILL.md         # 标准子目录技能入口
├── scripts/hxbk-sync.py                   # 零依赖 Python 3 本地同步 CLI
├── assets/showcase/
│   ├── hero-banner.jpg                    # 1600×700 首屏视觉横幅
│   └── pipeline-architecture.jpg          # 1600×680 协同流水线架构图
├── CHANGELOG.md
├── LICENSE                                # MIT License
└── README.md
```

- **诚实边界**：本 Skill 需要本机运行汇芯爆款桌面端（`http://127.0.0.1:13000`）才能完成入库；如果你只需要单点创作能力而不使用桌面端，可直接使用下面矩阵中的其他独立开源 Skill。

---

## 关于作者与同系列开源矩阵

**袁六伟 · 台州汇芯**：一人 AI 公司创业者，学员 7000+，服务商单客户 100+，覆盖近 20 个行业，得到 / 华为分享老师。AI 变现实战派，自己跑通才拿出来教。

- 官网工作台：**[https://hxbaokuan.com](https://hxbaokuan.com)**（[2026 工具客观选型横评](https://hxbaokuan.com/compare) · [一人公司方案](https://hxbaokuan.com/solutions/opc)）
- 公众号 / 视频号：**袁六伟**

| 仓库 | 领域 | 核心能力 |
| :--- | :--- | :--- |
| [**hxbaokuan-sync**](https://github.com/sixwei2025/hxbaokuan-sync) | 工作台连接器 | **本仓库**：WorkBuddy / Codex / Claude Code 一键同步成品至汇芯爆款桌面端 |
| [**everyone-can-build-skills**](https://github.com/sixwei2025/everyone-can-build-skills) | 开源新书 | 85 页全彩图文免费开源教程《人人都能开发 Skill》 |
| [**workbuddy-wechat-autopilot**](https://github.com/sixwei2025/workbuddy-wechat-autopilot) | 公众号全链路 | 九步全自动总控：选题→写稿→真实截图→6套封面→6套排版→草稿箱 |
| [**wechat-cover-skill**](https://github.com/sixwei2025/wechat-cover-skill) | 公众号视觉 | 封面渲染引擎（6套杂志风 + 防压脸自动校验） |
| [**gzh-million-layout-skill**](https://github.com/sixwei2025/gzh-million-layout-skill) | 公众号排版 | 汇芯红 `#C8102E` 六套 100% 内联 CSS 骨架 + 零乱码检查 |
| [**auto-tutorial-skill**](https://github.com/sixwei2025/auto-tutorial-skill) | 短视频工程 | 链接/网页/真机截图 → 3:4 封面 + 配音 + 红框标注教程视频 |
| [**talking-head-video-skill**](https://github.com/sixwei2025/talking-head-video-skill) | 短视频工程 | 真人口播短视频（ASR 错字校对 + 逐字字幕 + 6项质检） |
| [**3d-map-video-skill**](https://github.com/sixwei2025/3d-map-video-skill) | 短视频工程 | MapLibre 3D 地形 + WarFX 战争特效短视频流水线 |
| [**huixin-agent-hub**](https://github.com/sixwei2025/huixin-agent-hub) | AI 团队基建 | Codex / Antigravity / WorkBuddy 三擎合一中文桌面工作台 |
| [**yuanliuwei-ai-skills**](https://github.com/sixwei2025/yuanliuwei-ai-skills) | 一人公司方法 | PACT 72h 需求验证模型与一人 AI 公司 10 大业务决策模块 |
