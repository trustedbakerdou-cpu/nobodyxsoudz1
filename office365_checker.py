#!/usr/bin/env python
# -*- coding: utf-8 -*-

import time
import dns.resolver
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple
import threading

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

def check_single_email(email: str) -> Tuple[str, bool]:
    """Check single email for Office365"""
    is_office = check_office365_mx(email)
    return (email, is_office)

def process_office365_check_parallel(emails: List[str], progress_callback, max_workers: int = 20) -> List[str]:
    """Process Office365 check using parallel threads"""
    valid_office365 = []
    total = len(emails)
    completed = 0
    results_lock = threading.Lock()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_email = {executor.submit(check_single_email, email): email for email in emails}
        
        for future in as_completed(future_to_email):
            email, is_valid = future.result()
            completed += 1
            
            if is_valid:
                with results_lock:
                    valid_office365.append(email)
            
            if completed % 50 == 0 or completed == total:
                progress_callback(completed, total, len(valid_office365))
    
    return valid_office365