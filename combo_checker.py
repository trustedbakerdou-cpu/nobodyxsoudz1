#!/usr/bin/env python
# -*- coding: utf-8 -*-

import time
import dns.resolver
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple
import threading

EXCLUDED_WEBMAIL = [
    'gmail.com', 'yahoo.com', 'yahoo.co.uk', 'yahoo.fr', 'yahoo.de', 'yahoo.co.jp',
    'aol.com', 'hotmail.com', 'hotmail.co.uk', 'hotmail.fr', 'hotmail.de',
    'outlook.com', 'live.com', 'msn.com', 'mail.com', 'gmx.com', 'gmx.net',
    'web.de', 'gmx.de', 't-online.de', 'freenet.de', 'arcor.de',
    'mail.ru', 'yandex.ru', 'rambler.ru', 'bk.ru', 'list.ru', 'inbox.ru',
    'orange.fr', 'sfr.fr', 'free.fr', 'laposte.net',
    'libero.it', 'tin.it', 'alice.it', 'virgilio.it',
    'terra.es', 'telefonica.net',
    'uol.com.br', 'bol.com.br', 'ig.com.br', 'terra.com.br',
    'qq.com', '163.com', '126.com', 'sina.com', 'sohu.com',
    'naver.com', 'daum.net', 'hanmail.net',
    'bigpond.com', 'optusnet.com.au', 'iinet.net.au',
    'btinternet.com', 'virginmedia.com', 'sky.com', 'talktalk.net',
    'cox.net', 'comcast.net', 'verizon.net', 'att.net', 'charter.net',
    'rogers.com', 'bell.net', 'shaw.ca', 'telus.net',
    'ziggo.nl', 'kpnmail.nl', 'xs4all.nl',
    'icloud.com', 'me.com', 'mac.com'
]

def check_office365_mx(email: str) -> bool:
    """Check if email uses Office365 (MX record check)"""
    try:
        domain = email.split('@')[1]
        resolver = dns.resolver.Resolver()
        resolver.timeout = 2
        resolver.lifetime = 2
        mx_records = resolver.resolve(domain, 'MX')
        
        office365_domains = [
            'protection.outlook.com',
            'mail.protection.outlook.com',
            'outlook.com',
            'office365.com'
        ]
        
        for mx in mx_records:
            mx_server = str(mx.exchange).lower()
            for o365_domain in office365_domains:
                if o365_domain in mx_server:
                    return True
        return False
    except:
        return False

def is_business_domain(email: str) -> bool:
    """Check if email domain is business (not public webmail)"""
    try:
        domain = email.split('@')[1].lower()
        for webmail in EXCLUDED_WEBMAIL:
            if domain == webmail or domain.endswith('.' + webmail):
                return False
        return True
    except:
        return False

def check_single_combo(combo: str) -> Tuple[str, bool, str]:
    """Check single combo for Office365"""
    email = combo.split(':')[0].strip()
    
    if not is_business_domain(email):
        return (combo, False, 'webmail')
    
    is_office = check_office365_mx(email)
    if is_office:
        return (combo, True, 'valid')
    else:
        return (combo, False, 'invalid')

def process_combo_checker_parallel(combos: List[str], progress_callback, max_workers: int = 20) -> Tuple[List[str], int, int]:
    """Process combo checker using parallel threads"""
    valid_office365 = []
    total = len(combos)
    completed = 0
    skipped_webmail = 0
    invalid_mx = 0
    results_lock = threading.Lock()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_combo = {executor.submit(check_single_combo, combo): combo for combo in combos}
        
        for future in as_completed(future_to_combo):
            combo, is_valid, status = future.result()
            completed += 1
            
            with results_lock:
                if status == 'webmail':
                    skipped_webmail += 1
                elif status == 'valid':
                    valid_office365.append(combo)
                else:
                    invalid_mx += 1
            
            if completed % 50 == 0 or completed == total:
                progress_callback(completed, total, len(valid_office365), skipped_webmail, invalid_mx)
    
    return valid_office365, skipped_webmail, invalid_mx