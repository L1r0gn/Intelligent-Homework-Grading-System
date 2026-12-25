"""提交图片服务视图（公网 URL 供 VLM 拉取，当前无认证装饰器）。"""
from django.http import Http404, HttpResponse

from ..models import Submission


def serve_submission_image(request, submission_id):
    try:
        submission = Submission.objects.get(id=submission_id)
    except Submission.DoesNotExist:
        raise Http404("Image not found")

    # submitted_image 现在允许为空（没有占位默认值了），空值直接 404
    if not submission.submitted_image:
        raise Http404("Image not found")

    response = HttpResponse(
        submission.submitted_image,
        content_type='image/jpeg'
    )
    response['Content-Disposition'] = 'inline'  # 在浏览器中直接显示，而非下载
    return response
