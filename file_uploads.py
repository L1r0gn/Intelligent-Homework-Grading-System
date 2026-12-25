# -*- coding: utf-8 -*-
"""兼容 shim：上传逻辑已迁至 coreModule.uploads。

新代码请使用 `from coreModule.uploads import save_image`；
本文件保留 re-export，避免既有导入路径立刻失效。
"""
from coreModule.uploads import (  # noqa: F401
    ALLOWED_IMAGE_EXT,
    MAX_IMAGE_SIZE,
    save_image,
)
