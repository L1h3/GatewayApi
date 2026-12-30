#!/usr/bin/env python3
"""
从 new-api 站点批量导入模型到 OGLLMAPI

用法:
  python scripts/import_from_newapi.py \
    --newapi-url http://host.docker.internal:3000 \
    --newapi-key sk-xxxxxxx \
    --ogllmapi-url http://localhost:8100 \
    --ogllmapi-user admin \
    --ogllmapi-pass admin123456 \
    --channel-name "NewAPI渠道"

原理:
  1. 通过 new-api 的 /v1/models 获取所有可用模型
  2. 在 OGLLMAPI 创建一个 OpenAI 兼容渠道，base_url 指向 new-api
  3. 所有模型都通过这个渠道转发，new-api 内部做二次路由
"""

import argparse
import json
import sys

import httpx

# 默认定价（如果 new-api 没有返回价格信息）
DEFAULT_PRICING = {
    "gpt-4o": (2.5, 10.0),
    "gpt-4o-mini": (0.15, 0.6),
    "gpt-4-turbo": (10.0, 30.0),
    "gpt-3.5-turbo": (0.5, 1.5),
    "claude-3.5-sonnet": (3.0, 15.0),
    "claude-3-haiku": (0.25, 1.25),
    "gemini-1.5-pro": (1.25, 5.0),
    "gemini-1.5-flash": (0.075, 0.3),
    "deepseek-chat": (0.27, 1.1),
}


def get_default_price(model_name: str) -> tuple:
    """获取模型默认定价"""
    if model_name in DEFAULT_PRICING:
        return DEFAULT_PRICING[model_name]
    for prefix, price in DEFAULT_PRICING.items():
        if model_name.startswith(prefix):
            return price
    return (1.0, 2.0)  # 兜底定价


def main():
    parser = argparse.ArgumentParser(description="从 new-api 导入模型到 OGLLMAPI")
    parser.add_argument("--newapi-url", required=True, help="new-api 地址 (如 http://host.docker.internal:3000)")
    parser.add_argument("--newapi-key", required=True, help="new-api 的 API Key (sk-xxx)")
    parser.add_argument("--ogllmapi-url", default="http://localhost:8100", help="OGLLMAPI 地址")
    parser.add_argument("--ogllmapi-user", default="admin", help="OGLLMAPI 管理员用户名")
    parser.add_argument("--ogllmapi-pass", default="admin123456", help="OGLLMAPI 管理员密码")
    parser.add_argument("--channel-name", default="NewAPI渠道", help="渠道名称")
    parser.add_argument("--priority", type=int, default=10, help="渠道优先级")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不实际创建")
    args = parser.parse_args()

    client = httpx.Client(timeout=30)

    # ── Step 1: 从 new-api 获取模型列表 ──
    print(f"\n[1/4] 从 new-api 获取模型列表: {args.newapi_url}")
    try:
        resp = client.get(
            f"{args.newapi_url}/v1/models",
            headers={"Authorization": f"Bearer {args.newapi_key}"},
        )
        resp.raise_for_status()
        models_data = resp.json().get("data", [])
    except Exception as e:
        print(f"  ✗ 获取模型失败: {e}")
        sys.exit(1)

    model_ids = [m["id"] for m in models_data if m.get("id")]
    print(f"  ✓ 获取到 {len(model_ids)} 个模型")

    if not model_ids:
        print("  ✗ 没有可用模型，请先在 new-api 中配置渠道")
        sys.exit(1)

    for m in model_ids:
        inp, out = get_default_price(m)
        print(f"    - {m}  (${inp}/{out} per 1M tokens)")

    # ── Step 2: 登录 OGLLMAPI ──
    print(f"\n[2/4] 登录 OGLLMAPI: {args.ogllmapi_url}")
    try:
        resp = client.post(
            f"{args.ogllmapi_url}/api/auth/login",
            json={"username": args.ogllmapi_user, "password": args.ogllmapi_pass},
        )
        resp.raise_for_status()
        token = resp.json()["access_token"]
        print(f"  ✓ 登录成功")
    except Exception as e:
        print(f"  ✗ 登录失败: {e}")
        sys.exit(1)

    headers = {"Authorization": f"Bearer {token}"}

    # ── Step 3: 检查是否已存在同名渠道 ──
    print(f"\n[3/4] 检查已有渠道")
    try:
        resp = client.get(f"{args.ogllmapi_url}/api/admin/channels", headers=headers)
        existing = resp.json()
        existing_names = {ch["name"] for ch in existing}
        if args.channel_name in existing_names:
            print(f"  ⚠ 渠道 '{args.channel_name}' 已存在，将创建新渠道 '{args.channel_name}_2'")
            args.channel_name = f"{args.channel_name}_2"
    except Exception:
        pass

    # ── Step 4: 创建渠道 ──
    print(f"\n[4/4] 创建渠道: {args.channel_name}")

    channel_data = {
        "name": args.channel_name,
        "provider": "openai",  # new-api 兼容 OpenAI 格式
        "base_url": args.newapi_url + "/v1",
        "api_key": args.newapi_key,
        "priority": args.priority,
        "weight": 1,
        "max_failures": 5,
        "timeout_seconds": 120,
        "max_concurrency": 50,
        "description": f"通过 new-api 站点 ({args.newapi_url}) 接入的模型渠道，包含 {len(model_ids)} 个模型",
        "models": [],
    }

    for i, model_id in enumerate(model_ids):
        inp, out = get_default_price(model_id)
        channel_data["models"].append({
            "model_name": model_id,       # OGLLMAPI 对外暴露的名称
            "upstream_model": model_id,    # 发给 new-api 的名称
            "input_price": inp,
            "output_price": out,
            "fallback_priority": 0,
        })

    if args.dry_run:
        print("\n  [DRY RUN] 将创建以下渠道:")
        print(json.dumps(channel_data, indent=2, ensure_ascii=False))
        return

    try:
        resp = client.post(
            f"{args.ogllmapi_url}/api/admin/channels",
            headers=headers,
            json=channel_data,
        )
        resp.raise_for_status()
        result = resp.json()
        print(f"  ✓ 渠道创建成功!")
        print(f"    ID: {result.get('id')}")
        print(f"    名称: {result.get('name')}")
        print(f"    模型数: {len(result.get('models', []))}")
    except Exception as e:
        detail = ""
        try:
            detail = resp.json().get("detail", "")
        except Exception:
            pass
        print(f"  ✗ 创建失败: {e} {detail}")
        sys.exit(1)

    # ── 完成 ──
    print(f"\n{'='*60}")
    print(f"导入完成!")
    print(f"")
    print(f"  new-api 地址:    {args.newapi_url}")
    print(f"  OGLLMAPI 地址:   {args.ogllmapi_url}")
    print(f"  渠道名称:        {args.channel_name}")
    print(f"  导入模型数:      {len(model_ids)}")
    print(f"")
    print(f"现在可以通过 OGLLMAPI 的 API Key 调用这些模型了:")
    print(f"")
    print(f"  curl {args.ogllmapi_url}/v1/chat/completions \\")
    print(f"    -H 'Authorization: Bearer sk-og-你的key' \\")
    print(f"    -H 'Content-Type: application/json' \\")
    print(f"    -d '{{\"model\":\"{model_ids[0]}\",\"messages\":[{{\"role\":\"user\",\"content\":\"你好\"}}]}}'")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
