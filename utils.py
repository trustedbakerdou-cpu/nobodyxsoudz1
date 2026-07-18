#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import json
import re
import dns.resolver
import threading
from collections import defaultdict

# ============= DATABASE FUNCTIONS =============
KEYS_DB = "checker_keys.db"

def init_database():
    """Initialize SQLite database for keys"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS user_keys
                 (user_id INTEGER PRIMARY KEY,
                  key TEXT,
                  expiry_date TEXT,
                  key_type TEXT,
                  payment_id TEXT,
                  payment_amount REAL,
                  payment_currency TEXT,
                  redeemed_at TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS user_stats
                 (user_id INTEGER PRIMARY KEY,
                  total_checks INTEGER DEFAULT 0,
                  total_sorts INTEGER DEFAULT 0,
                  total_combo_checks INTEGER DEFAULT 0,
                  total_cracker_checks INTEGER DEFAULT 0,
                  total_spotify_checks INTEGER DEFAULT 0,
                  last_active TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS free_trials
                 (user_id INTEGER PRIMARY KEY,
                  trial_date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS pending_payments
                 (payment_id TEXT PRIMARY KEY,
                  user_id INTEGER,
                  key_type TEXT,
                  amount REAL,
                  currency TEXT,
                  status TEXT,
                  created_at TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS redeemed_keys
                 (key_code TEXT PRIMARY KEY,
                  redeemed_by INTEGER,
                  redeemed_at TEXT,
                  key_type TEXT,
                  expiry_days INTEGER)''')
    conn.commit()
    conn.close()
    upgrade_database()


def upgrade_database():
    """Upgrade existing database to add missing columns"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    
    # Check and add missing columns to user_stats
    try:
        c.execute("SELECT total_combo_checks FROM user_stats LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE user_stats ADD COLUMN total_combo_checks INTEGER DEFAULT 0")
        print("✅ Added total_combo_checks column")
    
    try:
        c.execute("SELECT total_cracker_checks FROM user_stats LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE user_stats ADD COLUMN total_cracker_checks INTEGER DEFAULT 0")
        print("✅ Added total_cracker_checks column")
    
    try:
        c.execute("SELECT total_spotify_checks FROM user_stats LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE user_stats ADD COLUMN total_spotify_checks INTEGER DEFAULT 0")
        print("✅ Added total_spotify_checks column")
    
    # Check and add missing columns to user_keys
    try:
        c.execute("SELECT payment_id FROM user_keys LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE user_keys ADD COLUMN payment_id TEXT")
        c.execute("ALTER TABLE user_keys ADD COLUMN payment_amount REAL")
        c.execute("ALTER TABLE user_keys ADD COLUMN payment_currency TEXT")
        c.execute("ALTER TABLE user_keys ADD COLUMN redeemed_at TEXT")
        print("✅ Added payment and redeemed columns to user_keys")
    
    # Check if redeemed_at column exists specifically
    try:
        c.execute("SELECT redeemed_at FROM user_keys LIMIT 1")
    except sqlite3.OperationalError:
        c.execute("ALTER TABLE user_keys ADD COLUMN redeemed_at TEXT")
        print("✅ Added redeemed_at column to user_keys")
    
    conn.commit()
    conn.close()


def load_free_keys_from_file() -> Dict[str, Dict]:
    """Load free keys from keys.txt file"""
    keys_db = {}
    
    # Key types configuration
    key_configs = {
        "FREE": {"days": 30, "type": "Free 30 Days"},
        "VIP": {"days": 90, "type": "VIP 90 Days"},
        "TESTER": {"days": 7, "type": "Tester 7 Days"},
        "LIFETIME": {"days": 3650, "type": "Lifetime"},  # 10 years
    }
    
    if os.path.exists('keys.txt'):
        with open('keys.txt', 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    # Format: KEY_CODE:TYPE or just KEY_CODE (default FREE)
                    if ':' in line:
                        key_code, key_type = line.split(':', 1)
                        key_type = key_type.upper()
                    else:
                        key_code = line
                        key_type = "FREE"
                    
                    if key_type in key_configs:
                        keys_db[key_code] = {
                            'type': key_type,
                            'duration': key_configs[key_type]["days"],
                            'display_name': key_configs[key_type]["type"]
                        }
                    else:
                        keys_db[key_code] = {
                            'type': 'FREE',
                            'duration': 30,
                            'display_name': 'Free 30 Days'
                        }
    
    return keys_db


def validate_free_key(key_code: str) -> Tuple[bool, Optional[str], Optional[str], Optional[int]]:
    """Validate if free key exists and not already used"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    
    # Check if key already redeemed
    c.execute("SELECT redeemed_by, key_type, expiry_days FROM redeemed_keys WHERE key_code = ?", (key_code,))
    result = c.fetchone()
    
    if result:
        conn.close()
        return False, None, None, None
    
    # Load from file
    free_keys = load_free_keys_from_file()
    
    if key_code in free_keys:
        key_info = free_keys[key_code]
        conn.close()
        return True, key_info['type'], key_info['display_name'], key_info['duration']
    
    conn.close()
    return False, None, None, None


def redeem_free_key(user_id: int, key_code: str) -> Tuple[bool, str]:
    """Redeem a free key for a user"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    
    # Check if key exists and not used
    c.execute("SELECT redeemed_by FROM redeemed_keys WHERE key_code = ?", (key_code,))
    if c.fetchone():
        conn.close()
        return False, "❌ This key has already been used!"
    
    # Validate key from file
    free_keys = load_free_keys_from_file()
    
    if key_code not in free_keys:
        conn.close()
        return False, f"❌ Invalid key code!\n\nThe key you entered was not found.\n\nMake sure you typed it correctly."
    
    key_info = free_keys[key_code]
    key_type = key_info['type']
    expiry_days = key_info['duration']
    display_name = key_info['display_name']
    
    # Check if user already has an active subscription
    c.execute("SELECT expiry_date FROM user_keys WHERE user_id = ?", (user_id,))
    existing = c.fetchone()
    
    expiry_str = (datetime.now() + timedelta(days=expiry_days)).isoformat()
    
    if existing:
        current_expiry = datetime.fromisoformat(existing[0])
        if current_expiry > datetime.now():
            # Extend existing subscription
            new_expiry = current_expiry + timedelta(days=expiry_days)
            expiry_str = new_expiry.isoformat()
        
        c.execute("UPDATE user_keys SET key = ?, expiry_date = ?, key_type = ?, redeemed_at = ? WHERE user_id = ?",
                  (key_code, expiry_str, display_name, datetime.now().isoformat(), user_id))
    else:
        # Create new subscription
        c.execute("INSERT INTO user_keys (user_id, key, expiry_date, key_type, redeemed_at) VALUES (?, ?, ?, ?, ?)",
                  (user_id, key_code, expiry_str, display_name, datetime.now().isoformat()))
    
    # Mark key as redeemed
    c.execute("INSERT INTO redeemed_keys (key_code, redeemed_by, redeemed_at, key_type, expiry_days) VALUES (?, ?, ?, ?, ?)",
              (key_code, user_id, datetime.now().isoformat(), key_type, expiry_days))
    
    conn.commit()
    conn.close()
    
    return True, f"✅ Key redeemed successfully!\n\n🎁 Plan: {display_name}\n📅 Duration: {expiry_days} days"


def check_free_trial_used(user_id: int) -> bool:
    """Check if user has already used free trial"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    c.execute("SELECT trial_date FROM free_trials WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result is not None


def register_free_trial(user_id: int):
    """Register that user used free trial"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO free_trials (user_id, trial_date) VALUES (?, ?)",
              (user_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()


def check_user_subscription(user_id: int) -> Tuple[bool, Optional[str], Optional[str]]:
    """Check if user has valid subscription"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    c.execute("SELECT expiry_date, key_type FROM user_keys WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    
    if result:
        expiry_date = datetime.fromisoformat(result[0])
        if expiry_date > datetime.now():
            return True, result[1], expiry_date.strftime("%Y-%m-%d %H:%M:%S")
    return False, None, None


def activate_key(user_id: int, key_type: str, expiry_days: int, payment_id: str = None, amount: float = None, currency: str = None):
    """Activate a subscription for a user"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    expiry_date = datetime.now() + timedelta(days=expiry_days)
    expiry_str = expiry_date.isoformat()
    
    c.execute("INSERT OR REPLACE INTO user_keys (user_id, key, expiry_date, key_type, payment_id, payment_amount, payment_currency, redeemed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              (user_id, f"PAID_{user_id}_{int(time.time())}", expiry_str, key_type, payment_id, amount, currency, None))
    conn.commit()
    conn.close()


def update_user_stats(user_id: int, check_type: str):
    """Update user statistics"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    now = datetime.now().isoformat()
    
    if check_type == 'check':
        c.execute("UPDATE user_stats SET total_checks = total_checks + 1, last_active = ? WHERE user_id = ?", (now, user_id))
    elif check_type == 'combo':
        c.execute("UPDATE user_stats SET total_combo_checks = total_combo_checks + 1, last_active = ? WHERE user_id = ?", (now, user_id))
    elif check_type == 'cracker':
        c.execute("UPDATE user_stats SET total_cracker_checks = total_cracker_checks + 1, last_active = ? WHERE user_id = ?", (now, user_id))
    elif check_type == 'spotify':
        c.execute("UPDATE user_stats SET total_spotify_checks = total_spotify_checks + 1, last_active = ? WHERE user_id = ?", (now, user_id))
    else:
        c.execute("UPDATE user_stats SET total_sorts = total_sorts + 1, last_active = ? WHERE user_id = ?", (now, user_id))
    
    if c.rowcount == 0:
        if check_type == 'check':
            c.execute("INSERT INTO user_stats (user_id, total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active) VALUES (?, 1, 0, 0, 0, 0, ?)", (user_id, now))
        elif check_type == 'combo':
            c.execute("INSERT INTO user_stats (user_id, total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active) VALUES (?, 0, 0, 1, 0, 0, ?)", (user_id, now))
        elif check_type == 'cracker':
            c.execute("INSERT INTO user_stats (user_id, total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active) VALUES (?, 0, 0, 0, 1, 0, ?)", (user_id, now))
        elif check_type == 'spotify':
            c.execute("INSERT INTO user_stats (user_id, total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active) VALUES (?, 0, 0, 0, 0, 1, ?)", (user_id, now))
        else:
            c.execute("INSERT INTO user_stats (user_id, total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active) VALUES (?, 0, 1, 0, 0, 0, ?)", (user_id, now))
    
    conn.commit()
    conn.close()


def get_user_stats(user_id: int):
    """Get user statistics"""
    conn = sqlite3.connect(KEYS_DB)
    c = conn.cursor()
    c.execute("SELECT total_checks, total_sorts, total_combo_checks, total_cracker_checks, total_spotify_checks, last_active FROM user_stats WHERE user_id = ?", (user_id,))
    stats = c.fetchone()
    conn.close()
    return stats