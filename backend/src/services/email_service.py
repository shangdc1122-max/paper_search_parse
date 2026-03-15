"""Email service for sending paper digest notifications."""
import smtplib
import html
import re
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Union, TYPE_CHECKING

from loguru import logger
from sqlalchemy import case, or_

from src.services.subscription_service import SubscriptionService
from src.storage.schemas import Paper, EmailLog
from src.database.connection import get_session, SessionLocal

if TYPE_CHECKING:
    from src.config.schemas import AppConfig, EmailConfig


class EmailService:
    """
    Email service for sending paper digest notifications to subscribers.
    
    Sends weekly/daily paper summaries with links to ArXiv papers.
    """
    
    def __init__(self, smtp_host: str, smtp_port: int, 
                 sender_email: str, sender_password: str):
        """
        Initialize email service with SMTP configuration.
        
        Args:
            smtp_host: SMTP server hostname (e.g., "smtp.gmail.com")
            smtp_port: SMTP server port (e.g., 465 for SSL)
            sender_email: Sender email address
            sender_password: Sender email password or app-specific password
        """
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password
        logger.info(f"EmailService initialized for {sender_email}")
    
    def send_digest(self, subscription_id: str, recipient: str, days: int = 7) -> bool:
        """
        Send a digest email with recent papers for a subscription.
        
        Args:
            subscription_id: ID of the subscription
            recipient: Recipient email address
            days: Number of days to look back for papers (default: 7)
            
        Returns:
            True if email sent successfully, False otherwise
        """
        try:
            logger.info(f"Sending digest for subscription {subscription_id} to {recipient}")
            
            # Get subscription configuration
            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                logger.error(f"Subscription not found: {subscription_id}")
                return False
            
            # Fetch recent papers
            papers = self._fetch_papers_for_email(subscription_id, days)
            logger.info(f"Found {len(papers)} papers for subscription {subscription_id}")
            
            # Generate email subject
            subject = f"📬 {subscription.name} - 论文周报 ({datetime.now().strftime('%Y-%m-%d')})"
            
            # Generate HTML content
            if papers:
                html_content = self._render_email_html(subscription.name, papers)
            else:
                html_content = self._render_no_papers_email(subscription.name)
            
            # Send email
            success = self._send_email(recipient, subject, html_content)
            
            if success:
                logger.success(
                    f"Email sent successfully",
                    subscription_id=subscription_id,
                    recipient=recipient,
                    paper_count=len(papers)
                )
            else:
                logger.error(
                    f"Failed to send email",
                    subscription_id=subscription_id,
                    recipient=recipient
                )
            
            return success
        
        except Exception as e:
            logger.exception(f"Error sending digest for {subscription_id}: {e}")
            return False
    
    def send_subscription_digest(self, subscription_id: str, days: int = 7) -> bool:
        """Send a subscription digest email with database logging.

        Args:
            subscription_id: Subscription identifier.
            days: Number of days to look back.

        Returns:
            True if sent successfully, False otherwise.
        """
        subscription = SubscriptionService.get_subscription(subscription_id)
        if not subscription:
            logger.error("Subscription not found", subscription_id=subscription_id)
            self._log_email_send(subscription_id, 0, "failed", "Subscription not found")
            return False

        recipient = subscription.schedule.email_recipient
        if not recipient:
            logger.error("Email recipient not configured", subscription_id=subscription_id)
            self._log_email_send(subscription_id, 0, "failed", "No recipient configured")
            return False

        # Fetch papers
        papers = self._fetch_papers_for_email(subscription_id, days)
        
        # Generate email
        subject = f"📬 {subscription.name} - 论文周报 ({datetime.now().strftime('%Y-%m-%d')})"
        if papers:
            html_content = self._render_email_html(subscription.name, papers)
        else:
            html_content = self._render_no_papers_email(subscription.name)
        
        # Send email
        try:
            success = self._send_email(recipient, subject, html_content)
            
            # Log the send attempt
            if success:
                paper_ids = [paper.id for paper in papers]
                self._log_email_send(
                    subscription_id, 
                    len(papers), 
                    "success",
                    recipient_email=recipient,
                    paper_ids=paper_ids
                )
                logger.success(
                    "Email sent successfully",
                    subscription_id=subscription_id,
                    recipient=recipient,
                    paper_count=len(papers)
                )
            else:
                self._log_email_send(subscription_id, len(papers), "failed", "SMTP send failed")
                logger.error(
                    "Failed to send email",
                    subscription_id=subscription_id,
                    recipient=recipient
                )
            
            return success
            
        except Exception as e:
            error_msg = str(e)
            self._log_email_send(subscription_id, len(papers), "failed", error_msg)
            logger.exception("Error sending digest", subscription_id=subscription_id, error=error_msg)
            return False
    
    def _log_email_send(
        self,
        subscription_id: str,
        papers_count: int,
        status: str,
        error_message: Optional[str] = None,
        recipient_email: Optional[str] = None,
        paper_ids: Optional[List[int]] = None
    ) -> None:
        """Persist email send log to database.
        
        Args:
            subscription_id: Subscription ID
            papers_count: Number of papers in the email
            status: 'success' or 'failed'
            error_message: Error message if failed
            recipient_email: Recipient email address
            paper_ids: List of paper IDs included in the email
        """
        try:
            with SessionLocal() as session:
                log_entry = EmailLog(
                    subscription_id=subscription_id,
                    papers_count=papers_count,
                    status=status,
                    error_message=error_message,
                    recipient_email=recipient_email,
                    paper_ids=paper_ids,
                    extra_data={
                        "timestamp": datetime.utcnow().isoformat(),
                        "smtp_host": self.smtp_host,
                    }
                )
                session.add(log_entry)
                session.commit()
                logger.debug(f"Logged email send: {status}", subscription_id=subscription_id)
        except Exception as e:
            logger.exception(f"Failed to log email send: {e}")


    def _fetch_papers_for_email(self, subscription_id: str, days: int = 7) -> List[Paper]:
        """Fetch papers for email digest with multi-source support."""
        try:
            logger.debug("Fetching papers for subscription", subscription_id=subscription_id, days=days)
            cutoff_date = datetime.utcnow() - timedelta(days=days)

            subscription = SubscriptionService.get_subscription(subscription_id)
            if not subscription:
                logger.warning("Subscription not found", subscription_id=subscription_id)
                return []

            keywords: List[str] = []
            if subscription.sources and subscription.sources.arxiv:
                keywords.extend(subscription.sources.arxiv.keywords)
            semantic_cfg = getattr(subscription.sources, "semantic_scholar", None)
            if semantic_cfg and getattr(semantic_cfg, "keywords", None):
                keywords.extend(semantic_cfg.keywords)

            with get_session() as session:
                query = session.query(Paper)
                query = query.filter(Paper.ingested_at >= cutoff_date)

                if keywords:
                    keyword_filters = []
                    for keyword in keywords:
                        keyword_lower = keyword.lower()
                        keyword_filters.append(Paper.title.ilike(f"%{keyword_lower}%"))
                        keyword_filters.append(Paper.abstract.ilike(f"%{keyword_lower}%"))
                    query = query.filter(or_(*keyword_filters))

                source_order = case(
                    (Paper.source == "semantic_scholar", 1),
                    (Paper.source == "arxiv", 2),
                    else_=3,
                )
                papers = (
                    query.order_by(source_order, Paper.published_date.desc())
                    .limit(100)
                    .all()
                )

                # Ensure objects remain usable after session closes
                session.expunge_all()

                logger.debug("Fetched papers", count=len(papers))
                return papers

        except Exception as exc:
            logger.exception("Error fetching papers", subscription_id=subscription_id, error=str(exc))
            return []
    
    def _render_email_html(self, subscription_name: str, papers: List[Paper]) -> str:
        """Generate HTML email content with multi-source paper list."""
        try:
            logger.debug(f"Rendering HTML for {len(papers)} papers")

            grouped: Dict[str, List[Paper]] = {}
            for paper in papers:
                grouped.setdefault(paper.source or "unknown", []).append(paper)

            # Generate papers HTML grouped by source
            sections_html = ""
            section_titles = {
                "arxiv": "🔥 最新预印本 (ArXiv)",
                "semantic_scholar": "⭐ 高质量论文 (Semantic Scholar)",
                "unknown": "📚 其他来源",
            }

            for source in ["semantic_scholar", "arxiv", "unknown"]:
                if source not in grouped:
                    continue
                papers_html = "".join(
                    [self._render_paper_card(paper) for paper in grouped[source]]
                )
                sections_html += f"""
    <div class="source-section">
      <div class="source-header">{section_titles.get(source, source)}</div>
      {papers_html}
    </div>"""

            current_date = datetime.now().strftime("%Y年%m月%d日")

            html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{ font-family: 'Microsoft YaHei', Arial, sans-serif; line-height: 1.6; color: #333; background: #f5f5f5; }}
    .container {{ max-width: 800px; margin: 0 auto; background: white; }}
    .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
               color: white; padding: 30px 20px; text-align: center; }}
    .header h1 {{ margin: 0; font-size: 28px; font-weight: bold; }}
    .header p {{ margin: 10px 0 0 0; opacity: 0.9; }}
    .papers-header {{ padding: 0 20px; color: #666; font-size: 16px; margin: 20px 0 10px 0; }}
    .papers-count {{ color: #667eea; font-weight: bold; }}
    .source-section {{ margin: 20px 0; }}
    .source-header {{ padding: 0 20px; font-size: 16px; font-weight: bold; color: #333; margin-bottom: 10px; }}
    .paper {{ border: 1px solid #e0e0e0; padding: 20px; margin: 0 20px 15px 20px; 
              border-radius: 8px; background: #fafafa; }}
    .paper:hover {{ box-shadow: 0 2px 8px rgba(0,0,0,0.1); transition: box-shadow 0.3s; }}
    .paper-title {{ color: #1890ff; font-size: 18px; font-weight: bold; 
                   margin-bottom: 10px; word-wrap: break-word; }}
    .paper-meta {{ margin-bottom: 10px; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 12px; margin-right: 6px; }}
    .badge-source-arxiv {{ background: #ff4d4f; color: #fff; }}
    .badge-source-s2 {{ background: #1890ff; color: #fff; }}
    .badge-citation-high {{ background: #ff4d4f; color: #fff; }}
    .badge-citation-mid {{ background: #fa8c16; color: #fff; }}
    .badge-citation-low {{ background: #52c41a; color: #fff; }}
    .badge-citation-min {{ background: #1890ff; color: #fff; }}
    .badge-venue {{ background: #f0f0f0; color: #333; }}
    .paper-authors {{ color: #666; font-size: 14px; margin-bottom: 10px; }}
    .paper-date {{ color: #999; font-size: 13px; margin-bottom: 10px; }}
    .paper-abstract {{ color: #444; font-size: 14px; line-height: 1.6; 
                      margin-bottom: 15px; word-wrap: break-word; }}
    .paper-link {{ display: inline-block; background: #1890ff; color: white; 
                  padding: 10px 20px; text-decoration: none; border-radius: 4px; 
                  font-size: 14px; font-weight: bold; }}
    .paper-link:hover {{ background: #096dd9; }}
    .footer {{ text-align: center; color: #999; font-size: 12px; 
              padding: 20px; border-top: 1px solid #e0e0e0; margin-top: 20px; }}
    .footer p {{ margin: 5px 0; }}
    .no-papers {{ text-align: center; padding: 40px 20px; color: #999; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📬 {html.escape(subscription_name)} - 论文周报</h1>
      <p>推送日期: {current_date}</p>
    </div>

    <div class="papers-header">
      本周新增 <span class="papers-count">{len(papers)}</span> 篇论文
    </div>
    
        {sections_html}
    
    <div class="footer">
      <p>本邮件由 Real-Time Paper Reviewer 自动发送</p>
      <p>如需取消订阅，请登录网页端进行管理</p>
    </div>
  </div>
</body>
</html>"""
            
            return html_content
        
        except Exception as e:
            logger.exception(f"Error rendering HTML: {e}")
            return "<h1>邮件内容生成失败</h1>"
    
    def _render_paper_card(self, paper: Paper) -> str:
        """Generate HTML for a single paper card."""
        try:
            authors = paper.authors or []
            if isinstance(authors, str):
                authors = [authors]

            if len(authors) > 3:
                authors_display = ", ".join(authors[:3]) + ", 等"
            else:
                authors_display = ", ".join(authors) if authors else "未知"

            abstract = paper.abstract or "暂无摘要"
            abstract_preview = abstract[:300] + "..." if len(abstract) > 300 else abstract

            published_date = ""
            if paper.published_date:
                if hasattr(paper.published_date, "strftime"):
                    published_date = paper.published_date.strftime("%Y-%m-%d")
                else:
                    published_date = str(paper.published_date)

            title = html.escape(paper.title)
            authors_display = html.escape(authors_display)
            abstract_preview = html.escape(abstract_preview)
            url_raw = paper.paper_url or ""
            url = html.escape(url_raw) if url_raw else "#"
            pdf_url_raw = paper.pdf_url or ""
            pdf_url = html.escape(pdf_url_raw) if pdf_url_raw else "#"

            source_badge = self._get_source_badge(paper.source)
            citation_badge = self._get_citation_badge(paper.citation_count or 0)
            venue_badge = self._get_venue_badge(paper.venue)

            paper_card = f"""    <div class="paper">
      <div class="paper-title">{title}</div>
      <div class="paper-meta">
        {source_badge}{venue_badge}{citation_badge}
      </div>
      <div class="paper-authors">作者: {authors_display}</div>
      <div class="paper-date">发布: {published_date}</div>
      <div class="paper-abstract">{abstract_preview}</div>
      <a href="{url}" class="paper-link" target="_blank">📄 查看论文</a>
      <a href="{pdf_url}" class="paper-link" target="_blank">⬇️ 下载 PDF</a>
    </div>"""

            return paper_card

        except Exception as e:
            logger.exception("Error rendering paper card", error=str(e))
            return ""

    @staticmethod
    def _get_source_badge(source: str) -> str:
        """Return HTML badge for source."""
        normalized = (source or "").lower()
        if normalized == "arxiv":
            return '<span class="badge badge-source-arxiv">ArXiv</span>'
        if normalized == "semantic_scholar":
            return '<span class="badge badge-source-s2">Semantic Scholar</span>'
        return '<span class="badge badge-source-s2">Other</span>'

    @staticmethod
    def _get_citation_badge(citation_count: int) -> str:
        """Return HTML badge for citation count."""
        if citation_count >= 100:
            return f'<span class="badge badge-citation-high">🌟 {citation_count} 引用</span>'
        if citation_count >= 50:
            return f'<span class="badge badge-citation-mid">⭐ {citation_count} 引用</span>'
        if citation_count >= 10:
            return f'<span class="badge badge-citation-low">👍 {citation_count} 引用</span>'
        if citation_count > 0:
            return f'<span class="badge badge-citation-min">🔗 {citation_count} 引用</span>'
        return ""

    @staticmethod
    def _get_venue_badge(venue: Optional[str]) -> str:
        """Return HTML badge for venue."""
        if not venue:
            return ""
        return f'<span class="badge badge-venue">{html.escape(venue)}</span>'
    
    def _render_no_papers_email(self, subscription_name: str) -> str:
        """
        Generate HTML for "no papers" notification.
        
        Args:
            subscription_name: Name of the subscription
            
        Returns:
            HTML string for email body
        """
        current_date = datetime.now().strftime("%Y年%m月%d日")
        
        html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{ font-family: 'Microsoft YaHei', Arial, sans-serif; line-height: 1.6; color: #333; background: #f5f5f5; }}
    .container {{ max-width: 800px; margin: 0 auto; background: white; }}
    .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
               color: white; padding: 30px 20px; text-align: center; }}
    .header h1 {{ margin: 0; font-size: 28px; font-weight: bold; }}
    .header p {{ margin: 10px 0 0 0; opacity: 0.9; }}
    .content {{ padding: 40px 20px; text-align: center; }}
    .content p {{ font-size: 16px; color: #666; line-height: 1.8; }}
    .footer {{ text-align: center; color: #999; font-size: 12px; 
              padding: 20px; border-top: 1px solid #e0e0e0; margin-top: 20px; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📬 {html.escape(subscription_name)} - 论文周报</h1>
      <p>推送日期: {current_date}</p>
    </div>
    
    <div class="content">
      <p>😊 本周暂无新增论文</p>
      <p>继续关注，下周为您推送最新研究成果！</p>
    </div>
    
    <div class="footer">
      <p>本邮件由 Real-Time Paper Reviewer 自动发送</p>
      <p>如需取消订阅，请登录网页端进行管理</p>
    </div>
  </div>
</body>
</html>"""
        
        return html_content
    
    def send_deep_analysis_email(
        self,
        recipient: str,
        paper_reports: List[Dict[str, Any]]
    ) -> bool:
        """Send email with deep analysis technical reports.

        Args:
            recipient: Recipient email address.
            paper_reports: List of paper reports with format:
                [
                    {
                        "title": str,
                        "report": str,  # Markdown report
                        "analysis": dict or None,  # Full analysis result
                    }
                ]

        Returns:
            True if sent successfully, False otherwise.
        """
        try:
            logger.info(
                "Sending deep analysis email",
                recipient=recipient,
                paper_count=len(paper_reports)
            )

            # Generate email subject
            current_date = datetime.now().strftime("%Y-%m-%d")
            subject = f"📚 每日射频隐写论文深度拆解 - {current_date}"

            # Generate HTML content
            html_content = self._build_html_report(paper_reports)

            # Send email using existing method
            success = self._send_email(recipient, subject, html_content)

            if success:
                logger.success(
                    "Deep analysis email sent successfully",
                    recipient=recipient,
                    paper_count=len(paper_reports)
                )
            else:
                logger.error(
                    "Failed to send deep analysis email",
                    recipient=recipient
                )

            return success

        except Exception as e:
            logger.exception(
                "Error sending deep analysis email",
                recipient=recipient,
                error=str(e)
            )
            return False

    def _build_html_report(self, paper_reports: List[Dict[str, Any]]) -> str:
        """Convert Markdown reports to HTML with beautiful styling.

        Args:
            paper_reports: List of paper reports with format:
                [
                    {
                        "title": str,
                        "report": str,  # Markdown report
                        "analysis": dict or None,
                    }
                ]

        Returns:
            HTML string for email body.
        """
        try:
            # Import markdown2 dynamically
            try:
                import markdown2
            except ImportError:
                logger.error("markdown2 not installed. Falling back to plain text.")
                # Fallback: return plain text without markdown conversion
                return self._build_plaintext_fallback(paper_reports)

            logger.debug(f"Building HTML report for {len(paper_reports)} papers")

            # Generate HTML for each paper
            papers_html = ""
            for i, paper_report in enumerate(paper_reports, 1):
                title = html.escape(paper_report.get("title", "Untitled"))
                report_markdown = paper_report.get("report", "")
                
                # Convert Markdown to HTML
                if report_markdown:
                    report_markdown = self._normalize_markdown_for_email(report_markdown)
                    report_html = markdown2.markdown(
                        report_markdown,
                        extras=["fenced-code-blocks", "tables", "break-on-newline", "code-friendly"]
                    )
                else:
                    report_html = "<p>暂无报告内容</p>"

                # Wrap each paper in a styled card
                papers_html += f"""
    <div class="paper-card">
      <div class="paper-number">论文 #{i}</div>
      <div class="paper-title-report">{title}</div>
      <div class="report-content">
        {report_html}
      </div>
    </div>"""

            # Generate current date
            current_date = datetime.now().strftime("%Y年%m月%d日")

            # Complete HTML email template
            html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{
      font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
      line-height: 1.8;
      color: #333;
      background: #f5f7fa;
      margin: 0;
      padding: 0;
    }}
    .container {{
      max-width: 900px;
      margin: 0 auto;
      background: white;
    }}
    .header {{
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      padding: 40px 30px;
      text-align: center;
    }}
    .header h1 {{
      margin: 0;
      font-size: 32px;
      font-weight: bold;
      letter-spacing: 1px;
    }}
    .header p {{
      margin: 15px 0 0 0;
      font-size: 16px;
      opacity: 0.95;
    }}
    .intro {{
      padding: 30px;
      background: #f8f9fa;
      border-bottom: 2px solid #e9ecef;
      text-align: center;
    }}
    .intro p {{
      margin: 0;
      font-size: 16px;
      color: #495057;
      line-height: 1.6;
    }}
    .papers-count {{
      color: #667eea;
      font-weight: bold;
      font-size: 18px;
    }}
    .paper-card {{
      margin: 30px 20px;
      padding: 30px;
      border: 2px solid #e0e0e0;
      border-radius: 12px;
      background: #ffffff;
      box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
      transition: all 0.3s ease;
    }}
    .paper-card:hover {{
      box-shadow: 0 4px 20px rgba(102, 126, 234, 0.15);
      border-color: #667eea;
    }}
    .paper-number {{
      display: inline-block;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      padding: 6px 16px;
      border-radius: 20px;
      font-size: 14px;
      font-weight: bold;
      margin-bottom: 15px;
    }}
    .paper-title-report {{
      font-size: 24px;
      font-weight: bold;
      color: #1a1a1a;
      margin-bottom: 25px;
      padding-bottom: 15px;
      border-bottom: 3px solid #667eea;
      line-height: 1.4;
    }}
    .report-content {{
      color: #333;
      font-size: 15px;
      line-height: 1.8;
    }}
    .report-content h1 {{
      font-size: 22px;
      color: #667eea;
      margin-top: 30px;
      margin-bottom: 15px;
      font-weight: bold;
      border-left: 4px solid #667eea;
      padding-left: 15px;
    }}
    .report-content h2 {{
      font-size: 20px;
      color: #764ba2;
      margin-top: 25px;
      margin-bottom: 12px;
      font-weight: bold;
    }}
    .report-content h3 {{
      font-size: 18px;
      color: #495057;
      margin-top: 20px;
      margin-bottom: 10px;
      font-weight: bold;
    }}
    .report-content p {{
      margin: 12px 0;
      text-align: justify;
    }}
    .report-content ul, .report-content ol {{
      margin: 15px 0;
      padding-left: 30px;
    }}
    .report-content li {{
      margin: 8px 0;
      line-height: 1.7;
    }}
    .report-content code {{
      background: #f8f9fa;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: 'Courier New', monospace;
      font-size: 14px;
      color: #e83e8c;
    }}
    .report-content pre {{
      background: #f8f9fa;
      padding: 15px;
      border-radius: 6px;
      overflow-x: auto;
      border-left: 4px solid #667eea;
    }}
    .report-content pre code {{
      background: none;
      padding: 0;
      color: #333;
    }}
    .report-content table {{
      width: 100%;
      border-collapse: collapse;
      margin: 20px 0;
    }}
    .report-content th, .report-content td {{
      border: 1px solid #dee2e6;
      padding: 12px;
      text-align: left;
    }}
    .report-content th {{
      background: #f8f9fa;
      font-weight: bold;
      color: #495057;
    }}
    .report-content blockquote {{
      border-left: 4px solid #667eea;
      padding-left: 20px;
      margin: 20px 0;
      color: #666;
      font-style: italic;
      background: #f8f9fa;
      padding: 15px 20px;
      border-radius: 4px;
    }}
    .report-content strong {{
      color: #667eea;
      font-weight: bold;
    }}
    .footer {{
      text-align: center;
      color: #999;
      font-size: 13px;
      padding: 30px 20px;
      border-top: 1px solid #e0e0e0;
      margin-top: 40px;
      background: #f8f9fa;
    }}
    .footer p {{
      margin: 8px 0;
      line-height: 1.6;
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📚 射频隐写论文深度拆解</h1>
      <p>技术分析报告 · 由 AI 生成</p>
      <p>推送日期: {current_date}</p>
    </div>

    <div class="intro">
      <p>
        本次为您推送 <span class="papers-count">{len(paper_reports)}</span> 篇论文的深度技术拆解报告
      </p>
      <p style="margin-top: 10px; font-size: 14px; color: #6c757d;">
        每篇报告包含：载体识别、嵌入提取方法、物理层参数、算法架构、核心公式、鲁棒性分析、实验设置、创新点分析
      </p>
            <p style="margin-top: 8px; font-size: 13px; color: #6c757d;">
                说明：多数邮件客户端不支持直接渲染 LaTeX 数学公式，已自动以代码块形式展示，便于复制到 LaTeX/Markdown 工具中查看。
            </p>
    </div>

    {papers_html}

    <div class="footer">
      <p><strong>📧 本邮件由 Real-Time Paper Reviewer 自动发送</strong></p>
            <p>深度分析基于 ModelScope API，旨在帮助您快速理解论文核心内容</p>
      <p>如需取消订阅或调整推送频率，请登录网页端进行管理</p>
    </div>
  </div>
</body>
</html>"""

            return html_content

        except Exception as e:
            logger.exception("Error building HTML report", error=str(e))
            return "<h1>报告生成失败</h1><p>请联系管理员</p>"

    @staticmethod
    def _normalize_markdown_for_email(markdown_text: str) -> str:
        """Normalize markdown for better email client compatibility.

        Email clients generally do not support JS-based math rendering.
        This method converts LaTeX delimiters to readable markdown forms:
        - $$...$$ -> fenced code block with `latex`
        - $...$   -> inline code
        """
        if not markdown_text:
            return ""

        normalized = markdown_text.replace("\r\n", "\n")

        # Display math block: $$ ... $$ -> ```latex ... ```
        normalized = re.sub(
            r"\$\$(.*?)\$\$",
            lambda m: f"\n```latex\n{m.group(1).strip()}\n```\n",
            normalized,
            flags=re.DOTALL,
        )

        # Inline math: $ ... $ -> `...`
        normalized = re.sub(
            r"(?<!\$)\$([^\$\n]+?)\$(?!\$)",
            lambda m: f"`{m.group(1).strip()}`",
            normalized,
        )

        return normalized

    def _build_plaintext_fallback(self, paper_reports: List[Dict[str, Any]]) -> str:
        """Build plain text fallback when markdown2 is not available.

        Args:
            paper_reports: List of paper reports.

        Returns:
            HTML string with plain text content (no markdown conversion).
        """
        current_date = datetime.now().strftime("%Y年%m月%d日")
        
        papers_html = ""
        for i, paper_report in enumerate(paper_reports, 1):
            title = html.escape(paper_report.get("title", "Untitled"))
            report_text = html.escape(paper_report.get("report", "暂无报告内容"))
            
            # Replace newlines with <br> for basic formatting
            report_html = report_text.replace("\n", "<br>")
            
            papers_html += f"""
    <div class="paper-card">
      <div class="paper-number">论文 #{i}</div>
      <div class="paper-title-report">{title}</div>
      <div class="report-content">
        {report_html}
      </div>
    </div>"""
        
        return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body {{ font-family: 'Microsoft YaHei', Arial, sans-serif; line-height: 1.6; }}
    .paper-card {{ margin: 20px; padding: 20px; border: 1px solid #ddd; border-radius: 8px; }}
    .paper-title-report {{ font-size: 20px; font-weight: bold; margin-bottom: 15px; }}
    .report-content {{ font-size: 14px; color: #333; }}
  </style>
</head>
<body>
  <h1>📚 射频隐写论文深度拆解 - {current_date}</h1>
  {papers_html}
</body>
</html>"""

    def _send_email(self, recipient: str, subject: str, html_content: str) -> bool:
        """
        Send email via SMTP.
        
        Args:
            recipient: Recipient email address
            subject: Email subject line
            html_content: HTML content of email body
            
        Returns:
            True if sent successfully, False otherwise
        """
        try:
            logger.debug(f"Connecting to SMTP server {self.smtp_host}:{self.smtp_port}")
            
            # Create email message
            message = MIMEMultipart("alternative")
            message["Subject"] = subject
            message["From"] = self.sender_email
            message["To"] = recipient
            
            # Attach plain text part for email clients with limited HTML support
            plain_text = re.sub(r"<[^>]+>", "", html_content)
            text_part = MIMEText(plain_text, "plain", "utf-8")
            message.attach(text_part)

            # Attach HTML content
            html_part = MIMEText(html_content, "html", "utf-8")
            message.attach(html_part)
            
            # Connect to SMTP server and send
            try:
                with smtplib.SMTP_SSL(
                    self.smtp_host,
                    self.smtp_port,
                    timeout=10
                ) as server:
                    logger.debug("Connected to SMTP server via SSL")

                    # Login
                    server.login(self.sender_email, self.sender_password)
                    logger.debug(f"Authenticated as {self.sender_email}")

                    # Send email
                    server.sendmail(self.sender_email, recipient, message.as_string())
                    logger.info(f"Email sent to {recipient}")

                return True

            except (TimeoutError, smtplib.SMTPConnectError) as e:
                logger.warning(f"SMTP SSL connection failed: {e}. Trying STARTTLS on 587...")

                try:
                    with smtplib.SMTP(
                        self.smtp_host,
                        587,
                        timeout=10
                    ) as server:
                        server.ehlo()
                        server.starttls()
                        server.ehlo()

                        # Login
                        server.login(self.sender_email, self.sender_password)
                        logger.debug(f"Authenticated as {self.sender_email} via STARTTLS")

                        # Send email
                        server.sendmail(self.sender_email, recipient, message.as_string())
                        logger.info(f"Email sent to {recipient} via STARTTLS")

                    return True
                except smtplib.SMTPAuthenticationError as auth_err:
                    logger.error(f"SMTP authentication failed (STARTTLS): {auth_err}")
                    return False
                except smtplib.SMTPException as smtp_err:
                    logger.error(f"SMTP STARTTLS error: {smtp_err}")
                    return False
                except TimeoutError as timeout_err:
                    logger.error(f"SMTP STARTTLS connection timeout: {timeout_err}")
                    return False

            except smtplib.SMTPAuthenticationError as e:
                logger.error(f"SMTP authentication failed: {e}")
                return False

            except smtplib.SMTPException as e:
                logger.error(f"SMTP error: {e}")
                return False
        
        except Exception as e:
            logger.exception(f"Error sending email to {recipient}: {e}")
            return False


# Singleton instance factory
_email_service: Optional[EmailService] = None


def get_email_service(config: Union[str, "AppConfig", None] = None, 
                     smtp_host: str = "smtp.gmail.com", 
                     smtp_port: int = 465,
                     sender_email: str = "",
                     sender_password: str = "") -> EmailService:
    """
    Get or create global email service instance.
    
    Can be called with either:
    - AppConfig object: config=app_config_object
    - Individual parameters: smtp_host="...", smtp_port=465, sender_email="...", sender_password="..."
    
    Args:
        config: AppConfig object or "default" to use default config loader
        smtp_host: SMTP server hostname
        smtp_port: SMTP server port
        sender_email: Sender email address
        sender_password: Sender email password
        
    Returns:
        EmailService instance
    """
    global _email_service
    
    if _email_service is None:
        # If config object provided, extract email settings
        if config is not None and config != "default":
            try:
                email_config = config.email
                _email_service = EmailService(
                    email_config.smtp_host,
                    email_config.smtp_port,
                    email_config.sender_email,
                    email_config.sender_password
                )
            except AttributeError:
                # If config doesn't have email settings, use provided parameters
                _email_service = EmailService(smtp_host, smtp_port, sender_email, sender_password)
        elif config == "default":
            # Load from global CONFIG
            from src.config.loader import CONFIG
            _email_service = EmailService(
                CONFIG.email.smtp_host,
                CONFIG.email.smtp_port,
                CONFIG.email.sender_email,
                CONFIG.email.sender_password
            )
        else:
            _email_service = EmailService(smtp_host, smtp_port, sender_email, sender_password)
    
    return _email_service


def init_email_service(config: Union[str, "AppConfig", None] = None,
                      smtp_host: str = "smtp.gmail.com", 
                      smtp_port: int = 465,
                      sender_email: str = "",
                      sender_password: str = "") -> EmailService:
    """
    Initialize email service with configuration.
    
    Can be called with either:
    - AppConfig object: config=app_config_object
    - Individual parameters: smtp_host="...", smtp_port=465, sender_email="...", sender_password="..."
    - "default" to use global CONFIG from loader
    
    Args:
        config: AppConfig object, "default", or None
        smtp_host: SMTP server hostname
        smtp_port: SMTP server port
        sender_email: Sender email address
        sender_password: Sender email password
        
    Returns:
        EmailService instance
    """
    global _email_service
    
    # If config object provided, extract email settings
    if config is not None and config != "default":
        try:
            email_config = config.email
            _email_service = EmailService(
                email_config.smtp_host,
                email_config.smtp_port,
                email_config.sender_email,
                email_config.sender_password
            )
        except AttributeError:
            # If config doesn't have email settings, use provided parameters
            _email_service = EmailService(smtp_host, smtp_port, sender_email, sender_password)
    elif config == "default":
        # Load from global CONFIG
        from src.config.loader import CONFIG
        _email_service = EmailService(
            CONFIG.email.smtp_host,
            CONFIG.email.smtp_port,
            CONFIG.email.sender_email,
            CONFIG.email.sender_password
        )
    else:
        _email_service = EmailService(smtp_host, smtp_port, sender_email, sender_password)
    
    return _email_service
