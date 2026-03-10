"""
测试脚本：向目标邮箱发送包含已摄取论文的邮件

运行方式：
    cd backend
    uv run python scripts/send_test_email.py
"""

import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

# 添加项目根目录到路径
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from dotenv import load_dotenv
from loguru import logger

from src.services.email_service import EmailService
from src.storage.schemas import Paper
from src.database.connection import get_session

# 加载环境变量
env_path = backend_dir / ".env"
load_dotenv(env_path)


def fetch_recent_papers(days: int = 7, limit: int = 50) -> list:
    """获取最近的论文"""
    logger.info(f"正在查询最近 {days} 天的论文...")
    
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    with get_session() as session:
        papers = (
            session.query(Paper)
            .filter(Paper.ingested_at >= cutoff_date)
            .order_by(Paper.published_date.desc())
            .limit(limit)
            .all()
        )
        
        # 确保对象在会话关闭后仍可用
        session.expunge_all()
        
        return papers


def render_simple_email_html(papers: list) -> str:
    """生成简单的邮件HTML"""
    
    # 按来源分组
    grouped = {}
    for paper in papers:
        source = paper.source or "unknown"
        if source not in grouped:
            grouped[source] = []
        grouped[source].append(paper)
    
    # 生成论文卡片
    papers_html = ""
    
    section_titles = {
        "arxiv": "🔥 最新预印本 (ArXiv)",
        "semantic_scholar": "⭐ 高质量论文 (Semantic Scholar)",
        "unknown": "📚 其他来源"
    }
    
    for source in ["semantic_scholar", "arxiv", "unknown"]:
        if source not in grouped:
            continue
        
        papers_html += f"""
        <div style="margin: 30px 0;">
            <h2 style="color: #667eea; border-bottom: 2px solid #667eea; padding-bottom: 10px;">
                {section_titles.get(source, source)}
            </h2>
        """
        
        for paper in grouped[source]:
            # 生成来源标签
            source_badge_color = "#ef4444" if source == "arxiv" else "#3b82f6"
            source_badge_text = "ArXiv" if source == "arxiv" else "S2"
            
            # 截断摘要
            abstract = paper.abstract or "暂无摘要"
            if len(abstract) > 300:
                abstract = abstract[:300] + "..."
            
            # 作者列表
            authors = paper.authors or []
            if isinstance(authors, str):
                import json
                try:
                    authors = json.loads(authors)
                except:
                    authors = [authors]
            
            author_str = ", ".join(authors[:3])
            if len(authors) > 3:
                author_str += " 等"
            
            # 引用数标签
            citation_badge = ""
            if source == "semantic_scholar" and paper.citation_count:
                citation_badge = f'<span style="display: inline-block; background: #10b981; color: white; padding: 3px 8px; border-radius: 4px; font-size: 12px; margin-left: 8px;">📊 {paper.citation_count} 引用</span>'
            
            # 会议/期刊标签
            venue_badge = ""
            if paper.venue:
                venue_badge = f'<span style="display: inline-block; background: #f59e0b; color: white; padding: 3px 8px; border-radius: 4px; font-size: 12px; margin-left: 8px;">📖 {paper.venue}</span>'
            
            papers_html += f"""
            <div style="border: 1px solid #e5e7eb; border-left: 4px solid {source_badge_color}; padding: 20px; margin: 15px 0; border-radius: 8px; background: #fafafa;">
                <h3 style="margin: 0 0 10px 0; color: #1f2937;">
                    <a href="{paper.paper_url or '#'}" style="color: #2563eb; text-decoration: none;">{paper.title}</a>
                </h3>
                
                <div style="margin: 10px 0;">
                    <span style="display: inline-block; background: {source_badge_color}; color: white; padding: 3px 8px; border-radius: 4px; font-size: 12px;">{source_badge_text}</span>
                    {citation_badge}
                    {venue_badge}
                </div>
                
                <p style="color: #6b7280; margin: 10px 0;"><strong>作者：</strong>{author_str}</p>
                <p style="color: #6b7280; margin: 10px 0;"><strong>发布：</strong>{paper.published_date.strftime('%Y-%m-%d') if paper.published_date else '未知'}</p>
                <p style="color: #374151; margin: 15px 0; line-height: 1.6;">{abstract}</p>
                
                <div style="margin-top: 15px;">
                    <a href="{paper.paper_url or '#'}" style="display: inline-block; background: #667eea; color: white; padding: 8px 16px; border-radius: 6px; text-decoration: none; margin-right: 10px;">📄 查看论文</a>
                    {f'<a href="{paper.pdf_url}" style="display: inline-block; background: #059669; color: white; padding: 8px 16px; border-radius: 6px; text-decoration: none;">⬇️ 下载 PDF</a>' if paper.pdf_url else ''}
                </div>
            </div>
            """
        
        papers_html += "</div>"
    
    current_date = datetime.now().strftime("%Y年%m月%d日")
    
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>论文周报</title>
</head>
<body style="font-family: 'Microsoft YaHei', Arial, sans-serif; margin: 0; padding: 0; background: #f3f4f6;">
    <div style="max-width: 800px; margin: 0 auto; background: white;">
        <!-- Header -->
        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 40px 20px; text-align: center;">
            <h1 style="margin: 0 0 10px 0; font-size: 32px;">📬 论文推荐周报</h1>
            <p style="margin: 5px 0; opacity: 0.9;">Real-Time Reviewer 测试邮件</p>
            <p style="margin: 5px 0; font-size: 14px; opacity: 0.8;">{current_date}</p>
            <div style="margin-top: 15px; padding: 10px 20px; background: rgba(255,255,255,0.2); border-radius: 20px; display: inline-block;">
                <strong>📊 本期共 {len(papers)} 篇论文</strong>
            </div>
        </div>
        
        <!-- Content -->
        <div style="padding: 30px 20px;">
            {papers_html}
        </div>
        
        <!-- Footer -->
        <div style="background: #f9fafb; padding: 20px; text-align: center; border-top: 1px solid #e5e7eb;">
            <p style="color: #6b7280; margin: 5px 0; font-size: 14px;">
                由 <strong>Real-Time Reviewer</strong> 自动生成
            </p>
            <p style="color: #9ca3af; margin: 5px 0; font-size: 12px;">
                这是一封测试邮件，用于验证邮件发送功能
            </p>
        </div>
    </div>
</body>
</html>
"""
    
    return html_content


def main():
    """主函数"""
    logger.info("=" * 60)
    logger.info("测试邮件发送功能")
    logger.info("=" * 60)
    
    # 1. 获取配置
    target_email = os.getenv("DEFAULT_TARGET_EMAIL")
    sender_email = os.getenv("EMAIL_SENDER_EMAIL")
    sender_password = os.getenv("EMAIL_SENDER_PASSWORD")
    
    if not target_email:
        logger.error("❌ 未配置 DEFAULT_TARGET_EMAIL 环境变量")
        return
    
    if not sender_email or not sender_password:
        logger.error("❌ 未配置邮件发送凭证")
        return
    
    logger.info(f"📧 发送者: {sender_email}")
    logger.info(f"📧 接收者: {target_email}")
    
    # 2. 查询论文
    logger.info("\n正在查询最近的论文...")
    papers = fetch_recent_papers(days=30, limit=50)
    
    if not papers:
        logger.warning("⚠️ 数据库中没有论文，请先运行爬虫")
        return
    
    logger.success(f"✅ 找到 {len(papers)} 篇论文")
    
    # 按来源统计
    source_count = {}
    for paper in papers:
        source = paper.source or "unknown"
        source_count[source] = source_count.get(source, 0) + 1
    
    logger.info("📊 论文来源分布:")
    for source, count in source_count.items():
        logger.info(f"  - {source}: {count} 篇")
    
    # 3. 生成邮件
    logger.info("\n正在生成邮件内容...")
    html_content = render_simple_email_html(papers)
    logger.success(f"✅ 邮件内容生成完成 ({len(html_content)} 字节)")
    
    # 4. 发送邮件
    logger.info("\n正在发送邮件...")
    email_service = EmailService(
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        sender_email=sender_email,
        sender_password=sender_password
    )
    
    subject = f"📬 论文推荐测试 - {len(papers)} 篇论文 ({datetime.now().strftime('%Y-%m-%d')})"
    
    success = email_service._send_email(
        recipient=target_email,
        subject=subject,
        html_content=html_content
    )
    
    if success:
        logger.success("=" * 60)
        logger.success("✅ 邮件发送成功！")
        logger.success(f"📧 已发送到: {target_email}")
        logger.success(f"📊 包含论文: {len(papers)} 篇")
        logger.success("=" * 60)
    else:
        logger.error("=" * 60)
        logger.error("❌ 邮件发送失败")
        logger.error("=" * 60)


if __name__ == "__main__":
    main()
