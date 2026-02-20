"""
comicbz.com 爬虫
"""
import asyncio
import re
from typing import List, Dict, Any, TYPE_CHECKING
from urllib.parse import urljoin

if TYPE_CHECKING:
    from playwright.async_api import Page

from ..base import BaseCrawler


class ComicBzCrawler(BaseCrawler):
    """comicbz.com 爬虫"""
    
    name = "comicbz"
    supported_domains = ["comicbz.com"]
    BASE_URL = "https://www.comicbz.com"
    
    async def fetch_comic_info(self, url: str) -> Dict[str, Any]:
        """获取漫画信息"""
        if not self.page:
            await self.init_browser()
            
        print(f"正在访问漫画详情页: {url}")
        try:
            await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3)
        except Exception as e:
            print(f"页面加载警告: {e}")
            await asyncio.sleep(5)
        
        result = {
            'title': '',
            'cover_url': '',
            'description': '',
            'author': '',
            'tags': [],
            'status': 'ongoing',
            'source_url': url,
            'chapters': []
        }
        
        try:
            title_el = await self.page.query_selector('h1, .detail-info-title, .comic-title, [class*="title"]')
            if title_el:
                result['title'] = (await title_el.inner_text()).strip()
                
            cover_el = await self.page.query_selector('.detail-info-cover img, .comic-cover img, img[src*="cover"]')
            if cover_el:
                src = await cover_el.get_attribute('src')
                if src:
                    if src.startswith('//'):
                        src = 'https:' + src
                    result['cover_url'] = src
                    
            desc_el = await self.page.query_selector('.detail-info-content, .comic-desc, [class*="desc"], [class*="summary"]')
            if desc_el:
                result['description'] = await desc_el.inner_text()
                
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
        """获取章节图片"""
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
            
            images = await self._extract_images_from_page(page, chapter_url)
            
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
    
    async def _extract_images_from_page(self, page: "Page", chapter_url: str) -> List[str]:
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
            print(f"    页面提取失败: {e}")
            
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
    
    def _extract_chapter_number(self, text: str) -> int:
        """从章节标题提取章节号"""
        match = re.search(r'第?\s*(\d+)\s*話|话|章', text)
        if match:
            return int(match.group(1))
        match = re.search(r'(\d+)', text)
        if match:
            return int(match.group(1))
        return 0
