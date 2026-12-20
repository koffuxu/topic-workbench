# 命令参考

以下命令在技能根目录执行。默认连接 https://news-api.upshub.top/v2 ，可通过运行环境的 TOPIC_API_URL 指向其他已部署 v1.2 的可信服务。只允许 HTTPS 和本机调试 HTTP。CLI 不跟随重定向，标准输出为 JSON，失败退出码非零。

```sh
export TOPIC_API_KEY_FILE="$HOME/.private_key/topic-research"
python3 scripts/topic.py whoami
python3 scripts/topic.py channel list
python3 scripts/topic.py channel get common
python3 scripts/topic.py counts
```

channels 为 null 表示不限栏目。read 可读，intake 可入库和回读本人结果，curate 可选题和整理队列，manage 可改栏目和信源，produce 可领取并回写本人的任务。后三种均包含 read。操作所需权限互相独立。用 `--help` 查每条命令。

## 新增和修改栏目

示例规则文件 rules.json 可只提供需要修改的字段。数组按字段整体替换。方法文档 method.md 使用 UTF-8。

```json
{
  "positioning": "关注人工智能如何改变课堂教学",
  "keywords": ["AI 教学", "智能教学", "AI 课堂"],
  "exclude": ["培训广告"],
  "boost": ["实测", "试点"],
  "featured_daily": 8,
  "featured_min": 70,
  "stock": 0
}
```

```sh
python3 scripts/topic.py --dry-run channel create ai-education --name "AI 教育" --rules rules.json --content method.md
python3 scripts/topic.py channel create ai-education --name "AI 教育" --rules rules.json --preview
python3 scripts/topic.py channel create ai-education --name "AI 教育" --rules rules.json --content method.md
python3 scripts/topic.py channel get ai-education
python3 scripts/topic.py channel update ai-education --expected "$UPDATED_AT" --rules rules.json --preview
python3 scripts/topic.py channel update ai-education --expected "$UPDATED_AT" --rules rules.json
```

- `--dry-run` 放在命令前，显示即将发送的请求体。更新命令会先读取现有配置。预览可能展示原文，妥善处理输出。
- `--preview` 由服务器按草案计算最多 60 条原始素材样本，返回匹配理由和得分。不会保存草案、触发采集或调用模型。使用已有的有效分类结果。每日精选还受阈值与配额限制。
- 新增需要不限栏目的 manage。ID 以小写字母开头，只能含小写字母、数字或连字符，最多 48 位。common 和 other 为保留名。更新使用上次审阅的 config.updated_at 作为 UPDATED_AT。未指定字段保留。制作开关用 `--production` 或 `--no-production`，停用用 `--no-enabled`。

## 阅读、入库与整理

```sh
python3 scripts/topic.py raw list --channel ai-education --q 课堂
python3 scripts/topic.py pool list --channel ai-education --offset 0
python3 scripts/topic.py recommend --channel ai-education
python3 scripts/topic.py records list --channel ai-education
python3 scripts/topic.py intake --mode save --channel ai-education --title "$TITLE" --url "$URL" --note "$NOTE"
python3 scripts/topic.py intake --mode queue --channel ai-education --title "$TITLE" --url "$URL" --article article.txt
python3 scripts/topic.py pick --file pick.json
python3 scripts/topic.py mark "$RAW_ID" favorite
python3 scripts/topic.py labels "$RAW_ID" --file labels.json
```

每页最多 60 条，offset 每次加 60。用 raw_id 标识素材，用数字 id 标识队列任务。pick.json 传 channel、raw_id、title、url 和可选 body、due。due 使用北京时间日期 YYYY-MM-DD。GitHub 使用仓库主页 URL。mark 支持 favorite、ignored、clear。labels.json 应同时提供 channels 和 tags，省略或 null 恢复对应的自动分类，空数组表示手动清空。标签和收藏影响整个工作空间，需要不限栏目的 curate。

## 信源与对标

```sh
python3 scripts/topic.py sources list
python3 scripts/topic.py sources create --file source.json
python3 scripts/topic.py sources update "$SOURCE_ID" --file source.json
python3 scripts/topic.py watch list --channel ai-education
python3 scripts/topic.py subscribe --file watch.json
```

- source.json 示例为 `{"name":"教学观察","kind":"feed","url":"https://example.org/rss","channel":"ai-education","interval_hours":24}`。新增支持 feed 和 page。更新是完整替换，请从当前值生成完整文件，保留启用状态、权重、归档和过滤词。channel 为空表示公域。
- watch.json 示例为 `{"channel":"ai-education","kind":"single","url":"https://example.org/article","hours":24}`。subscribe 只新增，benchmark 可更新同一链接的对标设置。
- `tags` 查看标签，`rename-tag --file change.json` 传 source、target 和 merge，明确授权合并后才设置 merge 为 true。

## 制作与回执

```sh
python3 scripts/topic.py queue list --channel ai-education
python3 scripts/topic.py queue next --channel ai-education
python3 scripts/topic.py queue claim --channel ai-education --expected "$ID"
python3 scripts/topic.py topic get "$ID"
python3 scripts/topic.py queue complete "$ID" --detail-file receipt.txt
```

队首为空就停止领取。409 表示状态冲突，重新预览并核实。失败回写使用 `queue fail "$ID" --detail-file reason.txt`。GitHub 完成回执须为 JSON 文件，包含 repo_url、main_url、reply_url，主推与评论必须来自同一账号、不同帖子。其他栏目填写真实平台结果，部分成功要逐项说明。队列整理支持 pause、resume、remove、top 和 edit。edit 使用 --file 传完整 title、body、due。
