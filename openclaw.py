#!/usr/bin/env python3
"""
OpenCLAW - A lightweight web scraping and content extraction tool
"""

import argparse
import json
import re
import sys
from urllib.parse import urlparse, urljoin
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import ssl

try:
    import requests
    from bs4 import BeautifulSoup, Tag
except ImportError:
    print("Error: Required packages not installed.")
    print("Please install: pip install requests beautifulsoup4")
    sys.exit(1)


@dataclass
class ExtractedContent:
    """Data class for extracted content"""
    url: str
    title: str
    text: str
    links: List[str]
    images: List[str]
    metadata: Dict[str, str]


class OpenCLAW:
    """Main OpenCLAW scraper class"""
    
    def __init__(self, 
                 user_agent: str = "OpenCLAW/1.0",
                 timeout: int = 30,
                 follow_redirects: bool = True,
                 verify_ssl: bool = True):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        })
        self.timeout = timeout
        self.follow_redirects = follow_redirects
        self.verify_ssl = verify_ssl
        
        if not verify_ssl:
            self.session.verify = False
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    def fetch(self, url: str) -> Optional[requests.Response]:
        """Fetch a URL and return the response"""
        try:
            response = self.session.get(
                url,
                timeout=self.timeout,
                allow_redirects=self.follow_redirects
            )
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"Error fetching {url}: {e}", file=sys.stderr)
            return None
    
    def extract(self, html: str, base_url: str = "") -> ExtractedContent:
        """Extract content from HTML"""
        soup = BeautifulSoup(html, 'html.parser')
        
        # Extract title
        title_tag = soup.find('title')
        title = title_tag.get_text(strip=True) if title_tag else ""
        
        # Extract main text (remove scripts and styles)
        for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
            tag.decompose()
        
        text = soup.get_text(separator='\n', strip=True)
        
        # Extract links
        links = []
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            absolute_url = urljoin(base_url, href)
            if absolute_url not in links:
                links.append(absolute_url)
        
        # Extract images
        images = []
        for img in soup.find_all('img', src=True):
            src = img['src'].strip()
            absolute_url = urljoin(base_url, src)
            if absolute_url not in images:
                images.append(absolute_url)
        
        # Extract metadata
        metadata = {}
        for meta in soup.find_all('meta'):
            name = meta.get('name') or meta.get('property') or meta.get('http-equiv')
            content = meta.get('content')
            if name and content:
                metadata[name] = content
        
        return ExtractedContent(
            url=base_url,
            title=title,
            text=text,
            links=links,
            images=images,
            metadata=metadata
        )
    
    def scrape(self, url: str) -> Optional[ExtractedContent]:
        """Fetch and extract content from a URL"""
        response = self.fetch(url)
        if not response:
            return None
        
        return self.extract(response.text, url)
    
    def crawl(self, 
              start_url: str,
              max_pages: int = 10,
              same_domain: bool = True,
              output_format: str = 'json') -> List[ExtractedContent]:
        """Crawl multiple pages starting from a URL"""
        visited = set()
        to_visit = [start_url]
        results = []
        
        start_domain = urlparse(start_url).netloc
        
        while to_visit and len(results) < max_pages:
            current_url = to_visit.pop(0)
            
            if current_url in visited:
                continue
            
            visited.add(current_url)
            
            # Check domain restriction
            if same_domain:
                current_domain = urlparse(current_url).netloc
                if current_domain != start_domain:
                    continue
            
            print(f"Crawling: {current_url}", file=sys.stderr)
            content = self.scrape(current_url)
            
            if content:
                results.append(content)
                
                # Add new links to visit queue
                for link in content.links:
                    if link not in visited and link not in to_visit:
                        to_visit.append(link)
        
        return results


def select_content_type(content: ExtractedContent, content_type: str) -> Any:
    """Select specific content type to output"""
    if content_type == 'full':
        return asdict(content)
    elif content_type == 'title':
        return {'title': content.title}
    elif content_type == 'text':
        return {'text': content.text}
    elif content_type == 'links':
        return {'links': content.links}
    elif content_type == 'images':
        return {'images': content.images}
    elif content_type == 'metadata':
        return {'metadata': content.metadata}
    else:
        return asdict(content)


def main():
    parser = argparse.ArgumentParser(
        description='OpenCLAW - Web scraping and content extraction tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s https://example.com
  %(prog)s https://example.com --content-type text
  %(prog)s https://example.com --crawl --max-pages 20
  %(prog)s https://example.com -o output.json
  %(prog)s https://example.com --user-agent "CustomBot/1.0"
        """
    )
    
    parser.add_argument('url', help='URL to scrape')
    parser.add_argument('--crawl', action='store_true',
                        help='Enable crawling mode (follow links)')
    parser.add_argument('--max-pages', type=int, default=10,
                        help='Maximum pages to crawl (default: 10)')
    parser.add_argument('--same-domain', action='store_true', default=True,
                        help='Only crawl pages within the same domain (default: True)')
    parser.add_argument('--all-domains', action='store_false', dest='same_domain',
                        help='Crawl pages across all domains')
    parser.add_argument('--content-type', choices=['full', 'title', 'text', 'links', 'images', 'metadata'],
                        default='full', help='Type of content to extract (default: full)')
    parser.add_argument('-o', '--output', help='Output file (default: stdout)')
    parser.add_argument('--format', choices=['json', 'text'], default='json',
                        help='Output format (default: json)')
    parser.add_argument('--user-agent', default="OpenCLAW/1.0",
                        help='User agent string (default: OpenCLAW/1.0)')
    parser.add_argument('--timeout', type=int, default=30,
                        help='Request timeout in seconds (default: 30)')
    parser.add_argument('--no-redirect', action='store_true',
                        help='Do not follow redirects')
    parser.add_argument('--no-verify-ssl', action='store_true',
                        help='Disable SSL certificate verification')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Enable verbose output')
    
    args = parser.parse_args()
    
    # Create scraper instance
    scraper = OpenCLAW(
        user_agent=args.user_agent,
        timeout=args.timeout,
        follow_redirects=not args.no_redirect,
        verify_ssl=not args.no_verify_ssl
    )
    
    try:
        if args.crawl:
            results = scraper.crawl(
                args.url,
                max_pages=args.max_pages,
                same_domain=args.same_domain
            )
            
            if args.format == 'json':
                output_data = [select_content_type(r, args.content_type) for r in results]
            else:
                output_lines = []
                for r in results:
                    selected = select_content_type(r, args.content_type)
                    if isinstance(selected, dict):
                        for key, value in selected.items():
                            if isinstance(value, list):
                                output_lines.extend(str(v) for v in value)
                            else:
                                output_lines.append(str(value))
                    else:
                        output_lines.append(str(selected))
                output_data = '\n'.join(output_lines)
        else:
            result = scraper.scrape(args.url)
            if not result:
                print("Failed to scrape the URL", file=sys.stderr)
                sys.exit(1)
            
            if args.format == 'json':
                output_data = select_content_type(result, args.content_type)
            else:
                selected = select_content_type(result, args.content_type)
                if isinstance(selected, dict):
                    output_parts = []
                    for key, value in selected.items():
                        if isinstance(value, list):
                            output_parts.extend(str(v) for v in value)
                        else:
                            output_parts.append(str(value))
                    output_data = '\n'.join(output_parts)
                else:
                    output_data = str(selected)
        
        # Output results
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                if args.format == 'json':
                    json.dump(output_data, f, indent=2, ensure_ascii=False)
                else:
                    f.write(output_data)
            if args.verbose:
                print(f"Results saved to {args.output}", file=sys.stderr)
        else:
            if args.format == 'json':
                print(json.dumps(output_data, indent=2, ensure_ascii=False))
            else:
                print(output_data)
    
    except KeyboardInterrupt:
        print("\nInterrupted by user", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
