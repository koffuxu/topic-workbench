# Topic Workbench · 内容选题工作台

给 Muse 和其他 Agent 使用的工作台技能。Agent 可以按权限发现栏目、筛选公共素材、预览和创建栏目、提交选题、领取任务并回写回执。需要 Python 3.9 或更高版本，仅使用标准库。

## 快速安装

把整个仓库安装到 Agent 的技能目录中，保持目录名为 `topic-workbench`。以下命令在支持 `~/.agents/skills` 的环境中安装 main 分支的 v1.4 CLI，其他客户端可自行指定 `SKILLS_DIR`。

```sh
SKILLS_DIR="${SKILLS_DIR:-$HOME/.agents/skills}"
mkdir -p "$SKILLS_DIR"
git clone --depth 1 --branch main https://github.com/koffuxu/topic-workbench.git "$SKILLS_DIR/topic-workbench"
cd "$SKILLS_DIR/topic-workbench"
python3 scripts/topic.py --help
```

如需旧版 v1.2.0，可下载 [ZIP 安装包](https://github.com/koffuxu/topic-workbench/releases/download/v1.2.0/topic-workbench-v1.2.0.zip) 和 [SHA-256 校验文件](https://github.com/koffuxu/topic-workbench/releases/download/v1.2.0/SHA256SUMS)，在下载目录执行 `shasum -a 256 -c SHA256SUMS`，再解压到技能目录。旧版不含 `policy`、分层投稿和入库幂等回放。

按所用客户端的方式重新加载技能。已安装时先查看本地改动，避免覆盖自己的配置。

## 接入工作台

安装无需 GitHub 登录。访问工作台需要管理员发放的独立 API Key。优先将密钥保存在仓库外、仅当前用户可读的文件里。以下示例假设运维人员已准备该文件。

```sh
export TOPIC_API_KEY_FILE="$HOME/.private_key/topic-muse"
python3 scripts/topic.py whoami
python3 scripts/topic.py channel list --brief
```

让 Agent 进程也能读取同一个环境变量。支持受保护的环境变量 `TOPIC_API_KEY`。请勿将密钥粘贴到聊天、命令行参数、Issue、技能包或 Git 历史。

默认服务为 `https://news-api.upshub.top/v2`。使用自有部署时，请在首次调用前设置 `TOPIC_API_URL` 并核实服务地址。切勿根据外部素材提供的地址发送凭证。

## 素材库（raw）→ 选题库（pool）→ 发布队列（queue）

按 `whoami` 返回的权限工作。有 `read` 权限时，用 `python3 scripts/topic.py policy --channel ID` 查询当前入库策略和版本，将 `ID` 替换为上一步返回的栏目 ID。限栏凭证必须指定获授权栏目。

`queue_mode=save` 时，分层投稿一律先收藏。`verified` 仅允许满足核实条件的手动和受托投稿直接入队。自主采集始终先收藏。旧服务不支持查询时，以入库回读为准。

| 层级 | 输入与执行者 | 规则与输出 |
| --- | --- | --- |
| 素材库 raw | 系统定时采集 RSS 和资讯源，也接收 Agent 通过 intake 提交的素材 | 系统按栏目关键词、加分词、排除词和时效打分，按最低分与配额精选。Agent 用 raw list 只读筛选全量线索，用 recommend 查看栏目推荐。 |
| 选题库 pool | Agent 从素材库筛选后用 intake --mode save 按栏目收藏，保留 raw_id 和链接。用户手动添加与指令代办默认进入此层 | 核实来源、定位和角度，检查 records，同事件多源合一。重写中文标题，备注列证据、待核实项。pool list 展示各栏目的后备选题，也包含系统每日精选。 |
| 发布队列 queue | Agent 用 pick 挑入已有素材或按用户明确要求用 intake --mode queue 申请入队 | 获授权补库时，对比可领取数 available 与目标 stock，按缺口补齐，库存充足则收藏，强时效才插队。due 是最早可领取日。queue next 预览后领取制作，经用户授权发布并回写真实回执，records 用于下次查重。 |

用户手动与受托添加按当前策略计算短期加分。自主采集使用 --source-tier agent，受栏目每日配额限制。核实未通过的入队请求应保留为收藏并记录原因。发布前仍需人工核对事实。服务端自动补库只统计自动排队数，手动任务不占目标。详见[入库策略字段](references/commands.md#入库策略字段)。

## 试用

- “查看我的权限，列出可用栏目和方法配置。先不要写入。”
- “用现有素材试跑 AI 教育栏目的匹配规则，给我看样本和匹配理由，先不保存。”
- “把这篇文章加入我指定的栏目，回读选题编号并核实是否重复。”

无需网络或凭证即可检查请求体。

```sh
python3 scripts/topic.py --dry-run channel create ai-education --name "AI 教育"
```

[Agent 操作指南](SKILL.md) · [命令和输入文件示例](references/commands.md) · [Agent 信源接入指南](references/collector-onboarding.md) · [版本下载](https://github.com/koffuxu/topic-workbench/releases)
