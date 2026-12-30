"""调用档案对应的 SKU 规格约束与公开 API 参考。

SKU 规格只维护影响可售规格或计费的少量字段；公开 API 参考则记录平台
已明确支持的请求/响应字段。两者都跟随调用档案维护，不能让用户为了接入
一个发布模型还要去反查上游供应商文档。
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException


SKU_PROFILE_SPECS: dict[str, dict[str, Any]] = {
    "vidu_text2video": {
        "pricing_mode": "second",
        "resolution_options": ("540p", "720p", "1080p"),
        "duration": {"min": 1, "max": 16, "step": 1, "default": 5},
    },
    "vidu_img2video": {
        "pricing_mode": "second",
        "resolution_options": ("540p", "720p", "1080p"),
        "duration": {"min": 1, "max": 16, "step": 1, "default": 5},
    },
    "vidu_text2image": {
        "pricing_mode": "request",
        "resolution_options": ("1080p", "2K", "4K"),
    },
    "kling_text2image": {
        "pricing_mode": "request",
        "resolution_options": ("1k", "2k"),
    },
}


# ``protocol_profile`` 描述的是渠道的上游适配方式，而不是用户接口。
# 例如 Vidu 原厂和 DMX 的 Vidu 转发都可以承接同一份“Vidu 文生视频”
# 模型调用规范，但两者向上游提交请求的路径与字段组织并不相同。
#
# 这里保留一份很小、显式的映射表：新增渠道适配只有在已验证能够完整承接
# 对外规范后才可以加入。不能把 responses_default 这类通用档案放进来，否则
# 会把未经验证的媒体请求错误地当作可故障切换的渠道。
UPSTREAM_PROFILE_PUBLIC_CONTRACTS: dict[str, str] = {
    "dmx_vidu_text2video": "vidu_text2video",
}

PUBLIC_CONTRACT_LABELS: dict[str, str] = {
    "openai_embedding": "OpenAI 兼容向量",
    "openai_image": "OpenAI 兼容图像生成",
    "responses_media": "平台异步媒体任务",
    "dmx_responses_image": "异步图片任务",
    "vidu_text2video": "Vidu 文生视频",
    "vidu_img2video": "Vidu 图生视频",
    "vidu_text2image": "Vidu 文生图",
    "kling_text2image": "Kling 文生图",
}

UPSTREAM_ADAPTER_LABELS: dict[str, str] = {
    "responses_default": "通用 Responses",
    "responses_media": "通用异步媒体任务",
    "dmx_vidu_text2video": "DMX · Vidu 文生视频",
    "vidu_text2video": "Vidu 原厂 · 文生视频",
    "vidu_img2video": "Vidu 原厂 · 图生视频",
    "vidu_text2image": "Vidu 原厂 · 文生图",
    "kling_text2image": "Kling 原厂 · 文生图",
}


def public_contract_profile_for_upstream_profile(protocol_profile: str | None) -> str:
    """将渠道内部适配方式归一为用户可见的模型调用规范。"""
    profile = str(protocol_profile or "").strip()
    return UPSTREAM_PROFILE_PUBLIC_CONTRACTS.get(profile, profile)


def upstream_profile_supports_public_contract(
    public_contract_profile: str | None,
    upstream_protocol_profile: str | None,
) -> bool:
    """判断某渠道适配方式是否已声明可承接某份模型调用规范。"""
    expected = str(public_contract_profile or "").strip()
    actual = public_contract_profile_for_upstream_profile(upstream_protocol_profile)
    return not expected or expected == actual


def public_contract_label(protocol_profile: str | None) -> str:
    profile = public_contract_profile_for_upstream_profile(protocol_profile)
    return PUBLIC_CONTRACT_LABELS.get(profile, profile or "通用模型调用")


def upstream_adapter_label(protocol_profile: str | None) -> str:
    profile = str(protocol_profile or "").strip()
    return UPSTREAM_ADAPTER_LABELS.get(profile, profile or "未配置")


# 公开文档只列平台已经映射、测试过的字段。未列字段不等于永远不能被适配器
# 透传，但不构成稳定的接入承诺；一旦确认新字段，将它补到此处即可同步文档。
_COMMON_ASYNC_RESPONSE_FIELDS = (
    {"name": "id", "type": "string", "description": "平台响应 ID，与 task_id 相同"},
    {"name": "object", "type": "string", "description": "固定为 response"},
    {"name": "status", "type": "string", "description": "提交成功时为 running"},
    {"name": "model", "type": "string", "description": "本次使用的对外发布模型 ID"},
    {"name": "task_id", "type": "string", "description": "平台任务 ID，用于查询任务状态"},
)

_COMMON_TASK_FIELDS = (
    {"name": "task.id", "type": "string", "description": "平台任务 ID"},
    {"name": "task.task_type", "type": "string", "description": "任务类型，例如 video 或 image"},
    {"name": "task.model_name", "type": "string | null", "description": "本次使用的对外发布模型 ID"},
    {"name": "task.action", "type": "string | null", "description": "任务动作标识；媒体任务通常与公开模型一致"},
    {"name": "task.status", "type": "string", "description": "pending / running / success / failed / cancelled"},
    {"name": "task.progress", "type": "integer", "description": "平台任务进度 0–100；上游未提供真实进度时为平台估算值"},
    {"name": "task.result_url", "type": "string | null", "description": "success 时的视频或图片结果地址；可能是 /videos/... 相对路径，访问时拼接当前 API Host。"},
    {"name": "task.error_message", "type": "string | null", "description": "failed 时的可读错误信息"},
    {"name": "task.created_at", "type": "string", "description": "平台创建任务的时间（ISO 8601）"},
    {"name": "task.started_at", "type": "string | null", "description": "平台开始处理任务的时间（ISO 8601）"},
    {"name": "task.completed_at", "type": "string | null", "description": "任务成功、失败或取消后的完成时间（ISO 8601）"},
)

_COMMON_VIDEO_PARAMETERS = (
    {
        "name": "aspect_ratio",
        "type": "string",
        "description": "画面比例；q3 支持 16:9、9:16、3:4、4:3、1:1，未传默认 16:9。",
        "example": "16:9",
    },
    {
        "name": "seed",
        "type": "integer",
        "description": "随机种子；0 或未传表示随机。",
        "example": 0,
    },
    {
        "name": "movement_amplitude",
        "type": "string",
        "description": "运动幅度：auto、small、medium、large。Vidu q2/q3 系列可能忽略该字段。",
        "example": "auto",
    },
    {
        "name": "watermark",
        "type": "boolean",
        "description": "是否请求生成带水印的结果。",
        "example": False,
    },
    {
        "name": "wm_position",
        "type": "integer",
        "description": "水印位置：1 左上、2 右上、3 右下、4 左下。",
        "example": 3,
    },
    {
        "name": "wm_url",
        "type": "string",
        "description": "自定义水印图片的公网 URL。",
    },
    {
        "name": "payload",
        "type": "string",
        "description": "业务透传标识；平台不参与处理，最长 1,048,576 个字符。",
    },
    {
        "name": "meta_data",
        "type": "string",
        "description": "业务元数据 JSON 字符串；平台不参与处理。",
    },
)

_RESTRICTED_VIDEO_PARAMETERS = (
    {
        "name": "audio",
        "type": "boolean",
        "description": "可能改变音视频生成成本；基础 SKU 未配置时不支持。",
    },
    {
        "name": "audio_type",
        "type": "string",
        "description": "依赖音视频直出能力；基础 SKU 未配置时不支持。",
    },
    {
        "name": "voice_id",
        "type": "string",
        "description": "依赖音视频直出能力；基础 SKU 未配置时不支持。",
    },
    {
        "name": "bgm",
        "type": "boolean",
        "description": "可能改变生成成本；基础 SKU 未配置时不支持。",
    },
    {
        "name": "off_peak",
        "type": "boolean",
        "description": "错峰模式具有独立价格和时效；基础 SKU 未配置时不支持。",
    },
    {
        "name": "is_rec",
        "type": "boolean",
        "description": "推荐提示词可能产生额外积分消耗；基础 SKU 未配置时不支持。",
    },
    {
        "name": "callback_url",
        "type": "string",
        "description": "平台统一任务接口暂不支持上游直连回调；请使用 GET /v1/tasks/{task_id} 查询任务状态。",
        "restriction": "platform",
    },
)


PROFILE_API_REFERENCES: dict[str, dict[str, Any]] = {
    "openai_embedding": {
        "title": "向量生成",
        "public_request_style": "openai_embeddings",
        "request_method": "POST",
        "request_path": "/v1/embeddings",
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID，不是上游模型名。"},
            {"name": "input", "type": "string | array<string>", "required": True, "description": "需要向量化的文本；可传单条字符串或字符串数组。"},
        ),
        "passthrough_parameters": (
            {"name": "dimensions", "type": "integer", "description": "可选输出维度；仅当当前模型支持时生效。"},
            {"name": "encoding_format", "type": "string", "description": "向量编码格式，通常为 float 或 base64。"},
            {"name": "user", "type": "string", "description": "终端用户标识，可用于审计或风控。"},
        ),
        "blocked_parameters": (),
        "response_fields": (
            {"name": "object", "type": "string", "description": "固定为 list。"},
            {"name": "data[].object", "type": "string", "description": "固定为 embedding。"},
            {"name": "data[].embedding", "type": "array<number>", "description": "模型返回的向量数组。"},
            {"name": "data[].index", "type": "integer", "description": "对应输入数组中的位置。"},
            {"name": "model", "type": "string", "description": "本次使用的对外发布模型 ID。"},
            {"name": "usage.prompt_tokens", "type": "integer", "description": "输入消耗 token 数。"},
            {"name": "usage.total_tokens", "type": "integer", "description": "总消耗 token 数。"},
        ),
        "task_fields": (),
    },
    "openai_image": {
        "title": "图像生成",
        "public_request_style": "openai_images",
        "request_method": "POST",
        "request_path": "/v1/images/generations",
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID，不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": True, "description": "图片生成提示词。"},
        ),
        "passthrough_parameters": (
            {"name": "n", "type": "integer", "description": "生成图片数量；平台当前按单张稳定结算，默认 1。"},
            {"name": "size", "type": "string", "description": "期望图片尺寸，例如 1024x1024；不支持的模型会由平台按契约处理。"},
            {"name": "response_format", "type": "string", "description": "返回格式，通常为 url 或 b64_json。"},
            {"name": "watermark", "type": "boolean", "description": "是否请求带水印结果；不同模型可能忽略该字段。"},
            {"name": "user", "type": "string", "description": "终端用户标识，可用于审计或风控。"},
        ),
        "blocked_parameters": (),
        "response_fields": (
            {"name": "created", "type": "integer", "description": "结果创建时间戳。"},
            {"name": "data[].url", "type": "string", "description": "生成图片 URL；当请求 base64 返回时可能为空。"},
            {"name": "data[].b64_json", "type": "string", "description": "Base64 图片内容；当返回 URL 时可能为空。"},
            {"name": "usage", "type": "object", "description": "若上游返回用量，平台会透传用于审计。"},
        ),
        "task_fields": (),
    },
    "dmx_responses_image": {
        "title": "异步图像任务",
        "public_request_style": "model_native",
        "request_method": "POST",
        "request_path": "/v1/responses",
        "adapter_mapping": {
            "provider": "DMXAPI",
            "upstream_method": "POST",
            "upstream_path": "/v1/responses",
            "description": "面向用户保持平台统一任务接口；平台把公开模型 ID、提示词和图片参数转换为 DMX 已验证的 Responses 图像请求，若上游直接返回图片 URL，则后台提交后直接完成本地任务。",
            "rows": (
                {"platform": "model", "upstream": "model", "description": "用户只传已发布模型 ID；平台路由后改为渠道配置的上游模型名。"},
                {"platform": "prompt", "upstream": "input.messages[].content[].text", "description": "图片提示词会转换为 DMX 上游要求的消息内容。"},
                {"platform": "size / negative_prompt / watermark / seed", "upstream": "parameters 同名字段", "description": "按当前模型固定规格和允许参数处理后透传。"},
            ),
        },
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID（SKU），不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": True, "description": "图片生成提示词。"},
        ),
        "passthrough_parameters": (
            {"name": "size", "type": "string", "description": "图片尺寸或规格；固定 SKU 规格优先。", "example": "1024x1024"},
            {"name": "negative_prompt", "type": "string", "description": "可选反向提示词。"},
            {"name": "watermark", "type": "boolean", "description": "是否请求带水印结果；不同上游可能采用各自策略。", "example": False},
            {"name": "seed", "type": "integer", "description": "随机种子；未传时随机。", "example": 0},
        ),
        "blocked_parameters": (
            {
                "name": "callback_url",
                "type": "string",
                "description": "平台统一任务接口暂不支持上游直连回调；请使用 GET /v1/tasks/{task_id} 查询任务状态。",
                "restriction": "platform",
            },
        ),
        "response_fields": _COMMON_ASYNC_RESPONSE_FIELDS,
        "task_fields": _COMMON_TASK_FIELDS,
    },
    "responses_media": {
        "title": "异步媒体任务",
        "public_request_style": "model_native",
        "request_method": "POST",
        "request_path": "/v1/responses",
        "adapter_mapping": {
            "provider": "平台媒体适配器",
            "upstream_method": "POST",
            "upstream_path": "由绑定渠道决定",
            "description": "这是平台内部的适配过程。对外文档使用统一的任务字段；平台在鉴权、SKU 校验、计费预扣和渠道路由后，将请求转换为当前绑定渠道的实际协议。",
            "rows": (
                {"platform": "model", "upstream": "渠道模型名", "description": "用户只传已发布模型 ID；平台按绑定关系选择实际上游模型。"},
                {"platform": "prompt", "upstream": "input.prompt / prompt", "description": "文本提示词会被映射到当前渠道的提示词字段。"},
                {"platform": "audio_url / negative_prompt", "upstream": "input 同名字段", "description": "当前已验证用于 wan2.6 文生视频；未使用时可省略。"},
                {"platform": "size / duration / prompt_extend / shot_type / watermark / seed", "upstream": "parameters 同名字段", "description": "媒体生成参数按当前模型支持能力透传；固定 SKU 规格优先。"},
            ),
        },
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID（SKU），不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": True, "description": "文生视频提示词；wan2.6-t2v 支持中英文，超过上游限制会由上游截断或拒绝。"},
            {"name": "audio_url", "type": "string", "required": False, "description": "可选音频公网 URL；当前 wan2.6-t2v 支持 HTTP/HTTPS 音频链接，未传则纯文本生成视频。"},
            {"name": "negative_prompt", "type": "string", "required": False, "description": "可选反向提示词，用来描述不希望出现在视频中的内容。"},
        ),
        "passthrough_parameters": (
            {
                "name": "size",
                "type": "string",
                "description": "生成视频分辨率，格式为 宽*高。wan2.6-t2v 常用 1280*720、720*1280、960*960、1920*1080、1080*1920 等。",
                "example": "1280*720",
            },
            {
                "name": "duration",
                "type": "integer",
                "description": "生成视频时长，单位秒；wan2.6-t2v 支持 2 到 15 的整数，默认 5。",
                "example": 5,
            },
            {
                "name": "prompt_extend",
                "type": "boolean",
                "description": "是否开启提示词智能改写；开启后短提示词效果通常更稳定，但会增加耗时。",
                "example": True,
            },
            {
                "name": "shot_type",
                "type": "string",
                "description": "镜头类型；wan2.6-t2v 在 prompt_extend=true 时支持 single 单镜头或 multi 多镜头，默认 single。",
                "example": "single",
            },
            {
                "name": "watermark",
                "type": "boolean",
                "description": "是否添加水印标识；不同渠道或模型可能采用各自的水印策略。",
                "example": False,
            },
            {
                "name": "seed",
                "type": "integer",
                "description": "随机种子，取值范围由模型决定；wan2.6-t2v 支持 0 到 2147483647，未传时随机。",
                "example": 0,
            },
        ),
        "blocked_parameters": (
            {
                "name": "callback_url",
                "type": "string",
                "description": "平台统一任务接口暂不支持上游直连回调；请使用 GET /v1/tasks/{task_id} 查询任务状态。",
                "restriction": "platform",
            },
        ),
        "response_fields": _COMMON_ASYNC_RESPONSE_FIELDS,
        "task_fields": _COMMON_TASK_FIELDS,
    },
    "vidu_text2video": {
        "title": "文生视频",
        "public_request_style": "model_native",
        "request_method": "POST",
        "request_path": "/v1/responses",
        "adapter_mapping": {
            "provider": "Vidu 原厂",
            "upstream_method": "POST",
            "upstream_path": "/ent/v2/text2video",
            "description": "这是平台内部的适配过程。对外文档使用模型原生字段；平台在鉴权、SKU 校验和计费后，将其转换为渠道实际请求。用户始终只调用本平台接口。",
            "rows": (
                {"platform": "model", "upstream": "model", "description": "对外 SKU 先由路由绑定为该渠道配置的上游模型名。"},
                {"platform": "prompt", "upstream": "prompt", "description": "直接作为 Vidu 提示词。"},
                {"platform": "duration", "upstream": "duration", "description": "按 SKU 允许范围校验后传入，按秒结算。"},
                {"platform": "resolution / 固定 resolution", "upstream": "resolution", "description": "固定 SKU 规格优先，避免用户用低价 SKU 请求更高分辨率。"},
                {"platform": "aspect_ratio", "upstream": "aspect_ratio", "description": "按原值传入；未传时由调用档案使用默认比例。"},
                {"platform": "其他已支持字段", "upstream": "同名字段", "description": "如 style、seed、watermark、wm_position、wm_url、payload、meta_data。"},
            ),
        },
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID（SKU），不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": True, "description": "视频文本提示词。"},
        ),
        "passthrough_parameters": (
            {
                "name": "style",
                "type": "string",
                "description": "视频风格：general 或 anime。Vidu q2/q3 系列可能忽略该字段。",
                "example": "general",
            },
            *_COMMON_VIDEO_PARAMETERS,
        ),
        "blocked_parameters": _RESTRICTED_VIDEO_PARAMETERS,
        "response_fields": _COMMON_ASYNC_RESPONSE_FIELDS,
        "task_fields": _COMMON_TASK_FIELDS,
    },
    "vidu_img2video": {
        "title": "图生视频",
        "public_request_style": "model_native",
        "request_method": "POST",
        "request_path": "/v1/responses",
        "adapter_mapping": {
            "provider": "Vidu 原厂",
            "upstream_method": "POST",
            "upstream_path": "/ent/v2/reference2video",
            "description": "这是平台内部的适配过程。对外文档使用模型原生字段；平台会将文本、参考图和 SKU 规格转换为渠道请求后提交，用户无需也不能携带渠道 Token。",
            "rows": (
                {"platform": "model", "upstream": "model", "description": "对外 SKU 路由为渠道已配置的上游模型名。"},
                {"platform": "prompt", "upstream": "prompt", "description": "文本提示词。"},
                {"platform": "images[]", "upstream": "images[]", "description": "Vidu 参考图列表，至少需要一张。"},
                {"platform": "duration", "upstream": "duration", "description": "按 SKU 允许范围校验后传入，按秒结算。"},
                {"platform": "resolution / 固定 resolution", "upstream": "resolution", "description": "固定 SKU 规格优先。"},
                {"platform": "其他已支持字段", "upstream": "同名字段", "description": "例如 aspect_ratio、seed、watermark 等。"},
            ),
        },
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID（SKU），不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": False, "description": "视频文本提示词。"},
            {"name": "images", "type": "array<string>", "required": True, "description": "参考图的公网 URL 或 data URI Base64；必须至少提供一张，不能使用本地路径或浏览器 Blob URL。"},
        ),
        "passthrough_parameters": _COMMON_VIDEO_PARAMETERS,
        "blocked_parameters": _RESTRICTED_VIDEO_PARAMETERS,
        "response_fields": _COMMON_ASYNC_RESPONSE_FIELDS,
        "task_fields": _COMMON_TASK_FIELDS,
    },
    "vidu_text2image": {
        "title": "文生图 / 参考生图",
        "public_request_style": "model_native",
        "request_method": "POST",
        "request_path": "/v1/responses",
        "adapter_mapping": {
            "provider": "Vidu 原厂",
            "upstream_method": "POST",
            "upstream_path": "/ent/v2/reference2image",
            "description": "这是平台内部的适配过程。对外文档使用模型原生字段；平台会将它们转换为渠道的 prompt、images、aspect_ratio、resolution 等字段，用户只使用本平台 API Key。",
            "rows": (
                {"platform": "model", "upstream": "model", "description": "对外 SKU 路由为渠道已配置的上游模型名。"},
                {"platform": "prompt", "upstream": "prompt", "description": "取文本输入作为 Vidu 图片提示词。"},
                {"platform": "images[]", "upstream": "images[]", "description": "按需收集为 Vidu 参考图列表。"},
                {"platform": "resolution / 固定 resolution", "upstream": "resolution", "description": "固定 SKU 规格优先，按次计费。"},
                {"platform": "aspect_ratio", "upstream": "aspect_ratio", "description": "按原值传入。"},
                {"platform": "seed / payload", "upstream": "同名字段", "description": "由适配器原样传给 Vidu。"},
            ),
        },
        "request_fields": (
            {"name": "model", "type": "string", "required": True, "description": "使用已发布的对外模型 ID（SKU），不是上游模型名。"},
            {"name": "prompt", "type": "string", "required": True, "description": "图片文本提示词。"},
            {"name": "images", "type": "array<string>", "required": False, "description": "可选参考图的公网 URL 或 data URI Base64；Vidu q2 最多 7 张。"},
        ),
        "passthrough_parameters": (
            {
                "name": "aspect_ratio",
                "type": "string",
                "description": "画面比例；q2 支持 16:9、9:16、1:1、3:4、4:3、21:9、2:3、3:2，未传默认 16:9。",
                "example": "16:9",
            },
            {"name": "seed", "type": "integer", "description": "随机种子；0 或未传表示随机。", "example": 0},
            {"name": "payload", "type": "string", "description": "业务透传标识；平台不参与处理，最长 1,048,576 个字符。"},
        ),
        "blocked_parameters": (),
        "response_fields": _COMMON_ASYNC_RESPONSE_FIELDS,
        "task_fields": _COMMON_TASK_FIELDS,
    },
}


def sku_profile_spec(protocol_profile: str | None) -> dict[str, Any] | None:
    """返回调用档案的 SKU 规格模板；未知档案保持兼容，不强加字段表。"""
    profile = public_contract_profile_for_upstream_profile(protocol_profile)
    return SKU_PROFILE_SPECS.get(profile)


def public_api_reference(protocol_profile: str | None) -> dict[str, Any] | None:
    """返回调用档案的对外 API 参考，避免将可变全局对象传给请求链路。"""
    from copy import deepcopy

    profile = public_contract_profile_for_upstream_profile(protocol_profile)
    reference = PROFILE_API_REFERENCES.get(profile)
    return deepcopy(reference) if reference else None


def restricted_parameter_reasons(protocol_profile: str | None) -> dict[str, dict[str, str]]:
    """返回当前公开契约禁止自由传入的字段及限制原因。

    大部分字段受限是因为会改变成本，必须先落成独立 SKU；少数属于平台任务
    契约本身暂未提供的能力（例如上游直连回调）。两者都必须在入站时拒绝，
    否则公开文档的承诺与真实执行会不一致。
    """
    profile = public_contract_profile_for_upstream_profile(protocol_profile)
    reference = PROFILE_API_REFERENCES.get(profile) or {}
    return {
        str(item.get("name")): {
            "description": str(item.get("description")),
            "restriction": str(item.get("restriction") or "sku"),
        }
        for item in reference.get("blocked_parameters", ())
        if isinstance(item, dict) and item.get("name")
    }


def price_sensitive_parameter_reasons(protocol_profile: str | None) -> dict[str, str]:
    """兼容旧调用方：只返回需要独立 SKU 的价格敏感字段。"""
    return {
        name: item["description"]
        for name, item in restricted_parameter_reasons(protocol_profile).items()
        if item["restriction"] == "sku"
    }


def _number(value: Any, label: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"{label} 必须是数字") from exc


def validate_sku_profile_configuration(
    protocol_profile: str | None,
    pricing_mode: str,
    fixed_parameters: dict | None,
    allowed_parameters: dict | None,
) -> None:
    """校验已支持原生档案的 SKU 规格。

    固定规格必须在创建时明确，不能依赖适配器运行时默认值；否则管理员录入的
    成本可能与真正提交到上游的规格不一致。未知调用档案不在这里拒绝，仍可沿用
    通用/OpenAI 兼容模型的自由配置方式。
    """
    spec = sku_profile_spec(protocol_profile)
    if not spec:
        return

    expected_mode = spec["pricing_mode"]
    if pricing_mode != expected_mode:
        label = "按秒" if expected_mode == "second" else "按次"
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 的成本单位必须为“{label}”")

    fixed = fixed_parameters or {}
    platform_only = {
        name
        for name, item in restricted_parameter_reasons(protocol_profile).items()
        if item["restriction"] == "platform"
    }
    configured_platform_only = platform_only.intersection(fixed).union(
        platform_only.intersection(allowed_parameters or {})
    )
    if configured_platform_only:
        fields = "、".join(sorted(configured_platform_only))
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 暂不支持配置：{fields}")

    resolution = str(fixed.get("resolution") or "").strip()
    options = spec.get("resolution_options") or ()
    if not resolution:
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 必须选择固定清晰度")
    if resolution not in options:
        allowed = "、".join(options)
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 的固定清晰度仅支持：{allowed}")

    duration_spec = spec.get("duration")
    if not duration_spec:
        return

    rule = (allowed_parameters or {}).get("duration")
    if not isinstance(rule, dict):
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 必须配置用户可选时长")

    minimum = _number(rule.get("min"), "时长最短值")
    maximum = _number(rule.get("max"), "时长最长值")
    default = _number(rule.get("default"), "时长默认值")
    step = _number(rule.get("step", duration_spec["step"]), "时长步长")
    if minimum < duration_spec["min"] or maximum > duration_spec["max"] or minimum > maximum:
        raise HTTPException(
            status_code=422,
            detail=f"调用档案 {protocol_profile} 的时长范围必须在 {duration_spec['min']}–{duration_spec['max']} 秒内",
        )
    if default < minimum or default > maximum:
        raise HTTPException(status_code=422, detail="时长默认值必须位于允许范围内")
    if step != duration_spec["step"]:
        raise HTTPException(status_code=422, detail=f"调用档案 {protocol_profile} 的时长步长必须为 {duration_spec['step']} 秒")
