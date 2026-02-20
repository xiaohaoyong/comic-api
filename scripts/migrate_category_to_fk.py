"""
迁移脚本：将comics表的category字符串字段迁移到category_id外键

执行步骤：
1. 确保categories表已存在且有数据
2. 为comics表中已有数据匹配category_id
3. 删除旧的category字段
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import engine, SessionLocal
from app.models import Category

def migrate():
    db = SessionLocal()
    
    try:
        print("开始迁移...")
        
        # 1. 检查categories表是否有数据
        categories = db.query(Category).all()
        if not categories:
            print("警告：categories表为空，请先添加分类数据")
            return
        
        category_map = {c.name: c.id for c in categories}
        print(f"已有分类: {list(category_map.keys())}")
        
        # 2. 使用原生SQL查询和更新（因为ORM模型已删除category字段）
        # 先检查category列是否存在
        check_col_sql = text("""
            SELECT COLUMN_NAME 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'comics' 
            AND COLUMN_NAME = 'category'
        """)
        result = db.execute(check_col_sql).fetchone()
        
        if not result:
            print("category列已不存在，无需迁移数据")
        else:
            # 迁移数据
            for cat_name, cat_id in category_map.items():
                update_sql = text("""
                    UPDATE comics 
                    SET category_id = :cat_id 
                    WHERE category = :cat_name AND (category_id IS NULL OR category_id = 0)
                """)
                db.execute(update_sql, {"cat_id": cat_id, "cat_name": cat_name})
                print(f"  分类 [{cat_name}] -> category_id={cat_id}")
            
            db.commit()
            print("\n数据迁移完成")
        
        # 3. 删除旧字段
        print("\n删除旧的category字段...")
        try:
            db.execute(text("ALTER TABLE comics DROP COLUMN category"))
            db.commit()
            print("成功删除category字段")
        except Exception as e:
            if "check that column" in str(e).lower() or "doesn't exist" in str(e).lower():
                print("category字段已不存在")
            else:
                raise
        
        print("\n迁移完成!")
        
    except Exception as e:
        db.rollback()
        print(f"迁移失败: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    migrate()
