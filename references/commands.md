# 命令参考

以下命令在技能根目录执行。默认连接 https://news-api.upshub.top/v2 ，可通过运行环境的 TOPIC_API_URL 指向其他可信工作台。只允许 HTTPS 和本机调试 HTTP。CLI 不跟随重定向，标准输出为 JSON，失败退出码非零。

```sh
export TOPIC_API_KEY_FILE="$HOME/.private_key/topic-research"
python3 scripts/topic.py whoami
python3 scripts/topic.py channel list --brief
python3 scripts/topic.py channel get common
python3 scripts/topic.py counts
```

channels 为 null 表示不限栏目。read 可读，intake 可入库和回读本人结果，curate 可选题和整理发布队列，manage 可改栏目和信源，produce 可领取并回写本人的任务。后三种均包含 read。操作所需权限互相独立。用 `--help` 查每条命令。

`channel list --brief` 仅显示栏目 ID、名称、启用与制作开关、目标库存 stock。有 read 权限时新版服务另返回 available（与 counts 同口径的当前可领取数）。它受排期和来源限制，可含手动任务。服务端按 stock 与自动排队数的差额补库，stock 为 0 时关闭自动补库。去掉 --brief 查看完整规则。

## 连接失败与入库回放

GET 遇断连、超时、响应损坏、HTTP 408 或 5xx，等待 0.25 秒、0.75 秒各重试一次。每次连接超时参数为 20 秒。POST 和 PUT 均不自动重发。若提示结果未知，先查发布队列、记录或配置。收到成功响应后回读失败，只需重做查询。

intake 自动生成 UUID 并通过 Idempotency-Key 请求头发送。可预先生成并保存 UUID，用 `--idempotency-key "$UUID"` 指定，防止进程中断丢失键。成功结果含 idempotency_key，断连提示也会显示该键。确认服务端已升级后，若回读无法确认，使用同一身份、同一键、原参数和相同文件内容恢复请求。已提交时回放首次结果，verified 单独反映最新状态，尚未提交时会实际执行。同键改参数返回 409。新操作使用新键。旧服务可能忽略该请求头，升级前不能依赖回放。

## 新增和修改栏目

示例规则文件 rules.json 可只提供需要修改的字段。数组按字段整体替换。方法文档 method.md 使用 UTF-8。

```json
{
  "positioning": "关注人工智能如何改变课堂教学",
  "keywords": ["AI 教学", "智能教学", "AI 课堂"],
  "exclude": ["培训广告"],
  "boost": ["实测", "试点"],
  "prompt": "有明确的 AI 教育实践或研究成果",
  "require_ai_match": true,
  "queue_prompt": "核实原始报告、实证范围和关键信息，记录证据链接",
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
- `--preview` 由服务器按草案扫描素材库，展示最多 60 条匹配样本，返回匹配理由和得分。不会保存草案、触发采集或调用模型。使用已有的有效分类结果。每日精选还受阈值与配额限制。
- 新版预览返回扫描数 scanned、匹配总数 matched、未匹配原因计数 unmatched_reasons。每条未匹配只记一项，包含 disabled（栏目关闭）、manual_override（人工标注未选此栏）、excluded（排除词）、ai_rejected（有效分类否决）、ai_pending（严格模式等待分类）、no_keyword（无关键词或标签命中）。零计数省略。扫描数等于匹配数加未匹配数。
- 新增需要不限栏目的 manage。ID 以小写字母开头，只能含小写字母、数字或连字符，最多 48 位。common 和 other 为保留名。更新使用上次审阅的 config.updated_at 作为 UPDATED_AT。未指定字段保留。制作开关用 `--production` 或 `--no-production`，停用用 `--no-enabled`。

## 阅读、入库与整理

### 素材库（raw）→ 选题库（pool）→ 发布队列（queue）

完成 whoami 和栏目发现后，用 `python3 scripts/topic.py policy --channel ID` 查询当前入库策略和版本。需要 read，限栏 Key 必须指定获授权栏目。queue_mode 为 save 时，分层投稿一律先收藏。verified 仍须满足原有核实条件，自主采集始终先收藏。旧服务不支持查询时，以入库回读为准。

- 系统定时从 RSS、资讯源采集，Agent intake 同样登记素材。系统按栏目关键词、加分词、排除词、时效权重打分，按最低分和配额精选。Agent 用 raw list 只读筛选全量线索，recommend 查看栏目推荐。
- Agent 将已核实、有栏目相关性与展开角度的素材用 intake --mode save 收藏。已有素材传 --raw-id 和原链接。先查 records 与 publications，同事件只选一条，其他链接写入依据。中文改题并标注证据与待核实项。pool list 显示分栏目后备选题及每日精选。
- Agent 获授权维护库存时，available 低于 stock 则按缺口补齐，充足时默认收藏，仅强时效插队。pick 直接挑入发布队列。用户明确要求时可用 intake --mode queue。due 指最早可领取日。Agent 用 queue next 预览、领取制作，按用户授权发布后回写真实回执，records 供下次查重。

### 来源和核实

新版 CLI 默认 save。服务升级后再使用新参数，旧服务可能忽略来源和核实字段。仅在明确收到用户指令时用 delegated。不能确认授权或缺权限时保留草稿。不要通过省略参数绕过检查。

| --source-tier | 使用条件 | 默认处理 |
| --- | --- | --- |
| manual | 仅 editor 本人 | 收藏，按当前策略逐日衰减并到期归零 |
| delegated | 受托 Agent 同时具备 intake 与 curate | 与手动相同 |
| agent | 自主定向采集，需 intake | 收藏，固定加分与栏目每日额度按当前策略，超额只登记素材库 |
| 系统采集 | 后端采集器内部路径，不接受客户端声明 | 素材库，按规则精选，无入库加分 |

同栏目同规范化链接只取当前最高加分。score 是基础评分，intake_bonus 单列。人工来源可越过精选分数线。入队须核对原文、查重、填写依据与角度并传 --source-verified。该参数代表提交人确认，服务不会自动核实网页事实。--verify 写待核实项，会阻止分层投稿直接入队。state=material 表示收藏，查看 reason。state=raw 表示超额，未新增选题。已发布或在制会阻止重复提交。格式错误需先修正。旧 Agent 请求不传 source_tier 时保留旧行为，不享受新加分。


新工作台对 Agent 投稿做入库前校验。标题为单行中文（最多 180 字，可保留英文专名）。摘要至少 8 字，依据至少 4 字，入队另需角度至少 6 字。各项独占一行，最多 1200 字，至少包含两个汉字。依据写明可追溯的公告、数据或原文位置，无法证实的内容明确标记。不要复制网页菜单、HTML 或页尾文案。服务只检查格式，事实由提交方核对。

CLI 分项参数会组装为 `note`。旧客户端可继续用 `--note`，内容须符合下列格式。两种写法选一种。使用 `pick` 或 `queue edit` 时，将相同结构作为 `body`（JSON 字符串中的换行写成 `\n`）。保存原文的 `article` 无法替代摘要。

```text
摘要：示例工具新增本地离线转写，原音频保存在设备中。
依据：示例项目发布说明的离线模式章节。
角度：在无网络的会议室实测识别准确率。
待核实：适用设备范围和中文支持情况。
```

```sh
python3 scripts/topic.py raw list --channel ai-education --q 课堂
python3 scripts/topic.py pool list --channel ai-education --offset 0
python3 scripts/topic.py recommend --channel ai-education
python3 scripts/topic.py records list --channel ai-education
python3 scripts/topic.py intake --mode save --source-tier agent --raw-id "$RAW_ID" --channel ai-education --title "$TITLE" --url "$URL" --summary "$SUMMARY" --evidence "$EVIDENCE"
python3 scripts/topic.py intake --mode queue --source-tier delegated --source-verified --channel ai-education --title "$TITLE" --url "$URL" --summary "$SUMMARY" --evidence "$EVIDENCE" --angle "$ANGLE" --article article.txt
python3 scripts/topic.py pick --file pick.json
python3 scripts/topic.py mark "$RAW_ID" favorite
python3 scripts/topic.py labels "$RAW_ID" --file labels.json
```

新版工作台的栏目推荐默认只列待选素材。用 `recommend --channel ID --include-queued` 同时查看已入队的推荐，`topic_state=queued` 表示已入队。对 `topic_state=removed` 的素材，明确获准恢复后用 `queue resume TOPIC_ID` 恢复原排期，使用返回的 `topic_id`。旧服务可能忽略筛选参数。

每页最多 60 条，offset 每次加 60。用 raw_id 标识素材，用数字 id 标识发布队列任务。pick.json 传 channel、raw_id、title、url、body 和可选 due。栏目 `queue_prompt` 非空时，先按规则查历史、核实事实及原始来源，传 `source_verified: true`、`verification: "核实结论 https://example.org/source"`，或先单独记录核实通过：

```sh
python3 scripts/topic.py queue review-status --channel ai-education --raw-id "$RAW_ID"
python3 scripts/topic.py --dry-run queue review --channel ai-education --raw-id "$RAW_ID" --verified --evidence-file evidence.md
python3 scripts/topic.py queue review --channel ai-education --raw-id "$RAW_ID" --verified --evidence-file evidence.md
```

单独审核保留在选题库，自动补库使用当前规则的有效审核记录；规则或原始素材内容改变后需重新核实。不得对尚未核实事项填写通过。due 使用北京时间日期 YYYY-MM-DD。GitHub 使用仓库主页 URL。mark 支持 favorite、ignored、clear。labels.json 应同时提供 channels 和 tags，省略或 null 恢复对应的自动分类，空数组表示手动清空。标签和收藏影响整个工作空间，需要不限栏目的 curate。

## 信源与对标

```sh
python3 scripts/topic.py sources list
python3 scripts/topic.py sources create --file source.json
python3 scripts/topic.py sources update "$SOURCE_ID" --file source.json
python3 scripts/topic.py watch list --channel ai-education
python3 scripts/topic.py subscribe --file watch.json
```

- source.json 示例为 `{"name":"教学观察","kind":"feed","url":"https://example.org/rss","channel":"ai-education","interval_hours":24}`。新增支持 `feed`、`page` 和 `agent`（其中 `agent` 信源配合下方统一 `collectors` 调度，如 `{"name":"抖音搜索","kind":"agent","url":"https://www.douyin.com","channel":"ai-business","interval_hours":12}`）。更新是完整替换，请从当前值生成完整文件，保留启用状态、权重、归档和过滤词。channel 为空表示公域。
- watch.json 示例为 `{"channel":"ai-education","kind":"single","url":"https://example.org/article","hours":24}`。subscribe 只新增，benchmark 可更新同一链接的对标设置。
- `tags` 查看标签，`rename-tag --file change.json` 传 source、target 和 merge，明确授权合并后才设置 merge 为 true。

## Agent 采集（统一信源调度）

需要本机执行、登录态或自定义脚本的定时采集，通过统一控制面接入工作台，配置与接入规范见 [Agent 信源接入指南](collector-onboarding.md)。

```sh
python3 scripts/topic.py collectors list
python3 scripts/topic.py collectors node-create --file node.json
python3 scripts/topic.py collectors node-update macmini --file node.json
python3 scripts/topic.py collectors task-save "$SOURCE_ID" --file task.json
python3 scripts/topic.py collectors task-run "$SOURCE_ID"
python3 scripts/topic.py collectors runs "$SOURCE_ID"
```

- `collectors list` 返回已注册节点（含动态上报的 `capabilities`）、已有任务及尚未绑定任务的 `kind="agent"` 候选信源。
- `node.json` 示例：`{"name":"macmini","actor":"key/macmini","enabled":true}`。
- `task.json` 示例：`{"source_id":1805,"node":"macmini","adapter":"douyin-search","targets":["00后 AI 卖了"],"interval_hours":12,"schedule_hours":[2,14],"minute":30,"enabled":true,"revision":null}`；更新已有任务时传入 `collectors list` 返回的当前 `revision`。

## 制作与回执

```sh
python3 scripts/topic.py queue list --channel ai-education
python3 scripts/topic.py queue next --channel ai-education
python3 scripts/topic.py queue claim --channel ai-education --expected "$ID"
python3 scripts/topic.py topic get "$ID"
python3 scripts/topic.py queue complete "$ID" --detail-file receipt.txt
```

队首为空就停止领取。409 表示状态冲突，重新预览并核实。失败回写使用 `queue fail "$ID" --detail-file reason.txt`。GitHub 完成回执须为 JSON 文件，包含 repo_url、main_url、reply_url，主推与评论必须来自同一账号、不同帖子。其他栏目填写真实平台结果，部分成功要逐项说明。发布队列整理支持 pause、resume、remove、top 和 edit。edit 使用 --file 传完整 title、body、due。

## 入库策略字段

「信源管理 → 采集策略」说明脚本抓取入 raw 的条件。公共时间窗与每日新增、栏目专属额度和新增信源单次取用分开计算。Agent 投稿不占脚本采集额度。

「AI 配置 → 选题策略」下的两组规则与「创作者偏好与学习」中的 record_enabled 共用 revision。仅编辑可写。「保存配置」一次提交所有页签的修改。策略回退和恢复默认只影响两组规则和事件记录，学习开关属于主配置，不随策略回退。

不限栏目时可直接运行 `python3 scripts/topic.py policy`。当前所有栏目继承 default 工作空间。Agent 只读，manage 也不能修改。

**入选题库规则（raw → pool）**

手动和受托来源从 manual_initial 起每满 24 小时减 decay_step，最低为零，满 expire_days 天强制归零。步长为零时到期前不减。自主采集按 agent_bonus 固定加分。「自主 Agent 每栏每日新增选题上限」agent_daily 按北京时间自然日和不同素材计数，同栏共享。0 或超额时仍登记或复用 raw，不新增自主选题。降额保留已收内容。

加分对已有投稿实时重算。同栏同素材取最高加分。配额只管后续请求。

**入队列规则（pool → queue）**

「分层投稿直入队列」queue_mode 只管后续分层投稿。save 要求先收藏，verified 允许符合核实条件的手动与受托投稿直接入队。自主 Agent 始终先收藏。旧非编辑投稿省略来源层级时走 legacy，编辑省略时按 manual。legacy、已有素材 pick、自动补库和对标改写不受这一共用开关限制，但均遵循栏目配置的制作准入规则。现有队列不变。

**创作者偏好与学习**

record_enabled 仅控制独立行为观察，默认开启，保留 90 天。rank_enabled 关闭，strength 与 preference_cap 预留，不影响现有学习。
