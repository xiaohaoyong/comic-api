"""
漫画爬虫脚本 - 从 comicbz.com 获取漫画章节图片并同步到数据库
支持下载图片并上传到 Cloudflare R2
"""
import asyncio
import re
import sys
import os
import json
import hashlib
import io
from pathlib import Path
from urllib.parse import urljoin, urlparse
from typing import Optional, List, Dict, Any, TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.database import SessionLocal, engine
from app.models import Comic, Chapter, Category, ComicStatus, AuditStatus
from app.config import get_settings

try:
    from playwright.async_api import async_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

try:
    from playwright_stealth import stealth_async
    HAS_STEALTH = True
except ImportError:
    HAS_STEALTH = False

if TYPE_CHECKING:
    from playwright.async_api import Page, Browser

import httpx

try:
    import boto3
    from botocore.exceptions import ClientError
    HAS_BOTO3 = True
except ImportError:
    HAS_BOTO3 = False


class R2Uploader:
    """Cloudflare R2 上传器"""
    
    def __init__(self):
        self.settings = get_settings()
        self.client = None
        self._check_config()
        
    def _check_config(self):
        """检查R2配置"""
        required = ['R2_ENDPOINT_URL', 'R2_ACCESS_KEY', 'R2_SECRET_KEY', 'R2_BUCKET_NAME']
        missing = [k for k in required if not getattr(self.settings, k, None)]
        if missing:
            print(f"\n警告: R2配置不完整，缺少: {', '.join(missing)}")
            print("请在 .env 文件中配置以下项:")
            print("  R2_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com")
            print("  R2_ACCESS_KEY=your_access_key")
            print("  R2_SECRET_KEY=your_secret_key")
            print("  R2_BUCKET_NAME=comic-images")
            print("  R2_CUSTOM_DOMAIN=https://your-domain.com (可选)")
            
    def is_configured(self) -> bool:
        """检查R2是否已配置"""
        return bool(
            self.settings.R2_ENDPOINT_URL and 
            self.settings.R2_ACCESS_KEY and 
            self.settings.R2_SECRET_KEY and
            self.settings.R2_BUCKET_NAME
        )
        
    def _get_client(self):
        """获取R2客户端"""
        if not self.client and self.is_configured():
            self.client = boto3.client(
                's3',
                endpoint_url=self.settings.R2_ENDPOINT_URL,
                aws_access_key_id=self.settings.R2_ACCESS_KEY,
                aws_secret_access_key=self.settings.R2_SECRET_KEY,
                region_name='auto'
            )
        return self.client
        
    def upload_image(self, image_data: bytes, key: str) -> Optional[str]:
        """
        上传图片到R2
        返回: 图片URL或None
        """
        if not HAS_BOTO3:
            print("错误: 需要安装 boto3: pip install boto3")
            return None
            
        if not self.is_configured():
            return None
            
        client = self._get_client()
        if not client:
            return None
            
        try:
            client.put_object(
                Bucket=self.settings.R2_BUCKET_NAME,
                Key=key,
                Body=image_data,
                ContentType='image/jpeg'
            )
            
            if self.settings.R2_CUSTOM_DOMAIN:
                return f"{self.settings.R2_CUSTOM_DOMAIN.rstrip('/')}/{key}"
            else:
                return f"{self.settings.R2_ENDPOINT_URL}/{self.settings.R2_BUCKET_NAME}/{key}"
                
        except ClientError as e:
            print(f"上传失败: {e}")
            return None
            
    async def download_and_upload(self, image_url: str, comic_id: int, chapter_id: int, image_index: int) -> Optional[str]:
        """
        下载图片并上传到R2
        返回: R2 URL或原URL（上传失败时）
        """
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            try:
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Referer': 'https://www.comicbz.com/'
                }
                response = await client.get(image_url, headers=headers)
                response.raise_for_status()
                
                image_data = response.content
                
                ext = '.jpg'
                if 'png' in response.headers.get('content-type', ''):
                    ext = '.png'
                elif 'webp' in response.headers.get('content-type', ''):
                    ext = '.webp'
                    
                url_hash = hashlib.md5(image_url.encode()).hexdigest()[:8]
                key = f"comics/{comic_id}/chapters/{chapter_id}/{image_index:03d}_{url_hash}{ext}"
                
                r2_url = self.upload_image(image_data, key)
                
                if r2_url:
                    return r2_url
                else:
                    return image_url
                    
            except Exception as e:
                print(f"    下载图片失败: {e}")
                return image_url


class ComicCrawler:
    BASE_URL = "https://www.comicbz.com"
    
    def __init__(self, headless: bool = True, upload_to_r2: bool = True):
        self.headless = headless
        self.upload_to_r2 = upload_to_r2
        self.r2_uploader = R2Uploader() if upload_to_r2 else None
        self.browser: Optional["Browser"] = None
        self.context = None
        self.page: Optional["Page"] = None
        
    async def init_browser(self):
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
        if self.browser:
            await self.browser.close()
        if hasattr(self, '_playwright'):
            await self._playwright.stop()
            
    async def new_page(self) -> "Page":
        return await self.context.new_page()
            
    async def fetch_comic_info(self, comic_url: str) -> Dict[str, Any]:
        """
        从漫画详情页获取漫画信息和章节列表
        """
        if not self.page:
            await self.init_browser()
            
        print(f"正在访问漫画详情页: {comic_url}")
        try:
            await self.page.goto(comic_url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3)
        except Exception as e:
            print(f"页面加载警告: {e}")
            await asyncio.sleep(5)
        
        result = {
            'comic_title': '',
            'comic_cover': '',
            'comic_description': '',
            'author': '',
            'tags': [],
            'status': 'ongoing',
            'chapters': [],
            'comic_url': comic_url
        }
        
        try:
            title_el = await self.page.query_selector('h1, .detail-info-title, .comic-title, [class*="title"]')
            if title_el:
                result['comic_title'] = await title_el.inner_text()
                result['comic_title'] = result['comic_title'].strip()
                
            cover_el = await self.page.query_selector('.detail-info-cover img, .comic-cover img, img[src*="cover"]')
            if cover_el:
                src = await cover_el.get_attribute('src')
                if src:
                    if src.startswith('//'):
                        src = 'https:' + src
                    result['comic_cover'] = src
                    
            desc_el = await self.page.query_selector('.detail-info-content, .comic-desc, [class*="desc"], [class*="summary"]')
            if desc_el:
                result['comic_description'] = await desc_el.inner_text()
                
            author_el = await self.page.query_selector('.detail-info-tip span, .author, [class*="author"]')
            if author_el:
                result['author'] = await author_el.inner_text()
                
            status_el = await self.page.query_selector('.detail-info-tip, [class*="status"]')
            if status_el:
                status_text = await status_el.inner_text()
                if '完結' in status_text or '完' in status_text:
                    result['status'] = 'completed'
                    
        except Exception as e:
            print(f"获取漫画基本信息失败: {e}")
            
        try:
            await asyncio.sleep(3)
            
            chapter_selectors = [
                '#chapterlist a',
                '.chapter-list a', 
                '#detail-list-select a',
                '.detail-list-select a',
                '[id*="chapter"] a',
                '[class*="chapter"] a',
                '.list a[href*="c_"]',
                'a[href*="/c_"]'
            ]
            
            chapter_links = []
            for selector in chapter_selectors:
                links = await self.page.query_selector_all(selector)
                if links:
                    chapter_links = links
                    print(f"  使用选择器 '{selector}' 找到 {len(links)} 个链接")
                    break
                    
            if not chapter_links:
                all_links = await self.page.query_selector_all('a[href*="c_"]')
                chapter_links = all_links
                print(f"  使用通用选择器找到 {len(all_links)} 个链接")
                
            for link in chapter_links:
                href = await link.get_attribute('href')
                text = await link.inner_text()
                if href and text:
                    if href.startswith('/'):
                        href = urljoin(self.BASE_URL, href)
                    chapter_num = self._extract_chapter_number(text)
                    result['chapters'].append({
                        'number': chapter_num,
                        'title': text.strip(),
                        'url': href
                    })
                    
            result['chapters'] = sorted(result['chapters'], key=lambda x: x['number'])
            print(f"获取到 {len(result['chapters'])} 个章节")
            
        except Exception as e:
            print(f"获取章节列表失败: {e}")
            
        return result
    
    async def fetch_chapter_images(self, chapter_url: str) -> List[str]:
        """
        从章节阅读页获取所有漫画图片
        """
        page = await self.new_page()
        images = []
        
        try:
            print(f"  正在访问章节页: {chapter_url}")
            try:
                await page.goto(chapter_url, wait_until="domcontentloaded", timeout=60000)
                await asyncio.sleep(2)
            except Exception as e:
                print(f"    页面加载警告: {e}")
                await asyncio.sleep(3)
            
            images = await self._extract_images_from_api(page, chapter_url)
            
            if not images:
                images = await self._scroll_and_extract_images(page)
                
            if not images:
                content = await page.content()
                img_patterns = [
                    r'(https://image\.comicbz\.com[^"\'\s]+)',
                    r'(https://[^"\']*mhpic[^"\'\s]+)',
                    r'imgurl\s*[=:]\s*["\']([^"\']+)["\']',
                ]
                
                for pattern in img_patterns:
                    matches = re.findall(pattern, content)
                    for match in matches:
                        if match.startswith('//'):
                            match = 'https:' + match
                        images.append(match)
                        
                images = list(set(images))
                
            images = [img for img in images if self._is_valid_comic_image(img)]
            images = list(set(images))
            images = sorted(images, key=lambda x: self._extract_image_number(x))
            
            print(f"  获取到 {len(images)} 张漫画图片")
            
        except Exception as e:
            print(f"  获取章节图片失败: {e}")
        finally:
            await page.close()
            
        return images
    
    async def upload_images_to_r2(self, images: List[str], comic_id: int, chapter_id: int) -> List[str]:
        """上传图片到R2"""
        if not self.r2_uploader or not self.r2_uploader.is_configured():
            print("    R2未配置，跳过上传")
            return images
            
        print(f"    开始上传 {len(images)} 张图片到R2...")
        uploaded_urls = []
        
        for i, img_url in enumerate(images):
            r2_url = await self.r2_uploader.download_and_upload(img_url, comic_id, chapter_id, i + 1)
            uploaded_urls.append(r2_url)
            if (i + 1) % 5 == 0:
                print(f"    已上传 {i + 1}/{len(images)} 张")
                
        print(f"    上传完成")
        return uploaded_urls
    
    async def _extract_images_from_api(self, page: "Page", chapter_url: str) -> List[str]:
        """通过页面交互获取所有图片"""
        images = []
        
        try:
            await asyncio.sleep(3)
            
            page_info = await page.evaluate('''() => {
                const text = document.body.innerText;
                const match = text.match(/(\d+)-(\d+)/);
                const img = document.querySelector('#cp_image');
                return {
                    totalPages: match ? parseInt(match[2]) : 1,
                    currentImage: img ? img.src : null,
                    hasShowNext: typeof ShowNext !== 'undefined'
                };
            }''')
            
            total_pages = page_info.get('totalPages', 1)
            print(f"    章节共 {total_pages} 页")
            
            if page_info.get('currentImage'):
                images.append(page_info['currentImage'])
            
            if page_info.get('hasShowNext') and total_pages > 1:
                for page_num in range(2, min(total_pages + 1, 100)):
                    try:
                        await page.evaluate('ShowNext()')
                    except Exception as e:
                        if 'is not defined' in str(e):
                            break
                        await asyncio.sleep(0.5)
                        continue
                    
                    await asyncio.sleep(1.5)
                    
                    img_info = await page.evaluate('''() => {
                        const img = document.querySelector('#cp_image');
                        return img ? img.src : null;
                    }''')
                    
                    if img_info and img_info not in images:
                        images.append(img_info)
                    else:
                        for retry in range(5):
                            await asyncio.sleep(0.8)
                            img_info = await page.evaluate('''() => {
                                const img = document.querySelector('#cp_image');
                                return img ? img.src : null;
                            }''')
                            if img_info and img_info not in images:
                                images.append(img_info)
                                break
                                
                    if len(images) >= total_pages:
                        break
                        
                    if page_num % 10 == 0:
                        print(f"    已获取 {len(images)}/{total_pages} 张")
                            
        except Exception as e:
            print(f"    API提取失败: {e}")
            
        return images
    
    def _is_valid_comic_image(self, url: str) -> bool:
        """检查是否是有效的漫画图片URL"""
        if not url:
            return False
        invalid_patterns = [
            'icon', 'logo', 'avatar', 'banner', 'button', 'loading',
            'css.comicbz', 'images/icon', 'images/bg', 'images/btn',
            'icon_back', 'icon_shangyi', 'icon_xiayi', 'loading.gif'
        ]
        for pattern in invalid_patterns:
            if pattern.lower() in url.lower():
                return False
        valid_patterns = ['image.comicbz', 'mhpic', 'manga', 'chapter', 'page']
        for pattern in valid_patterns:
            if pattern.lower() in url.lower():
                return True
        return False
    
    def _extract_image_number(self, url: str) -> int:
        """从URL提取图片序号"""
        match = re.search(r'/(\d+)\.', url)
        if match:
            return int(match.group(1))
        return 0
    
    async def _extract_images_from_js(self, page: "Page") -> List[str]:
        """从JavaScript变量中提取图片URL"""
        images = []
        
        try:
            js_images = await page.evaluate('''() => {
                const images = [];
                
                if (typeof imglist !== 'undefined' && Array.isArray(imglist)) {
                    images.push(...imglist);
                }
                if (typeof chapterImages !== 'undefined' && Array.isArray(chapterImages)) {
                    images.push(...chapterImages);
                }
                if (typeof pageImages !== 'undefined' && Array.isArray(pageImages)) {
                    images.push(...pageImages);
                }
                if (typeof imageUrls !== 'undefined' && Array.isArray(imageUrls)) {
                    images.push(...imageUrls);
                }
                
                const scripts = document.querySelectorAll('script');
                scripts.forEach(script => {
                    const content = script.textContent;
                    if (content && (content.includes('mhpic') || content.includes('imgurl'))) {
                        const matches = content.match(/["'](https?:[^"']*mhpic[^"']*)["']/g);
                        if (matches) {
                            matches.forEach(m => {
                                const url = m.replace(/["']/g, '');
                                images.push(url);
                            });
                        }
                    }
                });
                
                return images;
            }''')
            
            for img in js_images:
                if isinstance(img, str):
                    if img.startswith('//'):
                        img = 'https:' + img
                    images.append(img)
                elif isinstance(img, dict):
                    url = img.get('url') or img.get('src') or img.get('imgurl')
                    if url:
                        if url.startswith('//'):
                            url = 'https:' + url
                        images.append(url)
                        
        except Exception as e:
            print(f"    从JS提取失败: {e}")
            
        return images
    
    async def _scroll_and_extract_images(self, page: "Page") -> List[str]:
        """滚动页面并提取图片"""
        images = []
        
        try:
            for i in range(60):
                await page.evaluate('window.scrollBy(0, window.innerHeight * 2)')
                await asyncio.sleep(0.2)
                
                if i % 10 == 9:
                    img_elements = await page.query_selector_all('img')
                    for img in img_elements:
                        src = await img.get_attribute('src')
                        data_src = await img.get_attribute('data-src')
                        
                        for url in [src, data_src]:
                            if url:
                                if url.startswith('//'):
                                    url = 'https:' + url
                                images.append(url)
                                
            images = list(set(images))
            
        except Exception as e:
            print(f"    滚动提取失败: {e}")
            
        return images
    
    async def _intercept_network_images(self, page: "Page", url: str) -> List[str]:
        """通过拦截网络请求获取图片"""
        images = []
        
        try:
            new_page = await self.new_page()
            
            async def handle_response(response):
                resp_url = response.url
                if 'mhpic' in resp_url or ('comicbz' in resp_url and any(ext in resp_url.lower() for ext in ['.jpg', '.jpeg', '.png', '.webp'])):
                    images.append(resp_url)
                    
            new_page.on('response', handle_response)
            
            await new_page.goto(url, wait_until="networkidle")
            await asyncio.sleep(2)
            
            for _ in range(10):
                await new_page.evaluate('window.scrollBy(0, window.innerHeight)')
                await asyncio.sleep(0.3)
                
            await new_page.close()
            
        except Exception as e:
            print(f"    网络拦截失败: {e}")
            
        return list(set(images))
    
    def _extract_chapter_number(self, text: str) -> int:
        """从章节标题提取章节号"""
        match = re.search(r'第?\s*(\d+)\s*話|话|章', text)
        if match:
            return int(match.group(1))
        match = re.search(r'(\d+)', text)
        if match:
            return int(match.group(1))
        return 0


def sync_comic_to_database(db: Session, data: Dict[str, Any]) -> Comic:
    """同步漫画信息到数据库"""
    slug = urlparse(data['comic_url']).path.strip('/').replace('/', '-')
    
    comic = db.query(Comic).filter(Comic.slug == slug).first()
    
    if not comic:
        default_category = db.query(Category).first()
        if not default_category:
            default_category = Category(name="未分类", slug="uncategorized", sort_order=0, is_active=True)
            db.add(default_category)
            db.flush()
            
        comic = Comic(
            title=data['comic_title'] or f"漫画-{slug}",
            slug=slug,
            cover_url=data['comic_cover'],
            description=data['comic_description'],
            author=data.get('author', ''),
            tags=data.get('tags') if data.get('tags') else None,
            status=ComicStatus.COMPLETED if data.get('status') == 'completed' else ComicStatus.ONGOING,
            audit_status=AuditStatus.APPROVED,
            category_id=default_category.id
        )
        db.add(comic)
        db.flush()
        print(f"创建漫画: {comic.title} (ID: {comic.id})")
    else:
        print(f"漫画已存在: {comic.title} (ID: {comic.id})")
        
    return comic


def sync_chapter_to_database(db: Session, comic: Comic, chapter_data: Dict[str, Any], images: List[str]) -> Optional[int]:
    """同步章节到数据库"""
    if not images:
        print(f"  章节 {chapter_data['number']} 没有图片，跳过")
        return None
        
    chapter = db.query(Chapter).filter(
        Chapter.comic_id == comic.id,
        Chapter.chapter_number == chapter_data['number']
    ).first()
    
    if chapter:
        chapter.image_urls = images
        chapter.title = chapter_data['title']
        print(f"  更新章节: 第{chapter_data['number']}话 ({len(images)}张图片)")
    else:
        chapter = Chapter(
            comic_id=comic.id,
            chapter_number=chapter_data['number'],
            title=chapter_data['title'],
            image_urls=images
        )
        db.add(chapter)
        print(f"  创建章节: 第{chapter_data['number']}话 ({len(images)}张图片)")
        
    db.commit()
    db.refresh(chapter)
    
    return chapter.id


async def crawl_comic(url: str, headless: bool = True, max_chapters: int = 0, upload_to_r2: bool = True):
    """
    爬取漫画所有章节
    max_chapters: 最大爬取章节数，0表示全部爬取
    upload_to_r2: 是否上传图片到R2
    """
    crawler = ComicCrawler(headless=headless, upload_to_r2=upload_to_r2)
    
    try:
        await crawler.init_browser()
        
        comic_data = await crawler.fetch_comic_info(url)
        
        print("\n=== 漫画信息 ===")
        print(f"标题: {comic_data['comic_title']}")
        print(f"封面: {comic_data['comic_cover']}")
        print(f"章节数: {len(comic_data['chapters'])}")
        
        db = SessionLocal()
        try:
            comic = sync_comic_to_database(db, comic_data)
            
            chapters_to_crawl = comic_data['chapters']
            if max_chapters > 0:
                chapters_to_crawl = chapters_to_crawl[:max_chapters]
                
            print(f"\n开始爬取 {len(chapters_to_crawl)} 个章节...")
            
            for i, chapter in enumerate(chapters_to_crawl):
                print(f"\n[{i+1}/{len(chapters_to_crawl)}] {chapter['title']}")
                
                images = await crawler.fetch_chapter_images(chapter['url'])
                
                if images:
                    temp_chapter = Chapter(
                        comic_id=comic.id,
                        chapter_number=chapter['number'],
                        title=chapter['title'],
                        image_urls=images
                    )
                    db.add(temp_chapter)
                    db.flush()
                    
                    if upload_to_r2:
                        images = await crawler.upload_images_to_r2(images, comic.id, temp_chapter.id)
                        
                    temp_chapter.image_urls = images
                    db.commit()
                    
                    print(f"  保存章节: 第{chapter['number']}话 ({len(images)}张图片)")
                    print(f"  前3张图片:")
                    for img in images[:3]:
                        print(f"    - {img}")
                else:
                    print(f"  未获取到图片")
                    
                await asyncio.sleep(0.5)
                
        finally:
            db.close()
            
        return comic_data
        
    finally:
        await crawler.close()


async def crawl_single_chapter(chapter_url: str, headless: bool = True, upload_to_r2: bool = True):
    """爬取单个章节"""
    crawler = ComicCrawler(headless=headless, upload_to_r2=upload_to_r2)
    
    try:
        await crawler.init_browser()
        
        comic_url = None
        comic_url_match = re.match(r'(https://www\.comicbz\.com/\w+/)', chapter_url)
        if comic_url_match:
            potential_url = comic_url_match.group(1)
            if not re.match(r'https://www\.comicbz\.com/m\d+/?$', potential_url.rstrip('/')):
                comic_url = potential_url
        
        comic_data = {'comic_title': '', 'comic_cover': '', 'comic_description': '', 
                      'author': '', 'tags': [], 'status': 'ongoing', 'chapters': [], 
                      'comic_url': comic_url or chapter_url}
        
        if comic_url:
            print(f"漫画主页: {comic_url}")
            comic_data = await crawler.fetch_comic_info(comic_url)
        
        images = await crawler.fetch_chapter_images(chapter_url)
        
        print("\n=== 爬取结果 ===")
        print(f"漫画标题: {comic_data['comic_title'] or '未知漫画'}")
        print(f"图片数量: {len(images)}")
        
        if images:
            db = SessionLocal()
            try:
                comic = sync_comic_to_database(db, comic_data)
                
                chapter_num = 1
                match = re.search(r'/c_(\d+)/?$', chapter_url)
                if match:
                    chapter_num = int(match.group(1))
                    
                chapter_data = {
                    'number': chapter_num,
                    'title': f"第{chapter_num}话"
                }
                
                temp_chapter = Chapter(
                    comic_id=comic.id,
                    chapter_number=chapter_num,
                    title=chapter_data['title'],
                    image_urls=images
                )
                db.add(temp_chapter)
                db.flush()
                
                if upload_to_r2:
                    images = await crawler.upload_images_to_r2(images, comic.id, temp_chapter.id)
                    
                temp_chapter.image_urls = images
                db.commit()
                
                print(f"\n数据已同步到数据库，章节ID: {temp_chapter.id}")
                print(f"前3张图片:")
                for img in images[:3]:
                    print(f"  - {img}")
            finally:
                db.close()
                
        return {'comic': comic_data, 'images': images}
        
    finally:
        await crawler.close()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="漫画爬虫 - 从 comicbz.com 获取漫画数据")
    parser.add_argument("url", help="漫画URL，例如: https://www.comicbz.com/207bz/")
    parser.add_argument("--max", type=int, default=0, help="最大爬取章节数，0表示全部")
    parser.add_argument("--headless", action="store_true", help="无头模式（不显示浏览器窗口，可能被反爬检测）")
    parser.add_argument("--no-upload", action="store_true", help="不上传图片到R2，仅保存原始URL")
    
    args = parser.parse_args()
    
    if not HAS_PLAYWRIGHT:
        print("错误: 需要安装 playwright")
        print("运行: pip install playwright && playwright install chromium")
        sys.exit(1)
        
    upload_to_r2 = not args.no_upload
    
    if upload_to_r2 and not HAS_BOTO3:
        print("警告: 需要安装 boto3 才能上传到R2")
        print("运行: pip install boto3")
        print("将使用原始图片URL\n")
        upload_to_r2 = False
        
    if '/c_' in args.url or re.match(r'https://www\.comicbz\.com/m\d+', args.url):
        asyncio.run(crawl_single_chapter(args.url, headless=args.headless, upload_to_r2=upload_to_r2))
    else:
        asyncio.run(crawl_comic(args.url, headless=args.headless, max_chapters=args.max, upload_to_r2=upload_to_r2))
