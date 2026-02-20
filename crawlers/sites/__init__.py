"""
支持的网站爬虫
"""
from .comicbz import ComicBzCrawler
from .semanhua8 import Semanhua8Crawler

__all__ = ['ComicBzCrawler', 'Semanhua8Crawler']

CRAWLERS = [
    ComicBzCrawler,
    Semanhua8Crawler,
]

def get_crawler(url: str):
    """根据URL获取对应的爬虫"""
    for crawler_cls in CRAWLERS:
        if crawler_cls.can_handle(url):
            return crawler_cls
    return None
