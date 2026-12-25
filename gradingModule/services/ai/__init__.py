"""AI 批改子服务：图片入参构造、VLM 提示词与 OpenAI 调用。

各模块按需直接导入：
- image_payload：encode_image_to_base64 / is_publicly_reachable / build_image_payload
- prompts：get_vlm_skill_config
- vlm_client：grade_submission_with_ai
"""
