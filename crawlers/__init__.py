"""
漫画爬虫模块
支持多网站爬取，R2上传，数据库同步
"""
from .base import BaseCrawler
from .uploader import R2Uploader
from .syncer import DatabaseSyncer

__all__ = ['BaseCrawler', 'R2Uploader', 'DatabaseSyncer']
