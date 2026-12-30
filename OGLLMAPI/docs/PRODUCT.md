# OGLLMAPI 产品文档

## 一、产品定位

OGLLMAPI 是一个企业级大模型 API 聚合网关，面向企业内部多个子公司和外部客户提供统一的大模型 API 接入服务。

核心价值：
- **统一入口**：下游用户只需对接一个 API 地址，即可使用所有大模型
- **成本管控**：按组织/用户维度计量计费，企业统一管控支出
- **高可用**：多供应商渠道接入，自动容灾切换，业务无感
- **安全合规**：权限隔离、用量审计、密钥管理

---

## 二、核心概念

### 2.1 渠道（Channel）

渠道 = 一个上游 API 供应商账号。渠道只负责连接管理，不定义对外模型和价格。

| 字段 | 说明 |
|------|------|
| 名称 | 渠道标识，如 "FSAI渠道"、"OpenAI官方" |
| 供应商类型 | openai / anthropic / gemini / azure / custom 等 |
| API 地址 | 上游 base_url |
| API 密钥 | 上游 api_key |
| 优先级 | 数值越大越优先被选用 |
| 权重 | 同优先级下按权重比例分流 |
| 状态 | active / degraded / down，由健康检查自动维护 |
| 自动同步 | 可开启定时从上游 /v1/models 拉取模型列表 |
| 最大并发 | 限制该渠道的同时请求数 |
| 超时时间 | 请求超时秒数 |
| 容错阈值 | 连续失败多少次后标记为 down |

### 2.2 发布模型（PublishedModel）

发布模型是系统对外提供的模型定义，统一管理模型名称、定价和上下架。

| 字段 | 说明 |
|------|------|
| model_id | 对外模型标识，如 gpt-4o |
| 分类 | chat / embedding / image / audio / video |
| 渠道成本价 | 上游渠道采购价 |
| 官方限价 | 原厂商官方价格上限 |
| 用户售价 | 最终对用户生效的价格 |
| 计价模式 | token / request / second / tiered_second(预留) |
| 上下文长度 | Token 数 |
| 发布状态 | 是否对外可用 |
| 检测状态 | ok / failed / untested |
| 检测延迟 | 最近一次检测的响应时间 |
| 检测失败原因 | 如 "HTTP 404"、"超时" 等 |

**关键设计：发布模型维护三层价格结构。**
- `cost_*`：渠道成本价
- `cap_*`：官方限价
- `sale_*`：用户最终售价
- `markup_ratio`：模型级倍率，默认用于从成本价推导售价
- 实际扣费只认 `sale_*`，账单中会保留价格快照

### 2.3 模型-渠道绑定（ModelProvider）

将一个发布模型绑定到具体的渠道，定义上游模型名和路由优先级。

```
发布模型 gpt-4o
  ├─ 绑定渠道A (FSAI)     上游模型: gpt-4o     优先级: 0（最高）
  ├─ 绑定渠道B (官方)     上游模型: gpt-4o     优先级: 1
  └─ 绑定渠道C (Azure)    上游模型: gpt4-deploy 优先级: 2（备用）
```

路由选择：优先级 0 的渠道A → A 挂了切到 B → B 也挂了切到 C，最多重试 10 次。

### 2.4 三层架构总览

```
┌──────────────────┐     ┌───────────────────┐     ┌────────────────┐
│   发布模型管理     │     │   模型-渠道映射     │     │    渠道管理      │
│  PublishedModel   │────→│  ModelProvider     │────→│   Channel      │
│                   │     │                   │     │                │
│ · model_id (对外) │     │ · 上游模型名       │     │ · base_url     │
│ · 统一定价        │     │ · 路由优先级       │     │ · api_key      │
│ · 上下架控制      │     │ · 启用/禁用        │     │ · 健康状态      │
│ · 检测状态        │     │                   │     │ · 自动同步      │
└──────────────────┘     └───────────────────┘     └────────────────┘
  价格在这里统一定         路由优先级在这里配       渠道只管连接
```

**操作流程：**
1. **接入供应商** → 渠道管理：填 URL、Key
2. **发布模型** → 模型管理：定义 model_id、设价格、上架
3. **绑定渠道** → 模型管理详情：给模型绑定渠道、配优先级
4. **上下架** → 模型管理：一键开关

### 2.5 组织（Organization）

| 类型 | 说明 | 计费方式 |
|------|------|---------|
| 内部组织 | 企业下属子公司/部门 | 管理员手动充值，组织内用户共享余额 |
| 外部客户 | 企业外的付费客户 | 自助扫码充值 |

### 2.6 用户（User）

用户是系统的登录主体，可归属于某个组织，也可以是独立用户。

### 2.7 API 密钥（API Key）

格式 `sk-og-xxxxxxxxxxxx`，是调用 `/v1/*` 接口的凭证。

- 独立普通用户可创建和管理自己的 Key
- 组织内普通用户默认不自行创建 Key，由组织管理员分配
- Key 可设置：模型白名单、频率限制、额度上限、过期时间
- 计费归属到所在组织（有组织时）或用户自身

---

## 三、权限体系

### 3.1 角色定义

| 角色 | 代码 | 说明 |
|------|------|------|
| 超级管理员 | `super_admin` | 系统最高权限 |
| 组织管理员 | `org_admin` | 管理本组织的用户和 Key |
| 普通用户 | `user` | 管理自己的 Key 和用量 |

### 3.2 权限矩阵

| 功能 | super_admin | org_admin | user |
|------|:-----------:|:---------:|:----:|
| 渠道管理 / 模型管理 | Y | - | - |
| 组织 CRUD / 充值 | Y | - | - |
| 查看本组织信息 | Y | Y | Y |
| 创建用户(本组织) | Y | Y | - |
| API Key 管理 | Y | Y(本组织分配/管理) | Y(独立用户自己；组织成员仅查看/使用已分配Key) |
| 用量统计 | Y(全局) | Y(本组织) | Y(自己) |
| 自助充值 | - | 仅独立用户场景 | 仅独立用户场景 |
| 系统设置 / 告警 | Y | - | - |

### 3.3 数据隔离

- `org_admin` 只能操作本组织数据
- `user` 只能操作自己的数据
- `super_admin` 可查看所有数据

---

## 四、功能模块

### 4.1 API 代理（核心）

**对外接口（OpenAI 兼容格式）：**

| 接口 | 说明 |
|------|------|
| `POST /v1/chat/completions` | 对话补全（流式/非流式） |
| `POST /v1/completions` | Legacy 补全 |
| `POST /v1/embeddings` | 向量嵌入 |
| `GET /v1/models` | 可用模型列表（仅返回已发布模型） |
| `POST /v1/images/generations` | 图片生成 |
| `POST /v1/audio/transcriptions` | 语音转文字 |
| `POST /v1/audio/speech` | 文字转语音 |
| `POST /v1/moderations` | 内容审核 |
| `POST /v1/responses` | OpenAI Responses API |
| `WS /v1/realtime` | 实时对话 WebSocket（默认关闭，需设置 `ENABLE_REALTIME_API=true` 才会暴露） |

**调用链路：**
```
用户请求 (sk-og-xxx, model: gpt-4o)
  → API Key 认证 & 权限检查
  → 模型别名解析
  → 模型白名单检查
  → 频率限制检查（Key级 → 组织级 → 全局级）
  → 余额/额度检查
  → 渠道路由：PublishedModel → ModelProvider → Channel（按优先级选择）
  → 按模型协议配置选择真实端点（如 chat/completions、images/generations、responses）
  → 协议适配 & 转发上游
  → 失败自动重试（切换渠道，最多10次）
  → 按 token / 次数 / 秒数计量并扣费（价格取自 PublishedModel.sale_*）
  → 记录用量日志
  → 返回响应
```

### 4.2 渠道管理

| 功能 | 说明 |
|------|------|
| 渠道 CRUD | 增删改查上游供应商渠道 |
| 连通性测试 | 一键测试渠道可用性 |
| 健康检查 | 定时自动探活（60s），连续失败自动标记 down |
| 自动恢复 | down 状态持续探活，恢复后自动上线 |
| 自动同步 | 定时从上游 /v1/models 拉取模型列表到渠道库存 |
| 批量导入 | CSV 批量导入渠道和模型 |
| 测速 | 全部渠道并发测速，返回延迟和 TTFT |
| 余额查询 | 查询上游渠道余额 |
| 克隆 | 一键复制渠道配置 |

### 4.3 模型管理（新架构）

| 功能 | 说明 |
|------|------|
| 发布模型 | 定义对外模型名、分类、定价、上下文长度 |
| 上下架 | 一键控制模型是否对外可用 |
| 渠道绑定 | 为模型绑定多个渠道，配置优先级 |
| 可用性检测 | 手动或批量检测所有模型的可用性 |
| 检测报告 | 显示每个模型的检测状态、延迟、失败原因 |
| 链路测试 | 按优先级顺序逐个测试模型的所有渠道 |
| 模型别名 | 全局别名映射（如 gpt-4 → gpt-4o） |

**渠道接入检测流程：**
```
运行检测脚本 / 后台检测
  → 从上游 /v1/models 获取全部模型
  → 按模型协议配置检测（endpoint_type / protocol_profile / test_payload）
  → 不再仅凭分类推断接口，图像/视频模型也可能走 /v1/responses
  → 通过的模型：创建/更新 PublishedModel + ModelProvider
  → 未通过的模型：记录 test_status=failed 和失败原因
```

### 4.4 组织管理

| 功能 | 说明 |
|------|------|
| 组织 CRUD | 创建内部子公司或外部客户组织 |
| 余额管理 | 管理员手动充值 |
| 额度控制 | 设置组织总额度上限 |
| 频率限制 | 按组织设置 RPM 上限 |

### 4.5 用户管理

| 功能 | 说明 |
|------|------|
| 用户 CRUD | 管理员创建用户并分配到组织 |
| 角色分配 | super_admin / org_admin / user |
| 启用/禁用 | 禁用后该用户下的所有 Key 失效 |

### 4.6 API Key 管理

| 功能 | 说明 |
|------|------|
| 创建/禁用 | 独立用户可自建 Key；组织用户由管理员分配并统一管理 |
| 模型白名单 | 限制 Key 只能使用指定模型 |
| IP 白名单 | 限制 Key 的来源 IP |
| 独立额度 | Key 可设自己的额度上限 |
| 频率限制 | Key 级别的 RPM 限制 |
| 用量统计 | 查看 Key 的调用量、消费、额度使用率 |
| 分配流程 | 创建用户默认不自动建 Key，在 API 密钥页为“未配置密钥”的用户分配 |

### 4.7 计费系统

**计费规则：**
- 支持按 `token / request / second` 计费
- 发布模型维护三层价格：`渠道成本价 / 官方限价 / 用户售价`
- 模型级 `markup_ratio` 用于从成本价推导默认售价
- 实际扣费价格为 `sale_*`
- 历史账单保存价格快照、计价模式快照、计费次数/秒数快照

**扣费逻辑：**
- 有组织：从组织余额扣除
- 无组织：从用户个人余额扣除
- 同时累计到 API Key 的已用额度
- 长任务支持预扣费和结算，多退少补

### 4.8 支付充值

| 场景 | 方式 |
|------|------|
| 内部组织 | 管理员后台手动充值 |
| 外部独立用户 | 在线扫码支付（微信/支付宝） |
| 组织普通成员 | 不自行充值，联系组织管理员 |

### 4.9 数据统计

| 维度 | 指标 |
|------|------|
| 全局 | 总请求数、总Token、总成本、总收入 |
| 按组织 | 各组织的请求数、Token、费用 |
| 按模型 | 各模型的调用量、Token消耗、费用 |
| 按渠道 | 调用量、成功率、平均延迟 |
| 按时间 | 今日/7天/30天/90天 |
| 利润分析 | 按模型/组织的收入、成本、毛利、毛利率 |

### 4.10 告警中心

| 功能 | 说明 |
|------|------|
| 告警规则 | 自定义监控指标、条件、时间窗口 |
| 渠道告警 | 渠道 down 时自动通知 |
| 模型告警 | 模型所有渠道不可用时通知 |
| 余额告警 | 组织/用户余额低于阈值时通知 |
| 通知渠道 | 钉钉、飞书、企业微信 Webhook |

### 4.11 订阅管理

| 功能 | 说明 |
|------|------|
| 套餐定义 | 创建订阅套餐（Token/请求/金额额度） |
| 用户订阅 | 用户购买套餐，自动分配额度 |
| 自动续期 | 到期自动续费 |
| 额度重置 | 按周期自动重置用量 |

---

## 五、管理后台页面

| 页面 | 可见角色 | 功能 |
|------|---------|------|
| 登录页 | 所有 | 登录 |
| 概览仪表盘 | 所有 | 关键指标 + 图表（按角色展示不同数据） |
| 渠道管理 | super_admin | 渠道列表、测试、同步、测速、余额查询 |
| 模型管理 | super_admin | 发布模型、定价、渠道绑定、可用性检测 |
| 模型别名 | super_admin | 全局模型别名映射 |
| 模型定价 | super_admin | 批量查看和修改模型定价 |
| 组织管理 | super_admin | 组织 CRUD、充值 |
| 用户管理 | super_admin, org_admin | 用户 CRUD |
| API 密钥 | 所有 | 独立用户管理自己的 Key；组织管理员给组织成员分配 Key |
| 用量统计 | 所有 | 用量日志 + 汇总（按角色隔离） |
| 利润分析 | super_admin | 按模型/组织的收入成本分析 |
| 操作审计 | super_admin | 管理操作日志 |
| 安全日志 | 所有（按角色隔离） | 登录、密码变更等安全事件 |
| 调用分析 | super_admin | 错误率、延迟分析 |
| 告警中心 | super_admin | 告警规则管理 |
| 订阅管理 | super_admin | 套餐和订阅管理 |
| 任务中心 | 所有 | 异步任务状态（按角色隔离） |
| 系统设置 | super_admin | 全局配置 |
| 模型市场 | 所有 | 浏览可用模型和价格 |
| Playground | 所有 | 在线测试对话 |
| 接入文档 | 所有 | API 接入指南 |
| 充值中心 | 独立用户、必要的管理员运营入口 | 在线充值 |
| 我的订阅 | 所有 | 查看订阅状态 |
| Midjourney | 所有 | 图像生成 |

---

## 六、供应商适配

| 供应商类型 | 协议 | 说明 |
|-----------|------|------|
| `openai` | OpenAI API | 直接转发，最通用 |
| `anthropic` | Anthropic Messages API | 自动转换 OpenAI ↔ Anthropic 格式 |
| `gemini` | Google Gemini API | 自动转换 OpenAI ↔ Gemini 格式 |
| `azure` | Azure OpenAI | OpenAI 格式 + 部署名映射 |
| `deepseek` | OpenAI 兼容 | 直接转发 |
| `zhipu` | OpenAI 兼容 | 直接转发 |
| `qwen` | OpenAI 兼容 | 直接转发 |
| `moonshot` | OpenAI 兼容 | 直接转发 |
| `siliconflow` | OpenAI 兼容 | 直接转发 |
| `ollama` | OpenAI 兼容 | 本地部署模型 |
| `vllm` | OpenAI 兼容 | 自建推理服务 |
| `custom` | OpenAI 兼容 | 任何兼容服务 |

新增供应商至少需要实现 `ProviderAdapter` 基类，并根据模型协议支持不同端点：
- `chat_completions()` — 非流式对话
- `chat_completions_stream()` — 流式对话
- `embeddings()` — 向量嵌入
- 需要时扩展 `images` / `responses` / 视频长任务协议

---

## 七、技术架构

```
                    ┌─────────────────────────────────────────┐
                    │              用户 / 应用                  │
                    │  (OpenAI SDK / HTTP / 管理后台浏览器)      │
                    └──────────────┬──────────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────────┐
                    │         OGLLMAPI Gateway                 │
                    │                                          │
                    │  ┌─────────┐  ┌─────────┐  ┌─────────┐ │
                    │  │ /v1/*   │  │ /api/*  │  │   Web   │ │
                    │  │ API代理  │  │ 管理API │  │  前端   │ │
                    │  └────┬────┘  └────┬────┘  └─────────┘ │
                    │       │            │                     │
                    │  ┌────▼────────────▼────┐               │
                    │  │     Core Engine       │               │
                    │  │ Auth │ Router│Billing │               │
                    │  │ RateLimit │ Scheduler │               │
                    │  │ ModelSync │ Alerts    │               │
                    │  └──────────┬───────────┘               │
                    │             │                             │
                    │  ┌──────────▼───────────┐               │
                    │  │   Provider Adapters   │               │
                    │  │ OpenAI │ Anthropic    │               │
                    │  │ Gemini │ Azure │ ...  │               │
                    │  └──────────┬───────────┘               │
                    └─────────────┼───────────────────────────┘
                                  │
              ┌───────────────────┼───────────────────┐
              ▼                   ▼                   ▼
     ┌──────────────┐   ┌──────────────┐    ┌──────────────┐
     │  OpenAI API  │   │ Anthropic API│    │ DeepSeek API │
     │  Azure API   │   │ Gemini API   │    │  自建 vLLM   │
     └──────────────┘   └──────────────┘    └──────────────┘
```

**技术栈：**

| 层 | 技术 |
|----|------|
| 后端框架 | Python 3.12 + FastAPI |
| 数据库 | PostgreSQL 16 |
| 缓存/限流 | Redis 7 |
| ORM | SQLAlchemy 2.0 (async) |
| 定时任务 | APScheduler |
| HTTP 客户端 | httpx (async, HTTP/2) |
| 认证 | JWT (python-jose) |
| 前端 | Vue 3 + Element Plus + Vite |
| 前端设计 | Vercel/Linear 极简风格 |
| 部署 | Docker Compose |

---

## 八、数据模型

```
organizations (组织)
├── id, name, type(internal/external)
├── balance(余额), quota(额度上限)
├── rate_limit(RPM限制)
└── is_active

users (用户)
├── id, username, email, hashed_password
├── role(super_admin/org_admin/user)
├── org_id → organizations
├── balance(个人余额), group(用户组)
└── is_active

api_keys (API密钥)
├── id, name, key(sk-og-xxx)
├── user_id → users, org_id → organizations
├── allowed_models, allowed_ips
├── rate_limit, quota, used_amount
└── is_active, expires_at

channels (渠道)
├── id, name, provider(类型)
├── base_url, api_key(上游凭证)
├── priority, weight, group, tags
├── status(active/degraded/down)
├── consecutive_failures, max_failures
├── max_concurrency, timeout_seconds
├── error_rate_threshold, cooldown_seconds
├── auto_sync_enabled, sync_interval_seconds
├── last_synced_at, sync_status
└── is_active

channel_models (渠道库存 — 渠道可提供的模型列表)
├── id, channel_id → channels
├── model_name, upstream_model
├── input_price, output_price, price_per_request
├── endpoint_type, protocol_profile, test_payload
└── is_active

published_models (发布模型 — 对外提供的模型定义)
├── id, model_id(唯一对外标识)
├── display_name, description, category
├── input_price, output_price, price_per_request(兼容旧字段)
├── cost_* / cap_* / sale_* 三层价格
├── markup_ratio, pricing_mode, pricing_rules
├── context_length
├── is_published(上下架)
├── test_status(ok/failed/untested)
├── test_error, test_latency_ms, tested_at
└── created_at, updated_at

model_providers (模型-渠道绑定)
├── id
├── published_model_id → published_models
├── channel_id → channels
├── upstream_model(上游模型名)
├── endpoint_type, protocol_profile, test_payload
├── priority(路由优先级)
└── is_active

model_aliases (模型别名)
├── id, alias(公开别名)
├── target_model(目标模型)
└── is_active

usage_logs (用量日志)
├── id, request_id
├── api_key_id, user_id, org_id, channel_id
├── model, upstream_model, request_type
├── prompt_tokens, completion_tokens, total_tokens
├── cost(成本), charge(收入)
├── billed_requests, billed_seconds, billing_unit
├── pricing_mode_snapshot, markup_ratio_snapshot
├── cost_* / cap_* / sale_*_snapshot
├── status, latency_ms, ttft_ms, is_stream
├── error_message, request_body, response_body
└── created_at
```

---

## 九、定时任务

| 任务 | 间隔 | 功能 |
|------|------|------|
| 健康检查 | 60s | 检测所有渠道可用性，自动标记 down/恢复 |
| 模型可用性 | 60s | 检查所有已发布模型是否有可用渠道 |
| 错误率检查 | 120s | 检测渠道错误率，超阈值自动禁用 |
| 模型同步 | 300s | 对开启自动同步的渠道拉取模型列表 |
| 告警评估 | 300s | 评估所有告警规则 |
| 订阅维护 | 600s | 过期处理、额度重置、自动续期 |
| 定价同步 | 3600s | 同步默认定价表到未定价模型 |
| 缓存清理 | 1800s | 清理过期磁盘缓存 |

---

## 十、部署与测试

见 [仓库首页](../../README.md) 的本地启动和测试说明。
