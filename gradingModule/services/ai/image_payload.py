"""提交图片入参构造：公网 URL 或本地文件 base64 内联。"""
import base64
import ipaddress
import logging
import os
from urllib.parse import urlparse

from django.conf import settings

logger = logging.getLogger(__name__)


def encode_image_to_base64(image_path):
    """将图片文件编码为 Base64 字符串。"""
    try:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')
    except Exception as e:
        logger.error(f"❌ 编码图片失败: {e}")
        return None


def is_publicly_reachable(url):
    """判断 URL 的主机是否可能被外部服务访问。

    本地回环、私有网段、链路本地地址，大模型侧一律拉不到；
    这类情况下要把图片内联成 base64 传过去，否则批改会一直失败但看不出原因。
    """
    host = (urlparse(url).hostname or '').strip()
    if not host:
        return False
    if host.lower() in ('localhost', '0.0.0.0'):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        # 域名：假定公网可达，仅排除 .local 这类内网域名
        return not host.lower().endswith('.local')


def build_image_payload(submission):
    """
    构造交给多模态模型的图片参数。

    公网可访问时用 URL（省带宽）；否则读本地文件转 base64 data URL。
    返回 None 表示无法提供图片。
    """
    base = str(settings.SERVER_BASE_URL).rstrip('/')
    url = f'{base}/api/v1/submissions/{submission.id}/image/'
    if is_publicly_reachable(url):
        logger.info('图片以 URL 形式提交给模型: %s', url)
        return url

    try:
        path = submission.submitted_image.path
    except (ValueError, NotImplementedError) as e:
        logger.error('无法读取本地图片文件（非本地存储？），且 URL 不可公网访问: %s', e)
        return None

    encoded = encode_image_to_base64(path)
    if not encoded:
        return None

    ext = os.path.splitext(path)[1].lstrip('.').lower() or 'png'
    mime = 'image/jpeg' if ext in ('jpg', 'jpeg') else f'image/{ext}'
    logger.info('图片地址不可公网访问（%s），改用 base64 内联', url)
    return f'data:{mime};base64,{encoded}'
