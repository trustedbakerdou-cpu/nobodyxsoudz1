#!/usr/bin/env python
# -*- coding: utf-8 -*-

import zipfile
import os
import re
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import whois
import dns.resolver
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Complete Country Database
COUNTRY_TLDS = {
    'au': 'Australia', 'us': 'USA', 'uk': 'UK', 'gb': 'UK',
    'de': 'Germany', 'fr': 'France', 'it': 'Italy', 'es': 'Spain',
    'jp': 'Japan', 'cn': 'China', 'in': 'India', 'br': 'Brazil',
    'ru': 'Russia', 'ca': 'Canada', 'mx': 'Mexico', 'kr': 'South Korea',
    'nl': 'Netherlands', 'se': 'Sweden', 'no': 'Norway', 'dk': 'Denmark',
    'fi': 'Finland', 'ch': 'Switzerland', 'at': 'Austria', 'be': 'Belgium',
    'ie': 'Ireland', 'pl': 'Poland', 'cz': 'Czech Republic', 'hu': 'Hungary',
    'pt': 'Portugal', 'gr': 'Greece', 'tr': 'Turkey', 'ua': 'Ukraine',
    'ro': 'Romania', 'bg': 'Bulgaria', 'hr': 'Croatia', 'sk': 'Slovakia',
    'si': 'Slovenia', 'lt': 'Lithuania', 'lv': 'Latvia', 'ee': 'Estonia',
    'is': 'Iceland', 'lu': 'Luxembourg', 'mt': 'Malta', 'cy': 'Cyprus',
    'sg': 'Singapore', 'my': 'Malaysia', 'id': 'Indonesia', 'ph': 'Philippines',
    'vn': 'Vietnam', 'th': 'Thailand', 'hk': 'Hong Kong', 'tw': 'Taiwan',
    'pk': 'Pakistan', 'bd': 'Bangladesh', 'lk': 'Sri Lanka', 'np': 'Nepal',
    'ae': 'UAE', 'sa': 'Saudi Arabia', 'il': 'Israel', 'qa': 'Qatar',
    'kw': 'Kuwait', 'om': 'Oman', 'bh': 'Bahrain', 'jo': 'Jordan',
    'eg': 'Egypt', 'ma': 'Morocco', 'za': 'South Africa', 'ng': 'Nigeria',
    'nz': 'New Zealand', 'ar': 'Argentina', 'cl': 'Chile', 'co': 'Colombia',
    'pe': 'Peru', 've': 'Venezuela', 'uy': 'Uruguay', 'py': 'Paraguay',
    'bo': 'Bolivia', 'ec': 'Ecuador', 'cr': 'Costa Rica', 'pa': 'Panama',
    # Europe additions
    'al': 'Albania', 'ad': 'Andorra', 'am': 'Armenia', 'at': 'Austria', 'az': 'Azerbaijan',
    'by': 'Belarus', 'ba': 'Bosnia', 'bg': 'Bulgaria', 'hr': 'Croatia', 'cy': 'Cyprus',
    'cz': 'Czech Republic', 'dk': 'Denmark', 'ee': 'Estonia', 'fi': 'Finland', 'ge': 'Georgia',
    'gr': 'Greece', 'hu': 'Hungary', 'is': 'Iceland', 'ie': 'Ireland', 'lv': 'Latvia',
    'li': 'Liechtenstein', 'lt': 'Lithuania', 'lu': 'Luxembourg', 'mt': 'Malta', 'md': 'Moldova',
    'mc': 'Monaco', 'me': 'Montenegro', 'mk': 'North Macedonia', 'no': 'Norway', 'pl': 'Poland',
    'pt': 'Portugal', 'ro': 'Romania', 'sm': 'San Marino', 'rs': 'Serbia', 'sk': 'Slovakia',
    'si': 'Slovenia', 'se': 'Sweden', 'ch': 'Switzerland', 'ua': 'Ukraine', 'va': 'Vatican',
    # Asia additions
    'af': 'Afghanistan', 'bh': 'Bahrain', 'bt': 'Bhutan', 'bn': 'Brunei', 'kh': 'Cambodia',
    'tl': 'Timor-Leste', 'hk': 'Hong Kong', 'ir': 'Iran', 'iq': 'Iraq', 'il': 'Israel',
    'jo': 'Jordan', 'kz': 'Kazakhstan', 'kw': 'Kuwait', 'kg': 'Kyrgyzstan', 'la': 'Laos',
    'lb': 'Lebanon', 'mo': 'Macao', 'mv': 'Maldives', 'mn': 'Mongolia', 'mm': 'Myanmar',
    'np': 'Nepal', 'kp': 'North Korea', 'om': 'Oman', 'ps': 'Palestine', 'qa': 'Qatar',
    'sa': 'Saudi Arabia', 'sg': 'Singapore', 'kr': 'South Korea', 'lk': 'Sri Lanka', 'sy': 'Syria',
    'tj': 'Tajikistan', 'th': 'Thailand', 'tm': 'Turkmenistan', 'ae': 'UAE', 'uz': 'Uzbekistan',
    'vn': 'Vietnam', 'ye': 'Yemen',
    # Africa
    'dz': 'Algeria', 'ao': 'Angola', 'bj': 'Benin', 'bw': 'Botswana', 'bf': 'Burkina Faso',
    'bi': 'Burundi', 'cv': 'Cabo Verde', 'cm': 'Cameroon', 'cf': 'Central African Republic',
    'td': 'Chad', 'km': 'Comoros', 'cd': 'DRC', 'cg': 'Congo', 'ci': 'Ivory Coast',
    'dj': 'Djibouti', 'eg': 'Egypt', 'gq': 'Equatorial Guinea', 'er': 'Eritrea', 'sz': 'Eswatini',
    'et': 'Ethiopia', 'ga': 'Gabon', 'gm': 'Gambia', 'gh': 'Ghana', 'gn': 'Guinea',
    'gw': 'Guinea-Bissau', 'ke': 'Kenya', 'ls': 'Lesotho', 'lr': 'Liberia', 'ly': 'Libya',
    'mg': 'Madagascar', 'mw': 'Malawi', 'ml': 'Mali', 'mr': 'Mauritania', 'mu': 'Mauritius',
    'ma': 'Morocco', 'mz': 'Mozambique', 'na': 'Namibia', 'ne': 'Niger', 'ng': 'Nigeria',
    'rw': 'Rwanda', 'st': 'Sao Tome', 'sn': 'Senegal', 'sc': 'Seychelles', 'sl': 'Sierra Leone',
    'so': 'Somalia', 'za': 'South Africa', 'ss': 'South Sudan', 'sd': 'Sudan', 'tz': 'Tanzania',
    'tg': 'Togo', 'tn': 'Tunisia', 'ug': 'Uganda', 'zm': 'Zambia', 'zw': 'Zimbabwe',
    # Oceania
    'as': 'American Samoa', 'au': 'Australia', 'ck': 'Cook Islands', 'fj': 'Fiji',
    'pf': 'French Polynesia', 'gu': 'Guam', 'ki': 'Kiribati', 'mh': 'Marshall Islands',
    'fm': 'Micronesia', 'nc': 'New Caledonia', 'nz': 'New Zealand', 'nu': 'Niue',
    'nf': 'Norfolk Island', 'mp': 'Northern Mariana', 'pw': 'Palau', 'pg': 'Papua New Guinea',
    'ws': 'Samoa', 'sb': 'Solomon Islands', 'tk': 'Tokelau', 'to': 'Tonga', 'tv': 'Tuvalu',
    'vu': 'Vanuatu', 'wf': 'Wallis and Futuna',
    # Central America & Caribbean
    'ag': 'Antigua', 'aw': 'Aruba', 'bs': 'Bahamas', 'bb': 'Barbados', 'bz': 'Belize',
    'bm': 'Bermuda', 'vg': 'British Virgin', 'ky': 'Cayman', 'cr': 'Costa Rica', 'cu': 'Cuba',
    'cw': 'Curacao', 'dm': 'Dominica', 'do': 'Dominican Republic', 'sv': 'El Salvador',
    'gd': 'Grenada', 'gp': 'Guadeloupe', 'gt': 'Guatemala', 'ht': 'Haiti', 'hn': 'Honduras',
    'jm': 'Jamaica', 'mq': 'Martinique', 'ms': 'Montserrat', 'ni': 'Nicaragua', 'pa': 'Panama',
    'pr': 'Puerto Rico', 'bl': 'Saint Barthelemy', 'kn': 'Saint Kitts', 'lc': 'Saint Lucia',
    'mf': 'Saint Martin', 'vc': 'Saint Vincent', 'sx': 'Sint Maarten', 'tt': 'Trinidad',
    'tc': 'Turks and Caicos', 'vi': 'US Virgin Islands',
}

WEBMAIL_COUNTRY_MAP = {
    'bigpond.com': 'Australia', 'bigpond.net': 'Australia', 'bigpond.com.au': 'Australia',
    'optusnet.com.au': 'Australia', 'iinet.net.au': 'Australia', 'tpg.com.au': 'Australia',
    'internode.on.net': 'Australia', 'westnet.com.au': 'Australia', 'adam.com.au': 'Australia',
    'btinternet.com': 'UK', 'virginmedia.com': 'UK', 'sky.com': 'UK', 'talktalk.net': 'UK',
    'plus.net': 'UK', 'ee.co.uk': 'UK', 'vodafone.co.uk': 'UK', 'o2.co.uk': 'UK',
    'orange.fr': 'France', 'sfr.fr': 'France', 'free.fr': 'France', 'laposte.net': 'France',
    'bbox.fr': 'France', 'numericable.fr': 'France', 'bouyguestelecom.fr': 'France',
    'charter.net': 'USA', 'comcast.net': 'USA', 'cox.net': 'USA', 'verizon.net': 'USA',
    'att.net': 'USA', 'roadrunner.com': 'USA', 'rr.com': 'USA', 'optonline.net': 'USA',
    'earthlink.net': 'USA', 'mindspring.com': 'USA', 'bellsouth.net': 'USA',
    'sbcglobal.net': 'USA', 'pacbell.net': 'USA', 'prodigy.net': 'USA',
    'gmx.de': 'Germany', 'web.de': 'Germany', 't-online.de': 'Germany', 'freenet.de': 'Germany',
    'arcor.de': 'Germany', '1und1.de': 'Germany', 'mail.de': 'Germany', 'online.de': 'Germany',
    'yahoo.co.jp': 'Japan', 'docomo.ne.jp': 'Japan', 'ezweb.ne.jp': 'Japan',
    'softbank.ne.jp': 'Japan', 'nifty.com': 'Japan', 'livedoor.com': 'Japan',
    'uol.com.br': 'Brazil', 'bol.com.br': 'Brazil', 'ig.com.br': 'Brazil', 'terra.com.br': 'Brazil',
    'globo.com': 'Brazil', 'r7.com': 'Brazil', 'hotmail.com.br': 'Brazil', 'yahoo.com.br': 'Brazil',
    'mail.ru': 'Russia', 'yandex.ru': 'Russia', 'rambler.ru': 'Russia',
    'inbox.ru': 'Russia', 'bk.ru': 'Russia', 'list.ru': 'Russia',
    'naver.com': 'South Korea', 'daum.net': 'South Korea', 'hanmail.net': 'South Korea',
    'nate.com': 'South Korea',
    'ziggo.nl': 'Netherlands', 'kpnmail.nl': 'Netherlands', 'xs4all.nl': 'Netherlands',
    'planet.nl': 'Netherlands', 'upcmail.nl': 'Netherlands',
    'libero.it': 'Italy', 'tin.it': 'Italy', 'alice.it': 'Italy', 'virgilio.it': 'Italy',
    'tiscali.it': 'Italy', 'fastwebnet.it': 'Italy',
    'telefonica.net': 'Spain', 'terra.es': 'Spain', 'yahoo.es': 'Spain', 'hotmail.es': 'Spain',
    'ono.com': 'Spain', 'vodafone.es': 'Spain', 'orange.es': 'Spain', 'jazztel.es': 'Spain',
    'bluewin.ch': 'Switzerland', 'sunrise.ch': 'Switzerland', 'hispeed.ch': 'Switzerland',
    'rogers.com': 'Canada', 'bell.net': 'Canada', 'telus.net': 'Canada', 'shaw.ca': 'Canada',
    'cogeco.ca': 'Canada', 'videotron.ca': 'Canada', 'eastlink.ca': 'Canada',
}

# Cache for WHOIS results
whois_cache = {}
whois_lock = threading.Lock()

def get_country_from_whois(domain: str) -> Optional[str]:
    """Get country from WHOIS data with caching"""
    if domain in whois_cache:
        return whois_cache[domain]
    
    try:
        w = whois.whois(domain)
        if w.country:
            country = w.country
            if isinstance(country, list):
                country = country[0] if country else None
            if country:
                with whois_lock:
                    whois_cache[domain] = country
                return country
        
        # Try to extract from org field
        if w.org:
            org = str(w.org).lower()
            for country_code, country_name in COUNTRY_TLDS.items():
                if country_name.lower() in org:
                    with whois_lock:
                        whois_cache[domain] = country_name
                    return country_name
        
        with whois_lock:
            whois_cache[domain] = None
        return None
    except Exception as e:
        with whois_lock:
            whois_cache[domain] = None
        return None

def get_mx_records(domain: str) -> List[str]:
    """Get MX records for domain to find mail server location"""
    try:
        resolver = dns.resolver.Resolver()
        resolver.timeout = 2
        resolver.lifetime = 2
        mx_records = resolver.resolve(domain, 'MX')
        servers = [str(mx.exchange).rstrip('.') for mx in mx_records]
        return servers[:3]
    except:
        return []

def get_server_country(host: str) -> Optional[str]:
    """Get country of a server using reverse DNS or IP geolocation"""
    try:
        # Try to get IP address
        ip = socket.gethostbyname(host)
        # Here you could use an IP geolocation API
        # For now, try to get from whois of IP
        from whois import whois
        w = whois(ip)
        if w.country:
            return w.country
    except:
        pass
    return None

def get_enhanced_country_from_domain(email: str, use_whois: bool = True) -> str:
    """Extract country from email domain with WHOIS verification"""
    domain = email.split('@')[1].lower()
    
    # Remove port if present
    if ':' in domain:
        domain = domain.split(':')[0]
    
    # First check known webmail domains
    if domain in WEBMAIL_COUNTRY_MAP:
        return WEBMAIL_COUNTRY_MAP[domain]
    
    # Check TLD
    tld = domain.split('.')[-1]
    if tld in COUNTRY_TLDS:
        # For business domains, verify with WHOIS
        if use_whois and tld not in ['com', 'org', 'net', 'info', 'biz', 'io', 'co']:
            country = get_country_from_whois(domain)
            if country:
                return country
        return COUNTRY_TLDS[tld]
    
    # Check second-level TLD (like .com.au, .co.uk)
    parts = domain.split('.')
    if len(parts) >= 2:
        second_level = parts[-2] + '.' + parts[-1]
        if second_level in COUNTRY_TLDS:
            if use_whois:
                country = get_country_from_whois(domain)
                if country:
                    return country
            return COUNTRY_TLDS[second_level]
    
    # Try WHOIS for generic domains
    if use_whois:
        country = get_country_from_whois(domain)
        if country:
            return country
    
    # Try MX records to find mail server location
    mx_servers = get_mx_records(domain)
    for mx in mx_servers:
        mx_domain = '.'.join(mx.split('.')[-2:]) if len(mx.split('.')) > 2 else mx
        mx_tld = mx_domain.split('.')[-1] if '.' in mx_domain else None
        if mx_tld and mx_tld in COUNTRY_TLDS:
            return COUNTRY_TLDS[mx_tld]
    
    return 'Unknown'

def extract_email_from_line(line: str) -> Optional[str]:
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

def process_emails_batch(emails: List[str], progress_callback=None, use_whois: bool = True, max_workers: int = 50) -> Dict[str, List[str]]:
    """Process multiple emails in parallel with WHOIS detection"""
    country_dict = defaultdict(list)
    total = len(emails)
    completed = 0
    results_lock = threading.Lock()
    
    def process_single(email: str) -> Tuple[str, str]:
        country = get_enhanced_country_from_domain(email, use_whois)
        return email, country
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_email = {executor.submit(process_single, email): email for email in emails}
        
        for future in as_completed(future_to_email):
            try:
                email, country = future.result(timeout=10)
                with results_lock:
                    country_dict[country].append(email)
                completed += 1
                
                if progress_callback and (completed % 100 == 0 or completed == total):
                    progress_callback(completed, total, len(country_dict))
            except Exception as e:
                with results_lock:
                    country_dict['Unknown'].append(email)
                completed += 1
    
    return dict(country_dict)

def process_country_sort(emails: List[str], sort_type: str = 'all', target_country: str = None, use_whois: bool = True, progress_callback=None) -> Tuple[Optional[List[str]], Dict[str, List[str]], List[str]]:
    """Process country sorting with WHOIS support"""
    
    if progress_callback:
        progress_callback(0, len(emails), 0)
    
    # Process all emails
    country_dict = process_emails_batch(emails, progress_callback, use_whois)
    
    # Separate unknown emails
    unknown_emails = country_dict.pop('Unknown', [])
    
    if sort_type == 'unique' and target_country:
        return country_dict.get(target_country, []), country_dict, unknown_emails
    else:
        return None, country_dict, unknown_emails

def create_country_zip_files(country_dict: Dict[str, List[str]], unknown_emails: List[str] = None, base_name: str = "countries") -> str:
    """Create zip files with emails sorted by country"""
    
    zip_path = f"{base_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Create file for each country
        for country, emails in country_dict.items():
            if emails and country != 'Unknown':
                file_name = f"{country.replace(' ', '_').lower()}.txt"
                with open(file_name, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(emails))
                zipf.write(file_name)
                os.remove(file_name)
        
        # Add unknown emails if any
        if unknown_emails:
            unknown_file = "unknown_countries.txt"
            with open(unknown_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(unknown_emails))
            zipf.write(unknown_file)
            os.remove(unknown_file)
        
        # Create a summary file
        summary_file = "summary.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("=" * 50 + "\n")
            f.write("COUNTRY DISTRIBUTION SUMMARY\n")
            f.write("=" * 50 + "\n\n")
            total = sum(len(emails) for emails in country_dict.values()) + len(unknown_emails or [])
            for country, emails in sorted(country_dict.items(), key=lambda x: len(x[1]), reverse=True):
                if emails and country != 'Unknown':
                    percentage = (len(emails) / total * 100) if total > 0 else 0
                    f.write(f"{country}: {len(emails):,} ({percentage:.1f}%)\n")
            if unknown_emails:
                percentage = (len(unknown_emails) / total * 100) if total > 0 else 0
                f.write(f"\nUnknown: {len(unknown_emails):,} ({percentage:.1f}%)\n")
            f.write(f"\nTotal emails processed: {total:,}\n")
            f.write(f"Countries found: {len([c for c in country_dict if c != 'Unknown'])}\n")
        zipf.write(summary_file)
        os.remove(summary_file)
    
    return zip_path

def sort_by_webmail(emails: List[str], target_domain: str) -> List[str]:
    """Filter emails by specific domain"""
    target_domain = target_domain.lower()
    if not target_domain.startswith('@'):
        target_domain = '@' + target_domain
    return [email for email in emails if email.lower().endswith(target_domain)]

def process_file_for_country_sort(file_content: str, sort_type: str = 'all', target_country: str = None, use_whois: bool = True, progress_callback=None) -> Tuple[Optional[List[str]], Dict[str, List[str]], List[str]]:
    """Process a file content (supports both plain emails and email:pass combos)"""
    lines = file_content.splitlines()
    emails = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Try to extract email from line
        email = extract_email_from_line(line)
        if email:
            emails.append(email)
        elif ':' in line:
            # It's a combo, keep the full line but use email for country detection
            parts = line.split(':', 1)
            if len(parts) >= 2 and '@' in parts[0]:
                emails.append(parts[0])  # Use email part for country detection
    
    return process_country_sort(emails, sort_type, target_country, use_whois, progress_callback)

def create_country_zip_from_results(results: Dict[str, List[str]], original_lines: List[str] = None) -> str:
    """Create zip file with results, preserving original format (email or email:pass)"""
    
    # Build mapping from email to original line
    email_to_line = {}
    if original_lines:
        for line in original_lines:
            line = line.strip()
            if not line:
                continue
            if ':' in line:
                email = line.split(':')[0].strip()
                if '@' in email:
                    email_to_line[email] = line
            elif '@' in line:
                email_to_line[line] = line
    
    zip_path = f"countries_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for country, lines_list in results.items():
            if lines_list and country != 'Unknown':
                file_name = f"{country.replace(' ', '_').lower()}.txt"
                with open(file_name, 'w', encoding='utf-8') as f:
                    for item in lines_list:
                        # If it's an email and we have original combo, use combo
                        if email_to_line and item in email_to_line:
                            f.write(f"{email_to_line[item]}\n")
                        else:
                            f.write(f"{item}\n")
                zipf.write(file_name)
                os.remove(file_name)
        
        # Add unknown
        if 'Unknown' in results and results['Unknown']:
            unknown_file = "unknown_countries.txt"
            with open(unknown_file, 'w', encoding='utf-8') as f:
                for item in results['Unknown']:
                    if email_to_line and item in email_to_line:
                        f.write(f"{email_to_line[item]}\n")
                    else:
                        f.write(f"{item}\n")
            zipf.write(unknown_file)
            os.remove(unknown_file)
    
    return zip_path

# Clear WHOIS cache function
def clear_whois_cache():
    """Clear the WHOIS cache"""
    global whois_cache
    with whois_lock:
        whois_cache.clear()

# Get cache stats
def get_cache_stats() -> Dict:
    """Get WHOIS cache statistics"""
    with whois_lock:
        return {
            'cached_domains': len(whois_cache),
            'cached_results': sum(1 for v in whois_cache.values() if v is not None),
            'failed_results': sum(1 for v in whois_cache.values() if v is None)
        }