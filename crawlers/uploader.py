"""
Cloudflare R2 上传模块
"""
import hashlib
from typing import Optional, List
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import httpx

try:
    import boto3
    from botocore.exceptions import ClientError
    HAS_BOTO3 = True
except ImportError:
    HAS_BOTO3 = False

from app.config import get_settings


class R2Uploader:
    """Cloudflare R2 上传器"""
    
    def __init__(self):
        self.settings = get_settings()
        self.client = None
        self._init_client()
        
    def _init_client(self):
        """初始化R2客户端"""
        if not self.is_configured():
            return
        try:
            self.client = boto3.client(
                's3',
                endpoint_url=self.settings.R2_ENDPOINT_URL,
                aws_access_key_id=self.settings.R2_ACCESS_KEY,
                aws_secret_access_key=self.settings.R2_SECRET_KEY,
                region_name='auto'
            )
        except Exception as e:
            print(f"R2客户端初始化失败: {e}")
        
    def is_configured(self) -> bool:
        """检查R2是否已配置"""
        return bool(
            self.settings.R2_ENDPOINT_URL and 
            self.settings.R2_ACCESS_KEY and 
            self.settings.R2_SECRET_KEY and
            self.settings.R2_BUCKET_NAME
        )
    
    def upload_image(self, image_data: bytes, key: str, content_type: str = 'image/jpeg') -> Optional[str]:
        """
        上传图片到R2
        
        Args:
            image_data: 图片二进制数据
            key: 存储路径/文件名
            content_type: 内容类型
            
        Returns:
            图片URL或None
        """
        if not HAS_BOTO3:
            print("错误: 需要安装 boto3: pip install boto3")
            return None
            
        if not self.is_configured() or not self.client:
            return None
            
        try:
            self.client.put_object(
                Bucket=self.settings.R2_BUCKET_NAME,
                Key=key,
                Body=image_data,
                ContentType=content_type
            )
            
            return self.get_url(key)
                
        except ClientError as e:
            print(f"上传失败: {e}")
            return None
    
    def get_url(self, key: str) -> str:
        """获取文件URL"""
        if self.settings.R2_CUSTOM_DOMAIN:
            return f"{self.settings.R2_CUSTOM_DOMAIN.rstrip('/')}/{key}"
        else:
            return f"{self.settings.R2_ENDPOINT_URL}/{self.settings.R2_BUCKET_NAME}/{key}"
    
    async def download_and_upload(
        self, 
        image_url: str, 
        comic_id: int, 
        chapter_id: int, 
        image_index: int,
        referer: str = ''
    ) -> Optional[str]:
        """
        下载图片并上传到R2
        
        Args:
            image_url: 原图片URL
            comic_id: 漫画ID
            chapter_id: 章节ID
            image_index: 图片序号
            referer: 来源页面
            
        Returns:
            R2 URL或原URL（上传失败时）
        """
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            try:
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                }
                if referer:
                    headers['Referer'] = referer
                    
                response = await client.get(image_url, headers=headers)
                response.raise_for_status()
                
                image_data = response.content
                
                content_type = response.headers.get('content-type', 'image/jpeg')
                ext = '.jpg'
                if 'png' in content_type:
                    ext = '.png'
                elif 'webp' in content_type:
                    ext = '.webp'
                elif 'gif' in content_type:
                    ext = '.gif'
                    
                url_hash = hashlib.md5(image_url.encode()).hexdigest()[:8]
                key = f"comics/{comic_id}/chapters/{chapter_id}/{image_index:03d}_{url_hash}{ext}"
                
                r2_url = self.upload_image(image_data, key, content_type)
                
                return r2_url or image_url
                    
            except Exception as e:
                print(f"    下载图片失败: {e}")
                return image_url
    
    async def upload_images_batch(
        self,
        image_urls: List[str],
        comic_id: int,
        chapter_id: int,
        referer: str = '',
        progress_callback=None
    ) -> List[str]:
        """
        批量上传图片
        
        Args:
            image_urls: 图片URL列表
            comic_id: 漫画ID
            chapter_id: 章节ID
            referer: 来源页面
            progress_callback: 进度回调函数
            
        Returns:
            上传后的URL列表
        """
        if not self.is_configured():
            print("    R2未配置，跳过上传")
            return image_urls
            
        print(f"    开始上传 {len(image_urls)} 张图片到R2...")
        uploaded_urls = []
        
        for i, img_url in enumerate(image_urls):
            r2_url = await self.download_and_upload(img_url, comic_id, chapter_id, i + 1, referer)
            uploaded_urls.append(r2_url)
            
            if progress_callback:
                progress_callback(i + 1, len(image_urls))
            elif (i + 1) % 5 == 0:
                print(f"    已上传 {i + 1}/{len(image_urls)} 张")
                
        print(f"    上传完成")
        return uploaded_urls
