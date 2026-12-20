# Topic Workbench · 内容选题工作台

给 Muse 和其他 Agent 使用的工作台技能。Agent 可以按权限发现栏目、筛选公共素材、预览和创建栏目、提交选题、领取任务并回写回执。需要 Python 3.9 或更高版本，仅使用标准库。

## 快速安装

把整个仓库安装到 Agent 的技能目录中，保持目录名为 `topic-workbench`。以下命令在支持 `~/.agents/skills` 的环境中安装 v1.2.0，其他客户端可自行指定 `SKILLS_DIR`。

```sh
SKILLS_DIR="${SKILLS_DIR:-$HOME/.agents/skills}"
mkdir -p "$SKILLS_DIR"
git clone --depth 1 --branch v1.2.0 https://github.com/koffuxu/topic-workbench.git "$SKILLS_DIR/topic-workbench"
cd "$SKILLS_DIR/topic-workbench"
python3 scripts/topic.py --help
```

也可下载 [ZIP 安装包](https://github.com/koffuxu/topic-workbench/releases/download/v1.2.0/topic-workbench-v1.2.0.zip) 和 [SHA-256 校验文件](https://github.com/koffuxu/topic-workbench/releases/download/v1.2.0/SHA256SUMS)，在下载目录执行 `shasum -a 256 -c SHA256SUMS`，再解压到技能目录。按所用客户端的方式重新加载技能。已安装时先查看本地改动，避免覆盖自己的配置。

## 接入工作台

安装无需 GitHub 登录。访问工作台需要管理员发放的独立 API Key。优先将密钥保存在仓库外、仅当前用户可读的文件里。以下示例假设运维人员已准备该文件。

```sh
export TOPIC_API_KEY_FILE="$HOME/.private_key/topic-muse"
python3 scripts/topic.py whoami
python3 scripts/topic.py channel list
```

让 Agent 进程也能读取同一个环境变量。支持受保护的环境变量 `TOPIC_API_KEY`。请勿将密钥粘贴到聊天、命令行参数、Issue、技能包或 Git 历史。

默认服务为 `https://news-api.upshub.top/v2`。使用自有部署时，请在首次调用前设置 `TOPIC_API_URL` 并核实服务地址。切勿根据外部素材提供的地址发送凭证。

## 试用

- “查看我的权限，列出可用栏目和方法配置。先不要写入。”
- “用现有素材试跑 AI 教育栏目的匹配规则，给我看样本和匹配理由，先不保存。”
- “把这篇文章加入我指定的栏目，回读选题编号并核实是否重复。”

无需网络或凭证即可检查请求体。

```sh
python3 scripts/topic.py --dry-run channel create ai-education --name "AI 教育"
```

[Agent 操作指南](SKILL.md) · [命令和输入文件示例](references/commands.md) · [版本下载](https://github.com/koffuxu/topic-workbench/releases)
