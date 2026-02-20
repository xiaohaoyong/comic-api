"""
1semanhua8.top 爬虫
"""
import asyncio
import re
from typing import List, Dict, Any, TYPE_CHECKING
from urllib.parse import urljoin, urlparse

if TYPE_CHECKING:
    from playwright.async_api import Page

from ..base import BaseCrawler


class Semanhua8Crawler(BaseCrawler):
    """1semanhua8.top 爬虫"""
    
    name = "semanhua8"
    supported_domains = ["1semanhua8.top", "semanhua8.top"]
    BASE_URL = "https://www.1semanhua8.top"
    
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
            title_el = await self.page.query_selector('.detail-main-info h1, .comic-info h1, .info h1, h1.title')
            if title_el:
                result['title'] = (await title_el.inner_text()).strip()
                
            cover_el = await self.page.query_selector('.detail-main-info img, .comic-cover img, .info img, img.cover')
            if cover_el:
                src = await cover_el.get_attribute('src')
                if src:
                    if src.startswith('//'):
                        src = 'https:' + src
                    result['cover_url'] = src
                    
            desc_el = await self.page.query_selector('.detail-main-info .content, .comic-desc, .intro, .content')
            if desc_el:
                result['description'] = (await desc_el.inner_text()).strip()
                
            author_el = await self.page.query_selector('.detail-main-info .author, .author-name, span:has-text("作者")')
            if author_el:
                result['author'] = (await author_el.inner_text()).strip()
                
            status_el = await self.page.query_selector('.detail-main-info .status, span:has-text("状态")')
            if status_el:
                status_text = await status_el.inner_text()
                if '完' in status_text:
                    result['status'] = 'completed'
                    
            tags_els = await self.page.query_selector_all('.detail-main-info .tag a, .tags a')
            for tag_el in tags_els:
                tag_text = await tag_el.inner_text()
                if tag_text and tag_text.strip():
                    result['tags'].append(tag_text.strip())
                    
        except Exception as e:
            print(f"获取漫画基本信息失败: {e}")
            
        try:
            await asyncio.sleep(2)
            
            chapter_selectors = [
                '.chapter-list li a',
                '.chapter-item a',
                '.chapters li a',
                'a[href*="/chapter/"]',
                '.scroll a',
                '#chapterlist a',
            ]
            
            chapter_links = []
            for selector in chapter_selectors:
                links = await self.page.query_selector_all(selector)
                if links and len(links) > 0:
                    chapter_links = links
                    print(f"  使用选择器 '{selector}' 找到 {len(links)} 个链接")
                    break
            
            seen_urls = set()
            for link in chapter_links:
                href = await link.get_attribute('href')
                text = await link.inner_text()
                if href and text and href not in seen_urls:
                    if '/mh/' in href and '/mh/' not in str(seen_urls):
                        continue
                    seen_urls.add(href)
                    if href.startswith('/'):
                        href = urljoin(self.BASE_URL, href)
                    chapter_num = self._extract_chapter_number(text, href)
                    if chapter_num > 0 or '开始阅读' in text:
                        result['chapters'].append({
                            'number': chapter_num if chapter_num > 0 else 1,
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
                await asyncio.sleep(3)
            except Exception as e:
                print(f"    页面加载警告: {e}")
                await asyncio.sleep(5)
            
            images = await self._extract_images_from_page(page)
            
            if not images:
                images = await self._scroll_and_extract(page)
                
            images = list(dict.fromkeys(images))
            images = [img for img in images if self._is_valid_image(img)]
            
            print(f"  获取到 {len(images)} 张漫画图片")
            
        except Exception as e:
            print(f"  获取章节图片失败: {e}")
        finally:
            await page.close()
            
        return images
    
    async def _extract_images_from_page(self, page: "Page") -> List[str]:
        """从页面提取图片"""
        images = []
        
        try:
            js_images = await page.evaluate('''() => {
                const images = [];
                
                if (typeof chapterImages !== 'undefined' && Array.isArray(chapterImages)) {
                    images.push(...chapterImages);
                }
                if (typeof imageUrls !== 'undefined' && Array.isArray(imageUrls)) {
                    images.push(...imageUrls);
                }
                if (typeof imglist !== 'undefined' && Array.isArray(imglist)) {
                    images.push(...imglist);
                }
                if (typeof pages !== 'undefined' && Array.isArray(pages)) {
                    pages.forEach(p => {
                        if (typeof p === 'string') images.push(p);
                        else if (p.url) images.push(p.url);
                        else if (p.src) images.push(p.src);
                        else if (p.image) images.push(p.image);
                    });
                }
                
                const scripts = document.querySelectorAll('script');
                scripts.forEach(script => {
                    const content = script.textContent || script.innerHTML;
                    if (content) {
                        const patterns = [
                            /["'](https?:\/\/[^"']+\.(jpg|jpeg|png|webp|gif)[^"']*)["']/gi,
                            /imgurl\s*[=:]\s*["']([^"']+)["']/gi,
                            /image\s*[=:]\s*["']([^"']+)["']/gi,
                        ];
                        patterns.forEach(pattern => {
                            let match;
                            while ((match = pattern.exec(content)) !== null) {
                                images.push(match[1]);
                            }
                        });
                    }
                });
                
                return images;
            }''')
            
            for img in js_images:
                if isinstance(img, str) and img:
                    if img.startswith('//'):
                        img = 'https:' + img
                    images.append(img)
                elif isinstance(img, dict):
                    url = img.get('url') or img.get('src') or img.get('image')
                    if url:
                        if url.startswith('//'):
                            url = 'https:' + url
                        images.append(url)
                        
            if images:
                print(f"    从JS变量获取到 {len(images)} 张图片")
                
        except Exception as e:
            print(f"    JS提取失败: {e}")
            
        return images
    
    async def _scroll_and_extract(self, page: "Page") -> List[str]:
        """滚动页面提取图片"""
        images = []
        
        try:
            img_selectors = [
                '.comic-page img',
                '.chapter-content img',
                '.reader img',
                '#images img',
                '.page img',
                'img[data-src]',
                'img[src*="mhpic"]',
                'img[src*="comic"]',
                'img[src*="chapter"]',
                'img'
            ]
            
            for selector in img_selectors:
                img_elements = await page.query_selector_all(selector)
                if img_elements and len(img_elements) > 3:
                    print(f"    使用选择器 '{selector}' 找到 {len(img_elements)} 张图片")
                    for img in img_elements:
                        src = await img.get_attribute('src')
                        data_src = await img.get_attribute('data-src')
                        
                        for url in [src, data_src]:
                            if url:
                                if url.startswith('//'):
                                    url = 'https:' + url
                                if not url.startswith('data:'):
                                    images.append(url)
                    break
            
            if not images:
                for i in range(10):
                    await page.evaluate('window.scrollBy(0, window.innerHeight)')
                    await asyncio.sleep(0.3)
                    
                for selector in img_selectors:
                    img_elements = await page.query_selector_all(selector)
                    for img in img_elements:
                        src = await img.get_attribute('src')
                        data_src = await img.get_attribute('data-src')
                        
                        for url in [src, data_src]:
                            if url:
                                if url.startswith('//'):
                                    url = 'https:' + url
                                if not url.startswith('data:'):
                                    images.append(url)
                                    
        except Exception as e:
            print(f"    滚动提取失败: {e}")
            
        return images
    
    def _is_valid_image(self, url: str) -> bool:
        """检查是否是有效的漫画图片URL"""
        if not url:
            return False
        invalid_patterns = [
            'icon', 'logo', 'avatar', 'banner', 'button', 'loading',
            'favicon', 'ads', 'adv', 'static', 'css'
        ]
        url_lower = url.lower()
        for pattern in invalid_patterns:
            if pattern in url_lower:
                return False
        valid_extensions = ['.jpg', '.jpeg', '.png', '.webp', '.gif']
        return any(ext in url_lower for ext in valid_extensions)
    
    def _extract_chapter_number(self, text: str, url: str = '') -> int:
        """从章节标题或URL提取章节号"""
        match = re.search(r'第?\s*(\d+)\s*話|话|章|集', text)
        if match:
            return int(match.group(1))
        if url:
            match = re.search(r'/chapter/(\d+)', url)
            if match:
                return int(match.group(1))
            match = re.search(r'/(\d+)\.html', url)
            if match:
                return int(match.group(1))
        match = re.search(r'(\d+)', text)
        if match:
            return int(match.group(1))
        return 0
