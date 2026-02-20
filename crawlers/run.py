"""
漫画爬虫统一入口
支持多网站爬取，R2上传，数据库同步

使用方式:
    python crawlers/run.py "https://www.comicbz.com/m26053/"
    python crawlers/run.py "https://www.1semanhua8.top/mh/4146" --max 3
    python crawlers/run.py "https://www.comicbz.com/m26053/" --headless --no-upload
"""
import asyncio
import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from playwright.async_api import async_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

try:
    import boto3
    HAS_BOTO3 = True
except ImportError:
    HAS_BOTO3 = False

from crawlers.sites import get_crawler, CRAWLERS


def print_supported_sites():
    """打印支持的网站"""
    print("\n支持的网站:")
    for crawler in CRAWLERS:
        print(f"  - {crawler.name}: {', '.join(crawler.supported_domains)}")


async def main():
    parser = argparse.ArgumentParser(
        description="漫画爬虫 - 支持多网站爬取",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s "https://www.comicbz.com/m26053/"
  %(prog)s "https://www.1semanhua8.top/mh/4146" --max 3
  %(prog)s "https://www.comicbz.com/m26053/" --headless --no-upload
        """
    )
    
    parser.add_argument("url", nargs='?', help="漫画URL")
    parser.add_argument("--max", type=int, default=0, help="最大爬取章节数，0表示全部")
    parser.add_argument("--headless", action="store_true", help="无头模式（不显示浏览器窗口）")
    parser.add_argument("--no-upload", action="store_true", help="不上传图片到R2，仅保存原始URL")
    parser.add_argument("--list-sites", action="store_true", help="显示支持的网站列表")
    
    args = parser.parse_args()
    
    if args.list_sites:
        print_supported_sites()
        return
        
    if not args.url:
        parser.print_help()
        print_supported_sites()
        return
        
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
    
    crawler_cls = get_crawler(args.url)
    
    if not crawler_cls:
        print(f"错误: 不支持该网站: {args.url}")
        print_supported_sites()
        sys.exit(1)
        
    print(f"使用爬虫: {crawler_cls.name}")
    
    crawler = crawler_cls(headless=args.headless, upload_to_r2=upload_to_r2)
    
    try:
        await crawler.crawl_comic(args.url, max_chapters=args.max)
    except KeyboardInterrupt:
        print("\n用户中断")
    except Exception as e:
        print(f"爬取失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
