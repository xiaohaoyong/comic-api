"""
爬虫基类
"""
import asyncio
import re
from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

try:
    from playwright.async_api import async_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

if TYPE_CHECKING:
    from playwright.async_api import Page, Browser, BrowserContext

from .uploader import R2Uploader
from .syncer import DatabaseSyncer


class BaseCrawler(ABC):
    """爬虫基类"""
    
    name: str = "base"
    supported_domains: List[str] = []
    
    def __init__(self, headless: bool = False, upload_to_r2: bool = True):
        self.headless = headless
        self.upload_to_r2 = upload_to_r2
        self.r2_uploader = R2Uploader() if upload_to_r2 else None
        self.browser: Optional["Browser"] = None
        self.context: Optional["BrowserContext"] = None
        self.page: Optional["Page"] = None
        self._playwright = None
        
    @classmethod
    def can_handle(cls, url: str) -> bool:
        """检查是否支持该URL"""
        for domain in cls.supported_domains:
            if domain in url:
                return True
        return False
    
    async def init_browser(self):
        """初始化浏览器"""
        if not HAS_PLAYWRIGHT:
            raise RuntimeError("需要安装 playwright: pip install playwright && playwright install chromium")
            
        self._playwright = await async_playwright().start()
        
        launch_args = [
            '--disable-blink-features=AutomationControlled',
            '--disable-infobars',
            '--window-size=1920,1080',
        ]
        
        self.browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=launch_args
        )
        
        self.context = await self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1920, 'height': 1080},
            locale='zh-CN'
        )
        
        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['zh-CN', 'zh', 'en']
            });
            window.chrome = {
                runtime: {}
            };
        """)
        
        self.page = await self.context.new_page()
        
    async def close(self):
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()
        if self._playwright:
            await self._playwright.stop()
            
    async def new_page(self) -> "Page":
        """创建新页面"""
        return await self.context.new_page()
    
    @abstractmethod
    async def fetch_comic_info(self, url: str) -> Dict[str, Any]:
        """
        获取漫画信息
        
        Args:
            url: 漫画详情页URL
            
        Returns:
            漫画信息字典，包含:
            - title: 标题
            - cover_url: 封面URL
            - description: 简介
            - author: 作者
            - tags: 标签列表
            - status: 状态
            - source_url: 来源URL
            - chapters: 章节列表 [{'number': int, 'title': str, 'url': str}]
        """
        pass
    
    @abstractmethod
    async def fetch_chapter_images(self, chapter_url: str) -> List[str]:
        """
        获取章节图片
        
        Args:
            chapter_url: 章节URL
            
        Returns:
            图片URL列表
        """
        pass
    
    async def crawl_comic(self, url: str, max_chapters: int = 0) -> Dict[str, Any]:
        """
        爬取漫画
        
        Args:
            url: 漫画URL
            max_chapters: 最大爬取章节数，0表示全部
            
        Returns:
            爬取结果
        """
        try:
            await self.init_browser()
            
            comic_data = await self.fetch_comic_info(url)
            
            print("\n=== 漫画信息 ===")
            print(f"标题: {comic_data.get('title', '未知')}")
            print(f"封面: {comic_data.get('cover_url', '')}")
            print(f"章节数: {len(comic_data.get('chapters', []))}")
            
            chapters = comic_data.get('chapters', [])
            if max_chapters > 0:
                chapters = chapters[:max_chapters]
                
            with DatabaseSyncer() as syncer:
                comic = syncer.sync_comic(comic_data)
                
                print(f"\n开始爬取 {len(chapters)} 个章节...")
                
                for i, chapter in enumerate(chapters):
                    print(f"\n[{i+1}/{len(chapters)}] {chapter.get('title', '')}")
                    
                    images = await self.fetch_chapter_images(chapter['url'])
                    
                    if images:
                        temp_chapter = syncer.sync_chapter(comic, chapter, images)
                        
                        if temp_chapter and self.upload_to_r2 and self.r2_uploader:
                            images = await self.r2_uploader.upload_images_batch(
                                images,
                                comic.id,
                                temp_chapter.id,
                                referer=chapter['url']
                            )
                            temp_chapter.image_urls = images
                            syncer.commit()
                            
                        print(f"  前3张图片:")
                        for img in images[:3]:
                            print(f"    - {img}")
                    else:
                        print(f"  未获取到图片")
                        
                    await asyncio.sleep(0.5)
                    
                syncer.commit()
                
            return comic_data
            
        finally:
            await self.close()
            
    async def crawl_single_chapter(self, chapter_url: str, comic_url: Optional[str] = None) -> Dict[str, Any]:
        """
        爬取单个章节
        
        Args:
            chapter_url: 章节URL
            comic_url: 漫画详情页URL（可选）
            
        Returns:
            爬取结果
        """
        try:
            await self.init_browser()
            
            comic_data = {}
            if comic_url:
                comic_data = await self.fetch_comic_info(comic_url)
            
            images = await self.fetch_chapter_images(chapter_url)
            
            print("\n=== 爬取结果 ===")
            print(f"漫画标题: {comic_data.get('title', '未知漫画')}")
            print(f"图片数量: {len(images)}")
            
            if images:
                with DatabaseSyncer() as syncer:
                    comic = syncer.sync_comic(comic_data)
                    
                    chapter_num = self._extract_chapter_number(chapter_url)
                    chapter_data = {
                        'number': chapter_num,
                        'title': f"第{chapter_num}话"
                    }
                    
                    temp_chapter = syncer.sync_chapter(comic, chapter_data, images)
                    
                    if temp_chapter and self.upload_to_r2 and self.r2_uploader:
                        images = await self.r2_uploader.upload_images_batch(
                            images,
                            comic.id,
                            temp_chapter.id,
                            referer=chapter_url
                        )
                        temp_chapter.image_urls = images
                        syncer.commit()
                        
                    syncer.commit()
                    
                    print(f"\n数据已同步到数据库，章节ID: {temp_chapter.id if temp_chapter else 'N/A'}")
                    print(f"前3张图片:")
                    for img in images[:3]:
                        print(f"  - {img}")
                        
            return {'comic': comic_data, 'images': images}
            
        finally:
            await self.close()
    
    def _extract_chapter_number(self, url: str) -> int:
        """从URL提取章节号"""
        match = re.search(r'/c_(\d+)/?$', url)
        if match:
            return int(match.group(1))
        match = re.search(r'/chapter/(\d+)', url)
        if match:
            return int(match.group(1))
        match = re.search(r'/(\d+)\.html?$', url)
        if match:
            return int(match.group(1))
        return 1
