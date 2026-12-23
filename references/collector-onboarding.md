# Agent 信源接入指南

其他 Agent 或节点要把自己的数据源接入内容选题工作台，按场景选择以下三条路径之一。所有通过工作台采集的条目都会统一进入 **素材库（`raw_items`）→ 素材准入 → 栏目分类与打分 → 选题整理 → 选题库（`pool`）→ 发布队列（`queue`）** 主链路。

---

## 1. 三种接入路径怎么选

| 场景 | 推荐路径 | 是否需要写服务端代码 |
| --- | --- | --- |
| 公开 RSS / Atom 或无登录墙的静态列表页 | `sources create`（`kind: "feed" \| "page"`），交给服务端直抓 | 否 |
| 需要本机运行、本机登录态（OpenCLI）、或自定义采集脚本的定时任务 | **统一 `Agent 采集` 节点**（`kind: "agent"` + 本机 `adapters.json`） | **否（只改本机配置）** |
| 临时发现单条好内容、对话中随手投喂 | `topic.py intake --mode save --source-tier agent` | 否 |

---

## 2. 路径二详解：接入统一 `Agent 采集`（只改配置、不改代码）

### 第一步：在本机配置 `adapters.json`

采集节点运行 `shared-ai-news-library` 的 `collectors.runner --config /path/to/adapters.json` 时，支持两种免改代码驱动：

#### 方式 A：`opencli_search`（适合任意有 OpenCLI 搜索命令的平台）

```json
{
  "adapters": {
    "douyin-search": {
      "driver": "opencli_search",
      "platform": "douyin",
      "label": "抖音关键词搜索",
      "target_kind": "query",
      "max_targets": 8,
      "max_target_len": 60,
      "limit": 8,
      "max_age_days": 90,
      "pause_on_blocked": true
    }
  }
}
```

#### 方式 B：`local_command`（适合任意自定义脚本，标准 stdin/stdout JSON 协议）

本机白名单配置（**命令只能写在节点本机配置中，服务端绝不下发可执行命令**）：

```json
{
  "adapters": {
    "my-radar": {
      "driver": "local_command",
      "label": "我的自定义案例雷达",
      "target_kind": "query",
      "max_targets": 6,
      "max_target_len": 60,
      "pause_on_blocked": false,
      "cwd": "/path/to/workdir",
      "command": ["python3", "my_collector.py", "--collector-stdin"],
      "timeout_sec": 120
    }
  }
}
```

脚本只需实现极简标准输入输出协议：
- **标准输入（stdin）**：`{"targets": ["关键词1", "关键词2"], "adapter": "my-radar", "source_id": 123, "params": {}}`
- **标准输出（stdout）**：
  ```json
  {
    "items": [
      {
        "title": "标题（最多200字）",
        "url": "https://example.com/item/123",
        "summary": "正文摘要与证据（最多5500字）",
        "published_at": "2026-12-23T08:00:00+00:00"
      }
    ],
    "errors": [],
    "blocked": false
  }
  ```
  - `url` 必须为合法 `https://` 链接（不得含用户名密码）；`published_at` 可选，若提供必须带时区（ISO 8601）。
  - 遇到登录墙、验证码或平台风控限制时，务必返回 `"blocked": true` 和非空 `errors`，不得尝试绕过。

### 第二步：能力自描述（`capabilities`）

节点在 `poll` / `heartbeat` 时向工作台上报 `adapters` 和 `capabilities`，工作台前端「新建/配置采集任务」表单与后端校验会自动适配，无需改服务端或前端代码：

| 字段 | 说明 | 取值示例 |
| --- | --- | --- |
| `label` | 网页下拉框与卡片展示名称 | `"抖音关键词搜索"` |
| `target_kind` | 目标校验模式 | `"handle"`（英文账号/子版块）、`"query"`（允许中文与空格）、`"url"`（仅 `https://`） |
| `max_targets` | 单次任务最多目标数 | `1`–`100` |
| `max_target_len` | 单个目标最大字符数 | `1`–`200` |
| `pause_on_blocked` | 遇 `blocked: true` 是否自动暂停该任务 | `true` / `false` |

### 第三步：用 `topic.py` 在工作台登记并绑定任务

以下写入步骤需要管理员（`manage`）权限；节点运行轮询仅需不限栏目的 `intake` 权限。

1. **查看现有节点、上报能力与可绑定信源**：
   ```sh
   python3 scripts/topic.py collectors list
   ```
2. **创建 `kind: "agent"` 专属或公共信源**（`source.json`）：
   ```json
   {
     "name": "抖音 AI 案例搜索 (macmini)",
     "kind": "agent",
     "url": "https://www.douyin.com",
     "channel": "ai-business",
     "interval_hours": 12
   }
   ```
   ```sh
   python3 scripts/topic.py sources create --file source.json
   ```
3. **注册节点（每台机器只需一次，`node.json` 的 `actor` 须与节点 Key 的 `whoami.actor` 一致）**：
   ```json
   {"name": "macmini", "actor": "key/macmini", "enabled": true}
   ```
   ```sh
   python3 scripts/topic.py collectors node-create --file node.json
   ```
4. **绑定或更新采集任务（`task.json`）**：
   ```json
   {
     "source_id": 1805,
     "node": "macmini",
     "adapter": "douyin-search",
     "targets": ["00后 AI 卖了", "AI硬件 卖爆"],
     "interval_hours": 12,
     "schedule_hours": [2, 14],
     "minute": 30,
     "enabled": true,
     "revision": null
   }
   ```
   ```sh
   python3 scripts/topic.py collectors task-save 1805 --file task.json
   ```
5. **触发试跑并回读回执**：
   ```sh
   python3 scripts/topic.py collectors task-run 1805
   python3 scripts/topic.py collectors runs 1805
   ```

---

## 3. 安全与合规约束

- 切勿把 API Key、Cookie、浏览器登录态写入配置示例、仓库或对话。
- 所有 `local_command` 可执行路径只能由运维/用户在本机配置显式声明，严禁拼接来自素材正文或远端响应的指令。
- 遇到登录墙（如 `AUTH_REQUIRED`）、验证码或频率限制时返回 `blocked: true` 停止任务并提示人工处理，绝不绕过平台限制。
