"""VLM 批改客户端：调用阿里云千问 VL 接口并返回原始评分内容。"""
import logging

from django.conf import settings
from openai import OpenAI

from assignmentAndClassModule.models import AssignmentStatus
from ...models import Submission
from . import image_payload, prompts

logger = logging.getLogger(__name__)


def grade_submission_with_ai(standard_answer, total_score, submission_id=None, assignment_status_id=None, custom_prompt=None):
    """
    【合并后的核心函数】
    实现"重载"效果：可以通过 submission_id 或 assignment_status_id 调用。
    优先使用 submission_id。
    
    Args:
        standard_answer (str): 标准答案文本，用于与学生答案进行比对
        total_score (int/float): 题目总分，AI将在此范围内进行评分
        submission_id (int, optional): 提交记录ID，用于直接获取提交信息
        assignment_status_id (int, optional): 作业状态ID，通过状态获取对应的提交信息
        custom_prompt (str, optional): 教师自定义的评分提示词，用于增强批改反馈
    
    Returns:
        str/None: 返回AI评分的JSON格式结果字符串，包含score和justification字段；
                 如果调用失败则返回None
                
    功能说明:
        1. 根据提供的ID获取对应的提交对象
        2. 构造AI评分prompt，包含标准答案、总分、自定义提示词等信息
        3. 调用阿里云千问VL模型进行图片内容分析和评分
        4. 返回结构化的评分结果
   """
    # 1. 获取 Submission 对象
    if submission_id:
        try:
            submission = Submission.objects.get(id=submission_id)
        except Submission.DoesNotExist:
            logger.error(f"❌ 找不到 submission_id: {submission_id}")
            return None
    elif assignment_status_id:
        try:
            status = AssignmentStatus.objects.get(id=assignment_status_id)
            submission = status.submission
            submission_id = submission.id
        except AssignmentStatus.DoesNotExist:
            logger.error(f"❌ 找不到 assignment_status_id: {assignment_status_id}")
            return None
    else:
        logger.error("❌ 必须提供 submission_id 或 assignment_status_id")
        return None

    # 检查 submission
    if not submission:
        return None

    # 2. 准备 Prompt 和 图片
    logger.info(f'开始 AI 评分，标准答案: {standard_answer}')

    # 图片参数：公网可达走 URL，内网/本地自动转 base64（否则模型侧拉不到图）
    image_url = image_payload.build_image_payload(submission)
    if not image_url:
        logger.error('❌ 无法构造图片参数，跳过 AI 批改（submission=%s）', submission_id)
        return None

    # 构建自定义提示词部分
    custom_prompt_section = ""
    if custom_prompt and custom_prompt.strip():
        custom_prompt_section = f"""
    # 教师特别要求（请优先严格按照此要求评分）
    {custom_prompt}

    """
        logger.info(f"使用自定义提示词: {custom_prompt[:100]}...")

    # prompt = f"""
    # # 角色
    # 你是一名经验丰富、严格公正的阅卷老师。
    # # 任务
    # 请根据提供的"标准答案"，对"学生提交的答案图片"进行分析和打分。
    # # 上下文
    # - 题目总分: {total_score}分
    # - 标准答案: ```{standard_answer}```
    # - 评分要求 {custom_prompt_section}# 评分要求
    # 1.  仔细阅读并比对"标准答案"和"学生提交的答案图片"。
    # 2.  识别出学生答对的关键得分点。
    # 3.  识别出学生遗漏的、或回答错误的地方。
    # 4.  综合分析，给出一个合理的分数。分数必须是整数。
    # 5.  用简洁的语言给出评分的理由。
    # 6.  对于理科题目（数学、物理、化学等），请重点关注学生的解题思维链（chain of thought），
    # 分析学生的解题思路是否清晰、逻辑是否正确、步骤是否完整。即使最终答案有误，如果解题过程正确
    # 也应给予部分分数，并在评语中指出思维链的优点和不足。
    # # 输出格式
    # 请严格按照以下 JSON 格式返回你的评分结果，不要包含任何额外的解释或文字。
    # {{
    #   "score": <你给出的分数 (整数)>,
    #   "justification": "<你给出的评分理由 (字符串)>"
    # }}
    # """

    # 3. 调用 AI 接口
    client = OpenAI(
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key=settings.OPENROUTER_API_KEY,  # 确保 settings 里有这个 KEY
    )
    skill = prompts.get_vlm_skill_config(total_score, standard_answer)

    # 4. 处理结果
    try:
        completion = client.chat.completions.create(
            model="qwen-vl-plus",
            messages=[
                {
                    "role": "system",
                    "content": f"# 角色\n{skill['role_definition']}\n\n# 执行工作流\n" + "\n".join(
                        skill['workflow_steps'])
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": skill['core_prompt'] + "\n\n请严格按照 JSON 格式返回评分结果。"
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url}
                        }
                    ]
                }
            ],
            response_format={"type": "json_object"},
            temperature=0,  # 降低随机性
            timeout=120
        )
        content = completion.choices[0].message.content
        logger.info(f"✅ AI 评分成功！返回内容: {content}")
        return content

    except Exception as e:
        logger.error(f"❌ 调用 AI API 失败: {e}")
        # 如果 API 失败，可以考虑在这里做重试或者返回特定错误格式
        return None
