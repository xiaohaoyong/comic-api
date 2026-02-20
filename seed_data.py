import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal
from app.models import Comic, Chapter, AuditStatus, ComicStatus
import json

db = SessionLocal()

comics_data = [
    {
        "title": "斗罗大陆",
        "author": "唐家三少",
        "category": "热血",
        "description": "唐三穿越到斗罗大陆，觉醒双生武魂，开启传奇之旅。",
        "cover_url": "https://picsum.photos/seed/comic1/300/400",
        "tags": ["热血", "玄幻", "冒险"],
        "is_featured": True,
        "rating": 92
    },
    {
        "title": "一人之下",
        "author": "米二",
        "category": "热血",
        "description": "张楚岚与冯宝宝的故事，揭开异人世界的秘密。",
        "cover_url": "https://picsum.photos/seed/comic2/300/400",
        "tags": ["热血", "都市", "异能"],
        "is_featured": True,
        "rating": 95
    },
    {
        "title": "狐妖小红娘",
        "author": "小新",
        "category": "恋爱",
        "description": "涂山苏苏与白月初的转世续缘之旅。",
        "cover_url": "https://picsum.photos/seed/comic3/300/400",
        "tags": ["恋爱", "古风", "玄幻"],
        "is_featured": True,
        "rating": 88
    },
    {
        "title": "镇魂街",
        "author": "许辰",
        "category": "热血",
        "description": "曹焱兵与曹玄亮兄弟的镇魂之旅。",
        "cover_url": "https://picsum.photos/seed/comic4/300/400",
        "tags": ["热血", "都市", "守护灵"],
        "is_featured": False,
        "rating": 90
    },
    {
        "title": "凡人修仙传",
        "author": "忘语",
        "category": "科幻",
        "description": "韩立从凡人一步步修炼成仙的故事。",
        "cover_url": "https://picsum.photos/seed/comic5/300/400",
        "tags": ["修仙", "玄幻", "冒险"],
        "is_featured": False,
        "rating": 91
    }
]

for data in comics_data:
    existing = db.query(Comic).filter(Comic.title == data["title"]).first()
    if existing:
        continue
    
    comic = Comic(
        title=data["title"],
        slug=data["title"].lower().replace(" ", "-"),
        author=data["author"],
        category=data["category"],
        description=data["description"],
        cover_url=data["cover_url"],
        tags=data["tags"],
        is_featured=data["is_featured"],
        rating=data["rating"],
        audit_status=AuditStatus.APPROVED,
        status=ComicStatus.ONGOING,
        free_chapters_count=3
    )
    db.add(comic)
    db.flush()
    
    for i in range(1, 11):
        chapter = Chapter(
            comic_id=comic.id,
            chapter_number=i,
            title=f"第{i}话",
            points_required=10 if i > 3 else 0,
            is_vip_only=i > 5,
            image_urls=[f"https://picsum.photos/seed/{comic.id}-{i}-{j}/800/1200" for j in range(1, 6)]
        )
        db.add(chapter)
    
    print(f"创建漫画: {data['title']} (10话)")

db.commit()
db.close()

print("\n测试数据创建完成!")
