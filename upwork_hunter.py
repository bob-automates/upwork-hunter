#!/usr/bin/env python3
"""
Upwork Hunter - Find new freelance projects matching your keywords

Scrapes Upwork search results and sends notifications when new projects appear.
Perfect for freelancers who want to be first to apply to relevant jobs.

Usage:
    python upwork_hunter.py --keywords "python automation" --email your@email.com
    python upwork_hunter.py --config config.json --continuous
"""

import argparse
import json
import time
import logging
from datetime import datetime, timedelta
from pathlib import Path
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
from bs4 import BeautifulSoup
import sqlite3
from urllib.parse import urlencode, quote_plus

class UpworkHunter:
    def __init__(self, config_file=None):
        self.config = self.load_config(config_file)
        self.db_path = Path("upwork_jobs.db")
        self.init_database()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })

    def load_config(self, config_file):
        """Load configuration from file or use defaults"""
        if config_file and Path(config_file).exists():
            with open(config_file) as f:
                return json.load(f)
        
        # Default config
        return {
            "keywords": ["python", "automation", "scraping", "api integration"],
            "email": {
                "enabled": False,
                "smtp_host": "smtp.gmail.com",
                "smtp_port": 587,
                "username": "",
                "password": "",
                "from_email": "",
                "to_email": ""
            },
            "webhook": {
                "enabled": False,
                "url": ""
            },
            "filters": {
                "min_budget": 100,
                "max_hours_ago": 24,
                "exclude_words": ["wordpress", "content writing", "data entry"]
            },
            "check_interval": 300  # seconds
        }

    def init_database(self):
        """Initialize SQLite database for tracking seen jobs"""
        conn = sqlite3.connect(self.db_path)
        conn.execute('''
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                title TEXT,
                budget TEXT,
                description TEXT,
                url TEXT,
                posted_time TEXT,
                first_seen TEXT,
                keywords_matched TEXT
            )
        ''')
        conn.commit()
        conn.close()

    def search_upwork(self, keywords):
        """Search Upwork for projects matching keywords"""
        search_terms = " ".join(keywords) if isinstance(keywords, list) else keywords
        
        # Upwork search URL (public RSS feed approach - more reliable)
        base_url = "https://www.upwork.com/ab/feed/topics/rss"
        params = {
            'securityToken': 'undefined',
            'userUid': 'undefined',
            'orgUid': 'undefined',
            'q': search_terms,
            'sort': 'recency'
        }
        
        try:
            url = f"{base_url}?{urlencode(params)}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'xml')
            jobs = []
            
            for item in soup.find_all('item'):
                job = self.parse_job_item(item, keywords)
                if job and self.passes_filters(job):
                    jobs.append(job)
                    
            return jobs
            
        except requests.RequestException as e:
            logging.error(f"Error fetching from Upwork: {e}")
            return []

    def parse_job_item(self, item, search_keywords):
        """Parse a job item from RSS feed"""
        try:
            title = item.title.text if item.title else "No title"
            description = item.description.text if item.description else ""
            link = item.link.text if item.link else ""
            pub_date = item.pubDate.text if item.pubDate else ""
            
            # Extract budget info from description if available
            budget = self.extract_budget(description)
            
            # Calculate relevance score
            relevance = self.calculate_relevance(title + " " + description, search_keywords)
            
            return {
                'id': link.split('/')[-1] if link else str(hash(title + description)),
                'title': title,
                'description': description[:500] + "..." if len(description) > 500 else description,
                'url': link,
                'posted_time': pub_date,
                'budget': budget,
                'relevance_score': relevance,
                'keywords_matched': search_keywords
            }
        except Exception as e:
            logging.error(f"Error parsing job item: {e}")
            return None

    def extract_budget(self, description):
        """Extract budget information from job description"""
        import re
        
        # Look for common budget patterns
        patterns = [
            r'\$(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # $1,000 or $1,000.00
            r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?) USD',  # 1000 USD
            r'Budget: \$?(\d+)',  # Budget: $500
            r'(\d+)-(\d+) USD'    # 100-500 USD
        ]
        
        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE)
            if match:
                return match.group(0)
        
        return "Not specified"

    def calculate_relevance(self, text, keywords):
        """Calculate how relevant a job is based on keyword matches"""
        text_lower = text.lower()
        score = 0
        
        for keyword in keywords:
            keyword_lower = keyword.lower()
            # Exact match gets higher score
            if keyword_lower in text_lower:
                score += text_lower.count(keyword_lower) * 2
            
            # Word boundary matches
            import re
            if re.search(r'\b' + re.escape(keyword_lower) + r'\b', text_lower):
                score += 3
                
        return score

    def passes_filters(self, job):
        """Check if job passes the configured filters"""
        filters = self.config.get('filters', {})
        
        # Check exclude words
        exclude_words = filters.get('exclude_words', [])
        job_text = (job['title'] + " " + job['description']).lower()
        
        for word in exclude_words:
            if word.lower() in job_text:
                return False
        
        # Minimum relevance score
        if job.get('relevance_score', 0) < 2:
            return False
            
        return True

    def is_new_job(self, job_id):
        """Check if we've seen this job before"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute('SELECT id FROM jobs WHERE id = ?', (job_id,))
        exists = cursor.fetchone() is not None
        conn.close()
        return not exists

    def save_job(self, job):
        """Save job to database"""
        conn = sqlite3.connect(self.db_path)
        conn.execute('''
            INSERT OR REPLACE INTO jobs 
            (id, title, budget, description, url, posted_time, first_seen, keywords_matched)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            job['id'],
            job['title'],
            job['budget'],
            job['description'],
            job['url'],
            job['posted_time'],
            datetime.now().isoformat(),
            json.dumps(job['keywords_matched'])
        ))
        conn.commit()
        conn.close()

    def send_notification(self, jobs):
        """Send notification about new jobs"""
        if not jobs:
            return
            
        if self.config['email']['enabled']:
            self.send_email_notification(jobs)
            
        if self.config['webhook']['enabled']:
            self.send_webhook_notification(jobs)

    def send_email_notification(self, jobs):
        """Send email notification"""
        email_config = self.config['email']
        
        try:
            msg = MIMEMultipart()
            msg['From'] = email_config['from_email']
            msg['To'] = email_config['to_email']
            msg['Subject'] = f"🎯 {len(jobs)} New Upwork Jobs Found!"
            
            # Create email body
            body = f"Found {len(jobs)} new jobs matching your keywords:\\n\\n"
            
            for job in jobs:
                body += f"📌 **{job['title']}**\\n"
                body += f"💰 Budget: {job['budget']}\\n"
                body += f"🔗 {job['url']}\\n"
                body += f"📝 {job['description'][:200]}...\\n"
                body += f"⭐ Relevance: {job['relevance_score']}/10\\n\\n"
                body += "-" * 50 + "\\n\\n"
            
            body += "Happy hunting! 🤙\\n\\nSent by Upwork Hunter"
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Send email
            server = smtplib.SMTP(email_config['smtp_host'], email_config['smtp_port'])
            server.starttls()
            server.login(email_config['username'], email_config['password'])
            server.send_message(msg)
            server.quit()
            
            print(f"✅ Email sent: {len(jobs)} jobs")
            
        except Exception as e:
            logging.error(f"Failed to send email: {e}")

    def send_webhook_notification(self, jobs):
        """Send webhook notification (Slack, Discord, etc.)"""
        webhook_url = self.config['webhook']['url']
        
        try:
            payload = {
                "text": f"🎯 Found {len(jobs)} new Upwork jobs!",
                "attachments": []
            }
            
            for job in jobs[:5]:  # Limit to 5 jobs to avoid message length limits
                attachment = {
                    "color": "good",
                    "title": job['title'],
                    "title_link": job['url'],
                    "fields": [
                        {"title": "Budget", "value": job['budget'], "short": True},
                        {"title": "Relevance", "value": f"{job['relevance_score']}/10", "short": True},
                        {"title": "Description", "value": job['description'][:200] + "...", "short": False}
                    ]
                }
                payload["attachments"].append(attachment)
            
            response = requests.post(webhook_url, json=payload)
            response.raise_for_status()
            
            print(f"✅ Webhook sent: {len(jobs)} jobs")
            
        except Exception as e:
            logging.error(f"Failed to send webhook: {e}")

    def hunt(self, continuous=False):
        """Main hunting loop"""
        print("🏹 Starting Upwork Hunter...")
        print(f"Keywords: {', '.join(self.config['keywords'])}")
        
        iteration = 0
        
        while True:
            iteration += 1
            print(f"\\n🔍 Hunt #{iteration} - {datetime.now().strftime('%H:%M:%S')}")
            
            try:
                # Search for jobs
                all_jobs = []
                for keyword_set in [self.config['keywords']]:
                    jobs = self.search_upwork(keyword_set)
                    all_jobs.extend(jobs)
                
                # Filter for new jobs only
                new_jobs = []
                for job in all_jobs:
                    if self.is_new_job(job['id']):
                        new_jobs.append(job)
                        self.save_job(job)
                
                print(f"Found {len(all_jobs)} total jobs, {len(new_jobs)} new")
                
                # Send notifications for new jobs
                if new_jobs:
                    print(f"🎯 NEW JOBS FOUND:")
                    for job in new_jobs:
                        print(f"  • {job['title']} - {job['budget']} (Score: {job['relevance_score']})")
                    
                    self.send_notification(new_jobs)
                else:
                    print("   No new jobs this round")
                
            except Exception as e:
                logging.error(f"Error in hunt iteration: {e}")
                print(f"❌ Error: {e}")
            
            if not continuous:
                break
                
            # Wait before next check
            sleep_time = self.config.get('check_interval', 300)
            print(f"💤 Sleeping for {sleep_time} seconds...")
            time.sleep(sleep_time)

def main():
    parser = argparse.ArgumentParser(description='Hunt for Upwork projects')
    parser.add_argument('--keywords', nargs='+', help='Keywords to search for')
    parser.add_argument('--config', help='Configuration file path')
    parser.add_argument('--continuous', action='store_true', help='Run continuously')
    parser.add_argument('--email', help='Email address for notifications')
    parser.add_argument('--setup', action='store_true', help='Setup configuration')
    
    args = parser.parse_args()
    
    # Setup mode
    if args.setup:
        print("🛠️ Setting up Upwork Hunter...")
        config = {
            "keywords": input("Keywords (comma-separated): ").split(','),
            "email": {
                "enabled": True,
                "smtp_host": "smtp.gmail.com",
                "smtp_port": 587,
                "username": input("Gmail username: "),
                "password": input("Gmail app password: "),
                "from_email": input("From email: "),
                "to_email": input("To email: ")
            },
            "check_interval": int(input("Check interval (seconds, default 300): ") or 300)
        }
        
        with open('upwork_config.json', 'w') as f:
            json.dump(config, f, indent=2)
        
        print("✅ Configuration saved to upwork_config.json")
        return
    
    # Initialize hunter
    hunter = UpworkHunter(args.config)
    
    # Override config with command line args
    if args.keywords:
        hunter.config['keywords'] = args.keywords
    
    if args.email:
        hunter.config['email']['enabled'] = True
        hunter.config['email']['to_email'] = args.email
    
    # Start hunting
    hunter.hunt(continuous=args.continuous)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()