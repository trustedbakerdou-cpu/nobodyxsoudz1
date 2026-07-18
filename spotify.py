#!/usr/bin/env python
# -*- coding: utf-8 -*-

import requests
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import List, Tuple, Dict, Optional
import os
import zipfile
from collections import defaultdict
import telebot
from telebot import types


class SpotifyChecker:
    def __init__(self, bot, chat_id, user_id, emails: List[str], mode: int = 2):
        self.bot = bot
        self.chat_id = chat_id
        self.user_id = user_id
        self.emails = emails
        self.mode = mode
        self.stop_flag = False
        
        # Mode settings
        self.settings = {
            1: {"workers": 1, "delay": 1.0, "name": "Safe Mode"},
            2: {"workers": 3, "delay": 0.5, "name": "Balanced Mode"},
            3: {"workers": 5, "delay": 0.3, "name": "Fast Mode"},
            4: {"workers": 10, "delay": 0.1, "name": "Insane Mode"},
        }
        
        config = self.settings.get(mode, self.settings[2])
        self.max_workers = config["workers"]
        self.rate_limit = config["delay"]
        self.mode_name = config["name"]
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive',
        })
        
        # Statistics
        self.valid_results = []
        self.invalid_results = []
        self.unknown_results = []
        self.stats = {
            'total': len(emails),
            'live': 0,
            'die': 0,
            'unknown': 0,
            'errors': 0
        }
        
        self.lock = threading.Lock()
        self.last_request_time = {}
    
    def stop(self):
        """Stop the checking process"""
        self.stop_flag = True
    
    def extract_email_from_line(self, line: str) -> Optional[str]:
        """Extract email from line (supports plain email or email:pass)"""
        line = line.strip()
        if not line:
            return None
        
        if ':' in line:
            potential_email = line.split(':')[0].strip()
            if '@' in potential_email:
                return potential_email
        elif '@' in line:
            return line
        
        return None
    
    def check_email(self, email: str, thread_id: int = 0) -> Tuple[str, str]:
        """Check if email is registered with Spotify"""
        # Rate limiting
        with self.lock:
            now = time.time()
            last = self.last_request_time.get(thread_id, 0)
            wait_time = self.rate_limit - (now - last)
            if wait_time > 0:
                time.sleep(wait_time)
            self.last_request_time[thread_id] = time.time()
        
        if self.stop_flag:
            return ("STOPPED", email)
        
        try:
            url = f"https://spclient.wg.spotify.com/signup/public/v1/account?validate=1&email={email}&key=a1e486e2729f46d6bb368d6b2bcda326"
            
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                
                # status == 20 means registered (LIVE)
                # status == 1 means not registered (DIE)
                if data.get('status') == 20:
                    return ("LIVE", email)
                elif data.get('status') == 1:
                    return ("DIE", email)
                else:
                    return ("UNKNOWN", email)
            else:
                return ("UNKNOWN", email)
                
        except Exception as e:
            return ("ERROR", email)
    
    def run(self, progress_callback) -> Tuple[List[str], List[str], List[str]]:
        """Run the Spotify checker with progress tracking"""
        total = len(self.emails)
        completed = 0
        live_count = 0
        die_count = 0
        unknown_count = 0
        error_count = 0
        
        valid_results = []
        invalid_results = []
        unknown_results = []
        
        start_time = time.time()
        
        # Process emails in parallel
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_email = {
                executor.submit(self.check_email, email, i % self.max_workers): email 
                for i, email in enumerate(self.emails)
            }
            
            for future in as_completed(future_to_email):
                if self.stop_flag:
                    break
                
                completed += 1
                try:
                    result, email = future.result(timeout=15)
                    
                    if result == "LIVE":
                        live_count += 1
                        valid_results.append(email)
                        with self.lock:
                            self.stats['live'] += 1
                    elif result == "DIE":
                        die_count += 1
                        invalid_results.append(email)
                        with self.lock:
                            self.stats['die'] += 1
                    elif result == "UNKNOWN":
                        unknown_count += 1
                        unknown_results.append(email)
                        with self.lock:
                            self.stats['unknown'] += 1
                    elif result == "STOPPED":
                        break
                    else:
                        error_count += 1
                        unknown_results.append(email)
                        with self.lock:
                            self.stats['errors'] += 1
                    
                except Exception as e:
                    error_count += 1
                    unknown_results.append(email)
                
                # Update progress every 10 emails
                if completed % 10 == 0 or completed == total:
                    progress_callback(completed, total, live_count, die_count, unknown_count, error_count, start_time)
        
        return valid_results, invalid_results, unknown_results


def create_spotify_zip(valid_results: List[str], invalid_results: List[str], unknown_results: List[str]) -> str:
    """Create a zip file with all results"""
    zip_path = f"spotify_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Valid.txt
        if valid_results:
            valid_file = "Valid.txt"
            with open(valid_file, 'w', encoding='utf-8') as f:
                f.write(f"# Spotify Valid Accounts - Checked {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("#" + "=" * 58 + "\n")
                for email in valid_results:
                    f.write(f"{email}\n")
                f.write(f"\n# Total valid found: {len(valid_results)}\n")
            zipf.write(valid_file)
            os.remove(valid_file)
        
        # Invalid.txt
        if invalid_results:
            invalid_file = "Invalid.txt"
            with open(invalid_file, 'w', encoding='utf-8') as f:
                f.write(f"# Spotify Invalid/No Account - Checked {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("#" + "=" * 58 + "\n")
                for email in invalid_results:
                    f.write(f"{email}\n")
                f.write(f"\n# Total invalid: {len(invalid_results)}\n")
            zipf.write(invalid_file)
            os.remove(invalid_file)
        
        # Unknown.txt
        if unknown_results:
            unknown_file = "Unknown.txt"
            with open(unknown_file, 'w', encoding='utf-8') as f:
                f.write(f"# Spotify Unknown/Error - Checked {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("#" + "=" * 58 + "\n")
                for email in unknown_results:
                    f.write(f"{email}\n")
                f.write(f"\n# Total unknown: {len(unknown_results)}\n")
            zipf.write(unknown_file)
            os.remove(unknown_file)
        
        # Summary file
        summary_file = "summary.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("SPOTIFY CHECKER RESULTS\n")
            f.write("=" * 60 + "\n\n")
            f.write(f"Total checked: {len(valid_results) + len(invalid_results) + len(unknown_results)}\n")
            f.write(f"✅ Valid (LIVE): {len(valid_results)}\n")
            f.write(f"❌ Invalid (DIE): {len(invalid_results)}\n")
            f.write(f"❓ Unknown/Error: {len(unknown_results)}\n")
        zipf.write(summary_file)
        os.remove(summary_file)
    
    return zip_path


# ============= BOT INTEGRATION FUNCTIONS =============

def process_spotify_checker(chat_id, emails, user_id, bot, update_user_stats_func, max_workers):
    """Start the Spotify checker configuration"""
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("🚀 Insane Mode (10 threads)", callback_data=f'spotify_mode_4_{user_id}'),
        types.InlineKeyboardButton("⚡ Fast Mode (5 threads)", callback_data=f'spotify_mode_3_{user_id}'),
        types.InlineKeyboardButton("⚖️ Balanced Mode (3 threads)", callback_data=f'spotify_mode_2_{user_id}'),
        types.InlineKeyboardButton("🐢 Safe Mode (1 thread)", callback_data=f'spotify_mode_1_{user_id}')
    )
    
    bot.send_message(chat_id,
        f"🎵 *Spotify Email Checker* 🎵\n\n"
        f"📊 Total emails: `{len(emails):,}`\n\n"
        f"*Select Speed Mode:*\n\n"
        f"🚀 *Insane Mode* - 10 threads, 0.1s delay (Fastest, higher risk)\n"
        f"⚡ *Fast Mode* - 5 threads, 0.3s delay (Fast)\n"
        f"⚖️ *Balanced Mode* - 3 threads, 0.5s delay (Recommended)\n"
        f"🐢 *Safe Mode* - 1 thread, 1.0s delay (Safest)\n\n"
        f"*Choose an option:*",
        parse_mode='Markdown',
        reply_markup=keyboard)
    
    import sys
    main_module = sys.modules['__main__']
    if not hasattr(main_module, 'USER_STATES'):
        main_module.USER_STATES = {}
    main_module.USER_STATES[user_id] = {'spotify_emails': emails}


def run_spotify_checker(bot, chat_id, emails, mode, user_id, update_user_stats_func, max_workers):
    """Run the Spotify checker with progress bar"""
    total = len(emails)
    
    # Create stop button
    stop_keyboard = types.InlineKeyboardMarkup()
    stop_keyboard.add(types.InlineKeyboardButton("🛑 STOP CHECKER", callback_data=f'spotify_stop_{user_id}'))
    
    mode_names = {1: "Safe Mode 🐢", 2: "Balanced Mode ⚖️", 3: "Fast Mode ⚡", 4: "Insane Mode 🚀"}
    mode_name = mode_names.get(mode, "Balanced Mode")
    
    progress_msg = bot.send_message(chat_id,
        f"🎵 *Spotify Checker Active* 🎵\n\n"
        f"📊 Total emails: `{total:,}`\n"
        f"⚡ Mode: `{mode_name}`\n"
        f"🎯 Check: Spotify Email Validation\n\n"
        f"`[░░░░░░░░░░░░░░░░░░░░]` 0%\n\n"
        f"✅ Valid: 0  •  ❌ Invalid: 0\n"
        f"❓ Unknown: 0  •  ⚠️ Errors: 0\n\n"
        f"⏱️ 0s  •  ⚡️ 0 acc/s\n\n"
        f"*Press STOP to cancel*",
        parse_mode='Markdown',
        reply_markup=stop_keyboard)
    
    start_time = time.time()
    stop_flag = False
    
    def update_progress(completed, total, live_count, die_count, unknown_count, error_count, start_time):
        progress = completed / total if total > 0 else 0
        bar_length = 20
        filled = int(bar_length * progress)
        bar = '█' * filled + '░' * (bar_length - filled)
        elapsed = int(time.time() - start_time)
        speed = completed / elapsed if elapsed > 0 else 0
        
        try:
            bot.edit_message_text(
                f"🎵 *Spotify Checker Active* 🎵\n\n"
                f"📊 Total emails: `{total:,}`\n"
                f"⚡ Mode: `{mode_name}`\n"
                f"🎯 Check: Spotify Email Validation\n\n"
                f"`[{bar}]` {int(progress * 100)}%\n\n"
                f"✅ Valid: `{live_count:,}`  •  ❌ Invalid: `{die_count:,}`\n"
                f"❓ Unknown: `{unknown_count:,}`  •  ⚠️ Errors: `{error_count:,}`\n\n"
                f"⏱️ {elapsed}s  •  ⚡️ {speed:.1f} acc/s",
                chat_id,
                progress_msg.message_id,
                parse_mode='Markdown',
                reply_markup=stop_keyboard
            )
        except:
            pass
    
    checker = SpotifyChecker(bot, chat_id, user_id, emails, mode)
    
    import sys
    main_module = sys.modules['__main__']
    main_module.current_spotify_checker = checker
    
    valid_results, invalid_results, unknown_results = checker.run(update_progress)
    
    if update_user_stats_func:
        update_user_stats_func(user_id, 'spotify')
    
    # Send results
    if valid_results or invalid_results or unknown_results:
        # Create and send ZIP file
        zip_path = create_spotify_zip(valid_results, invalid_results, unknown_results)
        with open(zip_path, 'rb') as f:
            bot.send_document(chat_id, f,
                caption=f"✅ *Spotify Checker Results*\n\n"
                       f"📊 Total checked: `{len(emails):,}`\n"
                       f"✅ Valid (LIVE): `{len(valid_results):,}`\n"
                       f"❌ Invalid (DIE): `{len(invalid_results):,}`\n"
                       f"❓ Unknown/Error: `{len(unknown_results):,}`\n"
                       f"📈 Success rate: `{(len(valid_results)/len(emails)*100):.1f}%`\n\n"
                       f"📁 *ZIP contains:*\n"
                       f"• Valid.txt - Live Spotify accounts\n"
                       f"• Invalid.txt - No account\n"
                       f"• Unknown.txt - Errors/Unknown\n"
                       f"• summary.txt - Statistics",
                parse_mode='Markdown')
        os.remove(zip_path)
    else:
        bot.send_message(chat_id, "❌ *No valid emails found*", parse_mode='Markdown')
    
    elapsed = int(time.time() - start_time)
    bot.send_message(chat_id, 
        f"📊 *Spotify Check Complete!*\n"
        f"✅ Valid: `{len(valid_results):,}`\n"
        f"❌ Invalid: `{len(invalid_results):,}`\n"
        f"❓ Unknown: `{len(unknown_results):,}`\n"
        f"⏱️ Time: `{elapsed}s`\n"
        f"⚡ Speed: `{len(emails)/elapsed:.1f} acc/s`", 
        parse_mode='Markdown')


def handle_spotify_stop(bot, call, user_id):
    """Handle stop Spotify checker button"""
    import sys
    main_module = sys.modules['__main__']
    if hasattr(main_module, 'current_spotify_checker') and main_module.current_spotify_checker:
        main_module.current_spotify_checker.stop()
        bot.answer_callback_query(call.id, "🛑 Stopping checker... Please wait.", show_alert=False)
        bot.edit_message_text(
            "🛑 *Stopping Spotify Checker...*\n\nPlease wait while current checks complete.",
            call.message.chat.id,
            call.message.message_id,
            parse_mode='Markdown'
        )
    else:
        bot.answer_callback_query(call.id, "No active checker to stop.", show_alert=True)