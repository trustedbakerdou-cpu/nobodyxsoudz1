#!/usr/bin/env python
# -*- coding: utf-8 -*-

import zipfile
import os
import re
from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Common webmail domains for auto-detection
COMMON_WEBMAIL_DOMAINS = {
    'gmail.com', 'yahoo.com', 'yahoo.co.uk', 'yahoo.fr', 'yahoo.de', 'yahoo.co.jp',
    'hotmail.com', 'hotmail.co.uk', 'hotmail.fr', 'hotmail.de', 'outlook.com',
    'live.com', 'msn.com', 'aol.com', 'mail.com', 'gmx.com', 'gmx.net',
    'web.de', 'gmx.de', 't-online.de', 'freenet.de', 'arcor.de', '1und1.de',
    'mail.ru', 'yandex.ru', 'rambler.ru', 'bk.ru', 'list.ru', 'inbox.ru',
    'orange.fr', 'sfr.fr', 'free.fr', 'laposte.net', 'bbox.fr',
    'libero.it', 'tin.it', 'alice.it', 'virgilio.it', 'tiscali.it',
    'terra.es', 'telefonica.net', 'yahoo.es', 'hotmail.es',
    'uol.com.br', 'bol.com.br', 'ig.com.br', 'terra.com.br', 'globo.com',
    'qq.com', '163.com', '126.com', 'sina.com', 'sohu.com',
    'naver.com', 'daum.net', 'hanmail.net', 'nate.com',
    'bigpond.com', 'optusnet.com.au', 'iinet.net.au', 'tpg.com.au',
    'btinternet.com', 'virginmedia.com', 'sky.com', 'talktalk.net',
    'cox.net', 'comcast.net', 'verizon.net', 'att.net', 'charter.net',
    'rogers.com', 'bell.net', 'shaw.ca', 'telus.net',
    'ziggo.nl', 'kpnmail.nl', 'xs4all.nl', 'planet.nl',
    'icloud.com', 'me.com', 'mac.com', 'protonmail.com', 'yandex.com'
}

# Cache for domain extraction
domain_cache = {}
domain_cache_lock = threading.Lock()


def extract_domain_from_email(email: str) -> Optional[str]:
    """Extract domain from email address"""
    if '@' not in email:
        return None
    
    # Handle email:pass format
    if ':' in email:
        email_part = email.split(':', 1)[0].strip()
        if '@' in email_part:
            domain = email_part.split('@')[1].strip().lower()
            return domain
        return None
    
    # Handle plain email
    domain = email.split('@')[1].strip().lower()
    
    # Remove port if present
    if ':' in domain:
        domain = domain.split(':')[0]
    
    return domain


def extract_line_email(line: str) -> Optional[str]:
    """Extract email from line (supports both plain email and email:pass format)"""
    line = line.strip()
    if not line:
        return None
    
    # Check if it's email:pass format
    if ':' in line:
        potential_email = line.split(':')[0].strip()
        if '@' in potential_email:
            return potential_email
    
    # Check if it's just an email
    elif '@' in line:
        return line
    
    return None


def get_domain_from_line(line: str) -> Optional[str]:
    """Get domain from a line (supports email or email:pass)"""
    email = extract_line_email(line)
    if email:
        return extract_domain_from_email(email)
    return None


def sort_by_target_domain(emails: List[str], target_domain: str) -> List[str]:
    """Filter emails by specific domain or keyword"""
    target_domain = target_domain.lower().strip()
    
    # Remove @ if present at start
    if target_domain.startswith('@'):
        target_domain = target_domain[1:]
    
    filtered_results = []
    
    for line in emails:
        line_lower = line.lower()
        
        # Check if the line contains the target domain
        # This works for exact domain matches and partial matches like .rr.com
        if target_domain in line_lower:
            filtered_results.append(line)
        else:
            # Also check extracted domain for exact match
            domain = get_domain_from_line(line)
            if domain and domain == target_domain:
                filtered_results.append(line)
            elif domain and target_domain in domain:
                filtered_results.append(line)
    
    return filtered_results


def extract_all_domains(emails: List[str]) -> Dict[str, List[str]]:
    """Extract all unique domains from email list and group lines by domain"""
    domain_dict = defaultdict(list)
    
    for line in emails:
        line = line.strip()
        if not line:
            continue
        
        domain = get_domain_from_line(line)
        
        if domain:
            domain_dict[domain].append(line)
        else:
            # If no domain found, put in unknown
            domain_dict['unknown_domain'].append(line)
    
    return dict(domain_dict)


def process_webmail_sort(emails: List[str], sort_type: str = 'all', target_domain: str = None, progress_callback=None) -> Tuple[Optional[List[str]], Dict[str, List[str]]]:
    """Process webmail sorting - either filter by domain or extract all domains"""
    
    total = len(emails)
    
    if progress_callback:
        progress_callback(0, total)
    
    if sort_type == 'target' and target_domain:
        # Filter by target domain
        if progress_callback:
            progress_callback(total, total)
        result = sort_by_target_domain(emails, target_domain)
        return result, {}
    else:
        # Extract all domains
        if progress_callback:
            progress_callback(total, total)
        domain_dict = extract_all_domains(emails)
        return None, domain_dict


def create_domain_zip_file(domain_dict: Dict[str, List[str]], unknown_emails: List[str] = None, base_name: str = "domains") -> str:
    """Create a zip file with emails sorted by domain"""
    
    zip_path = f"{base_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Create file for each domain
        for domain, lines in domain_dict.items():
            if lines and domain != 'unknown_domain':
                # Clean domain name for filename (replace dots with underscores)
                safe_domain = domain.replace('.', '_')
                file_name = f"{safe_domain}.txt"
                with open(file_name, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(lines))
                zipf.write(file_name)
                os.remove(file_name)
        
        # Add unknown domain emails if any
        if 'unknown_domain' in domain_dict and domain_dict['unknown_domain']:
            unknown_file = "unknown_domains.txt"
            with open(unknown_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(domain_dict['unknown_domain']))
            zipf.write(unknown_file)
            os.remove(unknown_file)
        
        # Create a summary file
        summary_file = "summary.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("DOMAIN EXTRACTION SUMMARY\n")
            f.write("=" * 60 + "\n\n")
            total = sum(len(lines) for lines in domain_dict.values())
            f.write(f"Total emails/combos processed: {total:,}\n")
            f.write(f"Unique domains found: {len([d for d in domain_dict if d != 'unknown_domain']):,}\n\n")
            f.write("-" * 60 + "\n")
            f.write("DOMAIN BREAKDOWN (by count)\n")
            f.write("-" * 60 + "\n\n")
            
            for domain, lines in sorted(domain_dict.items(), key=lambda x: len(x[1]), reverse=True):
                if domain != 'unknown_domain':
                    percentage = (len(lines) / total * 100) if total > 0 else 0
                    f.write(f"{domain}: {len(lines):,} ({percentage:.1f}%)\n")
            
            if 'unknown_domain' in domain_dict:
                percentage = (len(domain_dict['unknown_domain']) / total * 100) if total > 0 else 0
                f.write(f"\nUnknown/Invalid: {len(domain_dict['unknown_domain']):,} ({percentage:.1f}%)\n")
        zipf.write(summary_file)
        os.remove(summary_file)
    
    return zip_path


def create_target_domain_file(filtered_lines: List[str], target_domain: str) -> str:
    """Create a single text file for target domain results"""
    safe_domain = target_domain.replace('.', '_').replace('@', '')
    output_file = f"{safe_domain}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(filtered_lines))
    
    return output_file


def process_file_for_webmail_sort(file_content: str, sort_type: str = 'all', target_domain: str = None, progress_callback=None) -> Tuple[Optional[str], Optional[str], Dict[str, List[str]]]:
    """
    Process a file content for webmail sorting
    Returns: (output_file_path, zip_path, domain_dict)
    """
    lines = file_content.splitlines()
    valid_lines = [line.strip() for line in lines if line.strip()]
    
    if sort_type == 'target' and target_domain:
        # Filter by target domain
        result = sort_by_target_domain(valid_lines, target_domain)
        
        if result:
            output_file = create_target_domain_file(result, target_domain)
            return output_file, None, {}
        else:
            return None, None, {}
    else:
        # Extract all domains
        domain_dict = extract_all_domains(valid_lines)
        
        if domain_dict:
            zip_path = create_domain_zip_file(domain_dict)
            return None, zip_path, domain_dict
        else:
            return None, None, {}


def get_domain_statistics(domain_dict: Dict[str, List[str]]) -> Dict:
    """Get statistics about domains"""
    stats = {
        'total_domains': len([d for d in domain_dict if d != 'unknown_domain']),
        'total_entries': sum(len(lines) for lines in domain_dict.values()),
        'top_domains': [],
        'domain_types': {'webmail': 0, 'business': 0, 'unknown': 0}
    }
    
    # Get top 10 domains by count
    sorted_domains = sorted(domain_dict.items(), key=lambda x: len(x[1]), reverse=True)
    for domain, lines in sorted_domains[:10]:
        if domain != 'unknown_domain':
            stats['top_domains'].append({'domain': domain, 'count': len(lines)})
    
    # Categorize domains
    for domain in domain_dict:
        if domain == 'unknown_domain':
            stats['domain_types']['unknown'] += len(domain_dict[domain])
        elif domain in COMMON_WEBMAIL_DOMAINS:
            stats['domain_types']['webmail'] += len(domain_dict[domain])
        else:
            stats['domain_types']['business'] += len(domain_dict[domain])
    
    return stats


def search_by_keyword(emails: List[str], keyword: str) -> List[str]:
    """Search emails containing a specific keyword (supports partial matches like .rr.com)"""
    keyword = keyword.lower().strip()
    results = []
    
    for line in emails:
        line_lower = line.lower()
        if keyword in line_lower:
            results.append(line)
    
    return results


def extract_domains_with_pattern(emails: List[str], pattern: str) -> Dict[str, List[str]]:
    """Extract domains matching a pattern (e.g., all .us domains, all .rr.com domains)"""
    pattern = pattern.lower().strip()
    result_dict = defaultdict(list)
    
    for line in emails:
        domain = get_domain_from_line(line)
        if domain:
            if pattern in domain or domain.endswith(pattern) or pattern in domain.split('.'):
                result_dict[domain].append(line)
    
    return dict(result_dict)


# Clear cache function
def clear_domain_cache():
    """Clear the domain extraction cache"""
    global domain_cache
    with domain_cache_lock:
        domain_cache.clear()


# Get cache stats
def get_cache_stats() -> Dict:
    """Get domain cache statistics"""
    with domain_cache_lock:
        return {
            'cached_domains': len(domain_cache),
        }