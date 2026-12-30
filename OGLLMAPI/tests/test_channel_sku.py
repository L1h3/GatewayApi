from types import SimpleNamespace
import inspect

import pytest

from app.core import video_poller
from app.api.admin.published_models import (
    _dedupe_smart_discovery_channels,
    _ensure_channel_model_ready_for_release,
    _runtime_category_for_probe,
    _smart_discovery_category_for_channel_model,
    _smart_discovery_group_key,
)
from app.api.v1.models import _models_allowed_for_api_key
from app.api.v1.responses import _build_video_request, _is_sync_image_model
from app.core.channel_sku import SKUParameterError, normalize_sku_request
from app.core.channel_sku_profiles import (
    public_api_reference,
    public_contract_profile_for_upstream_profile,
    validate_sku_profile_configuration,
)
from app.core.public_model_contract import (
    contract_profile_for_model,
    normalize_public_request,
    provider_matches_public_contract,
    public_parameter_contract,
)
from app.core.model_protocols import (
    infer_endpoint_type,
    infer_protocol_profile,
    validate_protocol_profile_endpoint,
)
from app.models.published_model import ModelProvider


def _vidu_540p_sku():
    return SimpleNamespace(
        id="sku-540",
        model_name="viduq3-pro-text2video-540p",
        protocol_profile="vidu_text2video",
        fixed_parameters={"resolution": "540p"},
        allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
    )


def test_sku_normalizes_fixed_parameters_and_duration_default():
    request = normalize_sku_request(
        {"model": "viduq3-pro-text2video-540p", "input": {"prompt": "cat"}},
        _vidu_540p_sku(),
    )

    assert request["model"] == "viduq3-pro-text2video-540p"
    assert request["parameters"] == {"resolution": "540p", "duration": 5}


def test_sku_rejects_attempt_to_override_fixed_resolution():
    with pytest.raises(SKUParameterError, match="resolution.*540p"):
        normalize_sku_request(
            {"parameters": {"resolution": "1080p", "duration": 5}},
            _vidu_540p_sku(),
        )


def test_vidu_sku_rejects_price_sensitive_parameter_without_a_dedicated_sku():
    with pytest.raises(SKUParameterError, match="audio.*单独 SKU"):
        normalize_sku_request(
            {"parameters": {"audio": True}},
            _vidu_540p_sku(),
        )


def test_vidu_sku_allows_a_fixed_price_sensitive_parameter():
    sku = _vidu_540p_sku()
    sku.fixed_parameters = {"resolution": "540p", "audio": False}

    request = normalize_sku_request(
        {"parameters": {"audio": False}},
        sku,
    )

    assert request["parameters"]["audio"] is False


def test_profile_api_reference_contains_public_request_and_task_contract():
    reference = public_api_reference("vidu_text2video")

    assert reference["request_path"] == "/v1/responses"
    assert reference["request_fields"][0]["name"] == "model"
    assert any(field["name"] == "task.result_url" for field in reference["task_fields"])
    assert any(field["name"] == "audio" for field in reference["blocked_parameters"])


def test_openai_image_and_embedding_profiles_have_public_api_references():
    image_reference = public_api_reference("openai_image")
    embedding_reference = public_api_reference("openai_embedding")

    assert image_reference["request_path"] == "/v1/images/generations"
    assert any(field["name"] == "prompt" for field in image_reference["request_fields"])
    assert any(field["name"] == "data[].url" for field in image_reference["response_fields"])
    assert embedding_reference["request_path"] == "/v1/embeddings"
    assert any(field["name"] == "input" for field in embedding_reference["request_fields"])
    assert any(field["name"] == "data[].embedding" for field in embedding_reference["response_fields"])


def test_responses_media_reference_contains_wan_video_task_fields():
    reference = public_api_reference("responses_media")

    assert reference["request_path"] == "/v1/responses"
    assert reference["public_request_style"] == "model_native"
    assert any(field["name"] == "prompt" for field in reference["request_fields"])
    assert any(field["name"] == "audio_url" for field in reference["request_fields"])
    assert any(field["name"] == "size" for field in reference["passthrough_parameters"])
    assert any(field["name"] == "duration" for field in reference["passthrough_parameters"])
    assert any(field["name"] == "task.result_url" for field in reference["task_fields"])


def test_dmx_responses_image_uses_async_image_task_contract():
    image_reference = public_api_reference("dmx_responses_image")

    assert public_contract_profile_for_upstream_profile("dmx_responses_image") == "dmx_responses_image"
    assert image_reference["request_path"] == "/v1/responses"
    assert image_reference["public_request_style"] == "model_native"
    assert any(field["name"] == "task.result_url" for field in image_reference["task_fields"])


def test_historical_explicit_dmx_image_contract_stays_async_image_contract():
    model = SimpleNamespace(contract_profile="dmx_responses_image")

    assert contract_profile_for_model(model) == "dmx_responses_image"


def test_responses_route_rejects_sync_image_models_before_chat_fallback():
    assert _is_sync_image_model("image", "openai_image") is True
    assert _is_sync_image_model("image", "dmx_responses_image") is False
    assert _is_sync_image_model("image", "kling_text2image") is False
    assert _is_sync_image_model("image", "vidu_text2image") is False
    assert _is_sync_image_model("video", "responses_media") is False


def test_media_poller_includes_async_image_tasks():
    assert "image" in video_poller.MEDIA_TASK_TYPES
    source = inspect.getsource(video_poller.poll_video_tasks)
    assert "AsyncTask.task_type.in_(MEDIA_TASK_TYPES)" in source
    assert "asyncio.gather" in source
    assert "_submit_queued_media_task_by_id" in source


def test_gpt_image_name_infers_image_endpoint_without_admin_category():
    assert infer_endpoint_type("gpt-image-2") == "images_generations"
    assert infer_protocol_profile("gpt-image-2", None, "images_generations") == "openai_image"


def test_long_running_image_names_infer_async_task_endpoint():
    assert infer_endpoint_type("kling-v3-2k", "image") == "responses"
    assert infer_protocol_profile("kling-v3-2k", "image", "responses") == "kling_text2image"
    assert infer_endpoint_type("viduq2", "image") == "responses"
    assert infer_protocol_profile("viduq2", "image", "responses") == "vidu_text2image"
    assert infer_endpoint_type("wan2.6-t2i", "image") == "responses"
    assert infer_protocol_profile("wan2.6-t2i", "image", "responses") == "dmx_responses_image"


def test_smart_discovery_category_prefers_kling_image_contract_over_name_guess():
    sku = SimpleNamespace(
        model_name="kling-v3-2k",
        upstream_model="kling-v3",
        public_model_key="kling-v3-2k",
        endpoint_type="images_generations",
        protocol_profile="kling_text2image",
    )

    assert _smart_discovery_category_for_channel_model(sku, "kling-v3-2k") == "image"


def test_probe_category_prefers_explicit_kling_image_contract_over_name_guess():
    assert _runtime_category_for_probe("kling-v3", "images_generations", "kling_text2image") == "image"
    assert _runtime_category_for_probe("kling-v3", "images_generations", None) == "image"
    assert _runtime_category_for_probe("kling-v3", None, None) == "video"


def test_smart_discovery_category_keeps_untyped_kling_name_as_video_candidate():
    sku = SimpleNamespace(
        model_name="kling-v3-video-generation",
        upstream_model="kling-v3-video-generation",
        public_model_key=None,
        endpoint_type=None,
        protocol_profile=None,
    )

    assert _smart_discovery_category_for_channel_model(sku, "kling-v3-video-generation") == "video"


def test_vidu_public_reference_lists_supported_non_pricing_fields_for_docs():
    reference = public_api_reference("vidu_text2video")
    fields = {field["name"]: field for field in reference["passthrough_parameters"]}

    assert fields["aspect_ratio"]["type"] == "string"
    assert "16:9" in fields["aspect_ratio"]["description"]
    assert "watermark" in fields
    assert "payload" in fields
    assert "callback_url" not in fields
    blocked = {field["name"]: field for field in reference["blocked_parameters"]}
    assert blocked["callback_url"]["restriction"] == "platform"


def test_vidu_sku_rejects_callback_url_without_exposing_upstream_callback_contract():
    with pytest.raises(SKUParameterError, match="callback_url.*不受平台任务接口支持"):
        normalize_sku_request(
            {"parameters": {"callback_url": "https://example.com/vidu-callback"}},
            _vidu_540p_sku(),
        )


def test_vidu_sku_cannot_configure_upstream_callback_as_a_fixed_specification():
    with pytest.raises(Exception, match="暂不支持配置：callback_url"):
        validate_sku_profile_configuration(
            "vidu_text2video",
            "second",
            {"resolution": "720p", "callback_url": "https://example.com/vidu-callback"},
            {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        )


def test_precise_release_binding_requires_ready_channel_sku():
    with pytest.raises(Exception, match="上游实现方式"):
        _ensure_channel_model_ready_for_release(
            SimpleNamespace(protocol_profile=None, price_source="manual", test_status="ok")
        )

    with pytest.raises(Exception, match="人工确认成本"):
        _ensure_channel_model_ready_for_release(
            SimpleNamespace(protocol_profile="openai_chat", price_source="synced", test_status="ok")
        )

    with pytest.raises(Exception, match="测试通过"):
        _ensure_channel_model_ready_for_release(
            SimpleNamespace(protocol_profile="openai_chat", price_source="manual", test_status="error")
        )

    _ensure_channel_model_ready_for_release(
        SimpleNamespace(protocol_profile="openai_chat", price_source="manual", test_status="ok")
    )
    _ensure_channel_model_ready_for_release(None)


def test_vidu_public_reference_uses_model_native_request_names():
    reference = public_api_reference("vidu_text2video")

    mapping = reference["adapter_mapping"]
    assert mapping["upstream_path"] == "/ent/v2/text2video"
    assert any(
        row["platform"] == "prompt" and row["upstream"] == "prompt"
        for row in mapping["rows"]
    )


def _published_vidu_model():
    return SimpleNamespace(
        model_id="viduq3-pro-720p",
        category="video",
        contract_profile="vidu_text2video",
        contract_version="v1",
        contract_fixed_parameters={"resolution": "720p"},
        contract_allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        providers=[],
    )


def test_public_parameter_contract_embeds_profile_api_reference_without_internal_ids():
    model = _published_vidu_model()

    contract = public_parameter_contract(model)

    assert contract["api_reference"]["request_path"] == "/v1/responses"
    assert contract["request_style"] == "model_native"
    assert "upstream_model" not in contract
    assert "channel_id" not in contract


def test_public_parameter_contract_exposes_only_user_facing_sku_constraints():
    model = _published_vidu_model()

    contract = public_parameter_contract(model)

    assert contract == {
        "profile": "vidu_text2video",
        "version": "v1",
        "request_style": "model_native",
        "fixed_parameters": {"resolution": "720p"},
        "allowed_parameters": {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        "fixed_parameter_conflict": "error",
        "api_reference": public_api_reference("vidu_text2video"),
    }
    contract["fixed_parameters"]["resolution"] = "540p"
    assert model.contract_fixed_parameters["resolution"] == "720p"


def test_native_public_request_is_converted_before_channel_adapter_uses_it():
    normalized = normalize_public_request(
        {
            "model": "viduq3-pro-720p",
            "prompt": "一只小狗在草地上奔跑",
            "duration": 8,
            "aspect_ratio": "9:16",
            "watermark": False,
        },
        _published_vidu_model(),
    )

    assert normalized["input"] == [{"type": "text", "text": "一只小狗在草地上奔跑"}]
    assert normalized["parameters"] == {
        "duration": 8,
        "aspect_ratio": "9:16",
        "watermark": False,
    }


def test_only_contract_compatible_provider_can_join_a_published_model():
    model = _published_vidu_model()
    compatible = SimpleNamespace(
        protocol_profile="vidu_text2video",
        fixed_parameters={"resolution": "720p"},
        allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        upstream_model="viduq3-pro",
    )
    mismatched_profile = SimpleNamespace(
        protocol_profile="responses_default",
        fixed_parameters={"resolution": "720p"},
        allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        upstream_model="viduq3-pro",
    )
    dmx_compatible = SimpleNamespace(
        protocol_profile="dmx_vidu_text2video",
        fixed_parameters={"resolution": "720p"},
        allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        upstream_model="viduq3-pro",
    )

    assert provider_matches_public_contract(model, compatible) is True
    assert provider_matches_public_contract(model, dmx_compatible) is True
    assert provider_matches_public_contract(model, mismatched_profile) is False


def test_dmx_vidu_adapter_uses_vidu_public_contract_but_dmx_request_shape():
    assert public_contract_profile_for_upstream_profile("dmx_vidu_text2video") == "vidu_text2video"
    assert public_api_reference("dmx_vidu_text2video")["request_path"] == "/v1/responses"

    request = _build_video_request(
        {
            "input": [{"type": "text", "text": "一只小狗在草地上奔跑"}],
            "parameters": {"resolution": "720p", "duration": 5, "aspect_ratio": "16:9"},
        },
        "viduq3-pro",
        "dmx_vidu_text2video",
    )

    assert request == {
        "model": "viduq3-pro",
        "input": "一只小狗在草地上奔跑",
        "resolution": "720p",
        "duration": 5,
        "aspect_ratio": "16:9",
    }


def test_dmx_vidu_adapter_filters_playground_only_parameters():
    request = _build_video_request(
        {
            "input": [{"type": "text", "text": "一只小猫在海边喝水"}],
            "parameters": {
                "size": "1280x720",
                "duration": 5,
                "watermark": True,
                "wm_position": "bottom_right",
                "wm_url": "https://example.com/watermark.png",
                "ratio": "16:9",
            },
        },
        "viduq3-pro",
        "dmx_vidu_text2video",
    )

    assert request == {
        "model": "viduq3-pro",
        "input": "一只小猫在海边喝水",
        "resolution": "720p",
        "duration": 5,
        "aspect_ratio": "16:9",
    }
    assert "size" not in request
    assert "watermark" not in request
    assert "wm_position" not in request
    assert "wm_url" not in request


def test_wan_responses_media_public_request_matches_upstream_shape():
    model = SimpleNamespace(
        model_id="wan2.6-t2v",
        category="video",
        contract_profile="responses_media",
        contract_version="v1",
        contract_fixed_parameters={},
        contract_allowed_parameters={},
        providers=[],
    )
    normalized = normalize_public_request(
        {
            "model": "wan2.6-t2v",
            "prompt": "一只小狗在河边喝水",
            "audio_url": "https://example.com/audio.mp3",
            "negative_prompt": "低质量，模糊",
            "size": "1280*720",
            "duration": 5,
            "prompt_extend": True,
            "watermark": False,
            "seed": 0,
        },
        model,
    )

    assert normalized["input"] == [{"type": "text", "text": "一只小狗在河边喝水"}]
    upstream = _build_video_request(normalized, "wan2.6-t2v", "responses_media")

    assert upstream == {
        "model": "wan2.6-t2v",
        "input": {
            "prompt": "一只小狗在河边喝水",
            "audio_url": "https://example.com/audio.mp3",
            "negative_prompt": "低质量，模糊",
        },
        "parameters": {
            "size": "1280*720",
            "duration": 5,
            "prompt_extend": True,
            "watermark": False,
            "seed": 0,
        },
    }


def test_dmx_responses_image_request_matches_upstream_input_messages_shape():
    model = SimpleNamespace(
        model_id="wan2.6-t2i",
        category="image",
        contract_profile="dmx_responses_image",
        contract_version="v1",
        contract_fixed_parameters={},
        contract_allowed_parameters={},
        providers=[],
    )
    normalized = normalize_public_request(
        {
            "model": "wan2.6-t2i",
            "input": [{"type": "text", "text": "小土狗在小溪边喝水"}],
            "parameters": {
                "size": "1280*1280",
                "watermark": True,
                "seed": 0,
            },
        },
        model,
    )

    upstream = _build_video_request(normalized, "wan2.6-t2i", "dmx_responses_image")

    assert upstream == {
        "model": "wan2.6-t2i",
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": "小土狗在小溪边喝水"}],
                }
            ],
        },
        "parameters": {
            "n": 1,
            "size": "1280*1280",
            "watermark": True,
            "prompt_extend": True,
            "seed": 0,
        },
    }


def test_upstream_adapter_profile_must_match_the_platform_capability_entry():
    validate_protocol_profile_endpoint("responses", "dmx_vidu_text2video")

    with pytest.raises(Exception, match="只能用于平台能力入口 responses"):
        validate_protocol_profile_endpoint("chat_completions", "dmx_vidu_text2video")


def test_public_model_catalog_uses_the_same_api_key_allowlist_as_single_model_lookup():
    api_key = SimpleNamespace(allowed_models={"models": ["viduq3-pro-720p"]})
    models = [{"id": "viduq3-pro-720p"}, {"id": "gpt-4.1"}]

    assert _models_allowed_for_api_key(models, api_key) == [{"id": "viduq3-pro-720p"}]


def test_vidu_video_profile_requires_fixed_resolution_second_billing_and_duration():
    validate_sku_profile_configuration(
        "vidu_text2video",
        "second",
        {"resolution": "720p"},
        {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
    )

    with pytest.raises(Exception, match="固定清晰度"):
        validate_sku_profile_configuration(
            "vidu_text2video", "second", {},
            {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        )

    with pytest.raises(Exception, match="成本单位"):
        validate_sku_profile_configuration(
            "vidu_text2video", "request", {"resolution": "720p"},
            {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
        )

    # DMX 的 Vidu 转发在内部使用不同适配方式，但其 SKU 规格与公开的
    # Vidu 文生视频调用规范相同。
    validate_sku_profile_configuration(
        "dmx_vidu_text2video",
        "second",
        {"resolution": "720p"},
        {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
    )


@pytest.mark.parametrize("duration", [0, 17, 2.5])
def test_sku_rejects_duration_outside_declared_range(duration):
    with pytest.raises(SKUParameterError):
        normalize_sku_request(
            {"parameters": {"duration": duration}},
            _vidu_540p_sku(),
        )


def test_model_provider_uses_exact_sku_when_one_upstream_model_has_many_specs():
    sku_540p = _vidu_540p_sku()
    sku_720p = SimpleNamespace(
        id="sku-720",
        model_name="viduq3-pro-text2video-720p",
        upstream_model="viduq3-pro",
        fixed_parameters={"resolution": "720p"},
        allowed_parameters={"duration": {"min": 1, "max": 16, "step": 1, "default": 5}},
    )
    sku_540p.upstream_model = "viduq3-pro"
    provider = ModelProvider(
        id="provider-1",
        published_model_id="published-1",
        channel_id="channel-1",
        channel_model_id="sku-720",
        upstream_model="viduq3-pro",
    )
    provider.__dict__["channel"] = SimpleNamespace(models=[sku_540p, sku_720p])

    assert provider.fixed_parameters == {"resolution": "720p"}
    assert provider.allowed_parameters["duration"]["max"] == 16


def test_model_provider_uses_exact_sku_cache_costs():
    sku = SimpleNamespace(
        id="sku-cache",
        cache_creation_price=1.75,
        cache_read_price=0.15,
    )
    provider = ModelProvider(
        id="provider-cache",
        published_model_id="published-1",
        channel_id="channel-1",
        channel_model_id="sku-cache",
        upstream_model="gpt-4o",
    )
    provider.__dict__["channel"] = SimpleNamespace(models=[sku])

    assert provider.cost_cache_creation == 1.75
    assert provider.cost_cache_read == 0.15


def test_smart_discover_groups_distinct_channel_skus_by_explicit_public_model_key():
    vidu_sku = SimpleNamespace(
        model_name="viduq3-pro-text2video-540p",
        public_model_key="text2video-540p",
    )
    fallback_sku = SimpleNamespace(
        model_name="vendorb-video-standard-540p",
        public_model_key="Text2Video-540P",
    )

    vidu_key, vidu_display = _smart_discovery_group_key(vidu_sku)
    fallback_key, fallback_display = _smart_discovery_group_key(fallback_sku)

    assert vidu_key == fallback_key == "text2video-540p"
    assert vidu_display == "text2video-540p"
    assert fallback_display == "Text2Video-540P"


def test_smart_discover_falls_back_to_existing_sku_name_rules_without_public_model_key():
    sku = SimpleNamespace(model_name="gpt-4o-2025-01-01", public_model_key=None)

    key, display = _smart_discovery_group_key(sku)

    assert key == "gpt-4o"
    assert display is None


def test_smart_discover_dedupes_equivalent_channel_candidates():
    channels = [
        {
            "id": "duplicate-unchecked",
            "channel_id": "fsai",
            "channel_name": "FSAI渠道",
            "upstream_model": "claude-sonnet-4-6-thinking",
            "model_name": "claude-sonnet-4-6-thinking",
            "endpoint_type": "chat_completions",
            "protocol_profile": "openai_chat",
            "fixed_parameters": {},
            "allowed_parameters": {},
            "cost_confirmed": False,
            "is_bound": False,
            "test_status": None,
        },
        {
            "id": "preferred-tested",
            "channel_id": "fsai",
            "channel_name": "FSAI渠道",
            "upstream_model": "claude-sonnet-4-6-thinking",
            "model_name": "claude-sonnet-4-6-thinking",
            "endpoint_type": "chat_completions",
            "protocol_profile": "openai_chat",
            "fixed_parameters": {},
            "allowed_parameters": {},
            "cost_confirmed": True,
            "is_bound": True,
            "test_status": "ok",
        },
    ]

    deduped = _dedupe_smart_discovery_channels(channels)

    assert [item["id"] for item in deduped] == ["preferred-tested"]


def test_smart_discover_keeps_distinct_fixed_parameter_skus():
    channels = [
        {
            "id": "vidu-540p",
            "channel_id": "vidu",
            "upstream_model": "viduq3-pro",
            "model_name": "viduq3-pro-text2video-540p",
            "endpoint_type": "responses",
            "protocol_profile": "vidu_text2video",
            "fixed_parameters": {"resolution": "540p"},
            "allowed_parameters": {},
        },
        {
            "id": "vidu-720p",
            "channel_id": "vidu",
            "upstream_model": "viduq3-pro",
            "model_name": "viduq3-pro-text2video-720p",
            "endpoint_type": "responses",
            "protocol_profile": "vidu_text2video",
            "fixed_parameters": {"resolution": "720p"},
            "allowed_parameters": {},
        },
    ]

    deduped = _dedupe_smart_discovery_channels(channels)

    assert {item["id"] for item in deduped} == {"vidu-540p", "vidu-720p"}
