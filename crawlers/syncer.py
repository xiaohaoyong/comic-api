"""
数据库同步模块
"""
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Comic, Chapter, Category, ComicStatus, AuditStatus


class DatabaseSyncer:
    """数据库同步器"""
    
    def __init__(self):
        self.db: Optional[Session] = None
        
    def __enter__(self):
        self.db = SessionLocal()
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.db:
            self.db.close()
            
    def get_or_create_category(self, name: str = "未分类", slug: str = "uncategorized") -> Category:
        """获取或创建分类"""
        category = self.db.query(Category).filter(Category.slug == slug).first()
        if not category:
            category = Category(
                name=name,
                slug=slug,
                sort_order=0,
                is_active=True
            )
            self.db.add(category)
            self.db.flush()
        return category
    
    def sync_comic(self, data: Dict[str, Any]) -> Comic:
        """
        同步漫画信息到数据库
        
        Args:
            data: 漫画数据，包含:
                - title: 标题
                - slug: URL标识
                - cover_url: 封面URL
                - description: 简介
                - author: 作者
                - tags: 标签列表
                - status: 状态 (ongoing/completed)
                - source_url: 来源URL
                
        Returns:
            Comic对象
        """
        slug = data.get('slug') or self._generate_slug(data.get('source_url', ''))
        
        comic = self.db.query(Comic).filter(Comic.slug == slug).first()
        
        if not comic:
            category = self.get_or_create_category()
            
            status = ComicStatus.COMPLETED if data.get('status') == 'completed' else ComicStatus.ONGOING
            
            comic = Comic(
                title=data.get('title', f"漫画-{slug}"),
                slug=slug,
                cover_url=data.get('cover_url', ''),
                banner_url=data.get('banner_url'),
                description=data.get('description', ''),
                author=data.get('author', ''),
                tags=data.get('tags') if data.get('tags') else None,
                status=status,
                audit_status=AuditStatus.APPROVED,
                category_id=category.id
            )
            self.db.add(comic)
            self.db.flush()
            print(f"创建漫画: {comic.title} (ID: {comic.id})")
        else:
            if data.get('cover_url'):
                comic.cover_url = data['cover_url']
            if data.get('description'):
                comic.description = data['description']
            if data.get('author'):
                comic.author = data['author']
            print(f"漫画已存在: {comic.title} (ID: {comic.id})")
            
        return comic
    
    def sync_chapter(self, comic: Comic, chapter_data: Dict[str, Any], image_urls: List[str]) -> Optional[Chapter]:
        """
        同步章节到数据库
        
        Args:
            comic: 漫画对象
            chapter_data: 章节数据，包含:
                - number: 章节号
                - title: 章节标题
            image_urls: 图片URL列表
            
        Returns:
            Chapter对象或None
        """
        if not image_urls:
            print(f"  章节 {chapter_data.get('number', 0)} 没有图片，跳过")
            return None
            
        chapter_number = chapter_data.get('number', 0)
        
        chapter = self.db.query(Chapter).filter(
            Chapter.comic_id == comic.id,
            Chapter.chapter_number == chapter_number
        ).first()
        
        if chapter:
            chapter.image_urls = image_urls
            chapter.title = chapter_data.get('title', f"第{chapter_number}话")
            print(f"  更新章节: 第{chapter_number}话 ({len(image_urls)}张图片)")
        else:
            chapter = Chapter(
                comic_id=comic.id,
                chapter_number=chapter_number,
                title=chapter_data.get('title', f"第{chapter_number}话"),
                image_urls=image_urls
            )
            self.db.add(chapter)
            print(f"  创建章节: 第{chapter_number}话 ({len(image_urls)}张图片)")
            
        self.db.flush()
        return chapter
    
    def commit(self):
        """提交事务"""
        self.db.commit()
        
    def rollback(self):
        """回滚事务"""
        self.db.rollback()
        
    def _generate_slug(self, url: str) -> str:
        """从URL生成slug"""
        path = urlparse(url).path.strip('/')
        return path.replace('/', '-')
