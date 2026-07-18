#!/usr/bin/env python
# -*- coding: utf-8 -*-

import telebot
from telebot import types
import os
import time
import threading
from datetime import datetime
from typing import Dict, Optional
import sys
import signal
# Import modules
from utils import init_database, check_user_subscription, update_user_stats, get_user_stats, check_free_trial_used, register_free_trial, activate_key, redeem_free_key
from office365_checker import process_office365_check_parallel
from combo_checker import process_combo_checker_parallel
from country_sorter import process_file_for_country_sort, create_country_zip_from_results, get_cache_stats as get_country_cache_stats
from webmail_sorter import process_file_for_webmail_sort, get_domain_statistics, search_by_keyword
from email_cracker import process_email_cracker, run_email_cracker, ask_about_targets, ask_show_option, handle_proxy_choice, handle_proxy_input, handle_targets_input, handle_cracker_stop
from payment import (create_crypto_invoice, show_payment_methods, 
                      check_payment_status, init_payments_db, start_payment_monitor,
                      get_plan_info, SUPPORTED_CURRENCIES)
from spotify import process_spotify_checker, run_spotify_checker, handle_spotify_stop

# ============= CONFIGURATION =============
BOT_TOKEN = "7484995569:AAGwv1s28ZyBQUq-utZzH8VibeXE5RoYkQw"
STORE_BOT_USERNAME = "@netflix_hk_2024_bot"
MAX_WORKERS = 20
MAX_EMAIL_CRACKER_COMBOS = 100000

# Initialize bot
bot = telebot.TeleBot(BOT_TOKEN)

# States for conversation
USER_STATES = {}

# Initialize database
init_database()
init_payments_db()

# Store current cracker instance for stop functionality
current_cracker = None
current_spotify_checker = None

# Start payment monitor
payment_monitor = start_payment_monitor(bot, activate_key)


# ============= BOT HANDLERS =============

def main_menu():
    """Create main menu keyboard"""
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("💰 Buy Key", callback_data='buy_key'),
        types.InlineKeyboardButton("🔑 Redeem Key", callback_data='redeem_key'),
        types.InlineKeyboardButton("🤖 Store Bot", url=f"https://t.me/{STORE_BOT_USERNAME[1:]}")
    )
    return keyboard


def main_menu_after_auth():
    """Create main menu after authentication"""
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("🔍 Office365 Checker", callback_data='office365_checker'),
        types.InlineKeyboardButton("🔐 O365 Combo Checker", callback_data='combo_checker'),
        types.InlineKeyboardButton("🌍 Country Sorter", callback_data='country_sorter'),
        types.InlineKeyboardButton("📧 Webmail Sorter", callback_data='webmail_sorter'),
        types.InlineKeyboardButton("🔓 Email Cracker", callback_data='email_cracker'),
        types.InlineKeyboardButton("🎵 Spotify Checker", callback_data='spotify_checker'),
        types.InlineKeyboardButton("📊 My Stats", callback_data='my_stats')
    )
    return keyboard


def plans_menu():
    """Create plans selection keyboard"""
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("🎁 1H Trial (Free)", callback_data='plan_trial'),
        types.InlineKeyboardButton("📅 1 Week - $15", callback_data='plan_week'),
        types.InlineKeyboardButton("📅 2 Weeks - $30", callback_data='plan_2week'),
        types.InlineKeyboardButton("📅 1 Month - $50", callback_data='plan_month'),
        types.InlineKeyboardButton("🔙 Back", callback_data='back_to_main')
    )
    return keyboard


@bot.message_handler(commands=['start'])
def send_welcome(message):
    """Handle /start command"""
    user_id = message.from_user.id
    
    # Check if user has valid subscription
    has_sub, key_type, expiry = check_user_subscription(user_id)
    
    if has_sub:
        welcome_text = (
            "🎯 *Welcome to VPX Checker & Sorter PRO* 🎯\n\n"
            f"✅ *Subscription Active*\n"
            f"📅 Expires: `{expiry}`\n"
            f"🏷️ Plan: `{key_type}`\n\n"
            "*Choose an option:*"
        )
        bot.send_message(message.chat.id, welcome_text, parse_mode='Markdown', reply_markup=main_menu_after_auth())
    else:
        welcome_text = (
            "🎯 *Welcome to VPX Checker & Sorter PRO* 🎯\n\n"
            "✨ *Premium Features:*\n"
            "• 🔍 Office365 MX Checker\n"
            "• 🔐 O365 Combo Checker (Email:Pass)\n"
            "• 🌍 Advanced Country Sorter (200+ countries with WHOIS)\n"
            "• 📧 Webmail Domain Sorter\n"
            "• 🔓 Email Cracker (SMTP/IMAP)\n"
            "• 🎵 Spotify Email Checker\n"
            "• 🚀 High-speed processing (300 threads)\n\n"
            "🔑 *Please purchase a key to continue*\n\n"
            "*Available Plans:*\n"
            "• 🎁 1 Hour Trial (Free once per user)\n"
            "• 📅 1 Week - $15\n"
            "• 📅 2 Weeks - $30\n"
            "• 📅 1 Month - $50\n\n"
            "💳 *Payment Methods:*\n"
            f"{', '.join(SUPPORTED_CURRENCIES)} via CryptoBot\n\n"
            "🔑 *Have a free key?* Click 'Redeem Key' below!"
        )
        bot.send_message(message.chat.id, welcome_text, parse_mode='Markdown', reply_markup=main_menu())


@bot.message_handler(commands=['redeem'])
def redeem_key_command(message):
    """Handle /redeem command for free keys"""
    user_id = message.from_user.id
    
    # Check if user is already subscribed
    has_sub, key_type, expiry = check_user_subscription(user_id)
    if has_sub:
        bot.send_message(message.chat.id,
            f"✅ *You already have an active subscription!*\n\n"
            f"📅 Plan: `{key_type}`\n"
            f"📅 Expires: `{expiry}`\n\n"
            f"Wait until your subscription expires to redeem a new key.",
            parse_mode='Markdown')
        return
    
    msg = bot.send_message(message.chat.id,
        "🔑 *Redeem Free Key* 🔑\n\n"
        "Please enter your key code:\n\n"
        "Example: `FREE-KEY-ABC123`\n\n"
        "Type `/cancel` to cancel.",
        parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_key_redeem)


def process_key_redeem(message):
    """Process key redemption"""
    user_id = message.from_user.id
    key_code = message.text.strip().upper()
    
    if key_code == '/CANCEL':
        bot.send_message(message.chat.id, "❌ *Redeem cancelled*", parse_mode='Markdown')
        return
    
    # Validate and redeem key
    # Check if user already has subscription
    has_sub, _, _ = check_user_subscription(user_id)
    if has_sub:
        bot.send_message(message.chat.id,
            "❌ *You already have an active subscription!*\n\n"
            "You cannot redeem a key while having an active subscription.",
            parse_mode='Markdown')
        return
    
    success, message_text = redeem_free_key(user_id, key_code)
    
    if success:
        # Get new subscription info
        has_sub, key_type, expiry = check_user_subscription(user_id)
        bot.send_message(message.chat.id,
            f"{message_text}\n\n"
            f"📅 *Expires:* `{expiry}`\n\n"
            f"Use /start to access the bot!",
            parse_mode='Markdown')
    else:
        bot.send_message(message.chat.id, message_text, parse_mode='Markdown')


@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    """Handle callback queries"""
    global current_cracker, current_spotify_checker
    user_id = call.from_user.id
    message = call.message
    
    # Check subscription for non-purchase actions
    if call.data not in ['buy_key', 'my_stats', 'plan_trial', 'plan_week', 'plan_2week', 'plan_month', 'back_to_main', 'redeem_key'] and not call.data.startswith(('cracker_', 'crypto_pay_', 'check_payment_', 'select_country_', 'custom_country', 'sort_', 'webmail_', 'spotify_')):
        has_sub, _, _ = check_user_subscription(user_id)
        if not has_sub:
            bot.answer_callback_query(call.id, "❌ No active subscription! Please purchase a key first.", show_alert=True)
            return
    
    # ============= PAYMENT & REDEEM CALLBACKS =============
    if call.data == 'buy_key':
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            "💎 *Select Your Plan* 💎\n\n"
            "Choose a subscription plan:\n\n"
            "🎁 *1 Hour Trial* - Free (once per user)\n"
            "📅 *1 Week* - $15\n"
            "📅 *2 Weeks* - $30\n"
            "📅 *1 Month* - $50\n\n"
            "💳 *Payment via CryptoBot*\n"
            f"Supported: {', '.join(SUPPORTED_CURRENCIES)}\n\n"
            "🔑 *Have a free key?* Go back and click 'Redeem Key'",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=plans_menu()
        )
        return
    
    elif call.data == 'redeem_key':
        bot.answer_callback_query(call.id)
        
        # Check if user is already subscribed
        has_sub, key_type, expiry = check_user_subscription(user_id)
        if has_sub:
            bot.answer_callback_query(call.id, "You already have an active subscription!", show_alert=True)
            return
        
        msg = bot.send_message(message.chat.id,
            "🔑 *Redeem Free Key* 🔑\n\n"
            "Please enter your key code:\n\n"
            "Example: `FREE-KEY-ABC123`\n\n"
            "Type `/cancel` to cancel.",
            parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_key_redeem)
        return
    
    elif call.data == 'back_to_main':
        bot.answer_callback_query(call.id)
        has_sub, _, _ = check_user_subscription(user_id)
        if has_sub:
            bot.edit_message_text(
                "🎯 *Main Menu* 🎯\n\nChoose an option:",
                message.chat.id,
                message.message_id,
                parse_mode='Markdown',
                reply_markup=main_menu_after_auth()
            )
        else:
            bot.edit_message_text(
                "🎯 *Welcome to VPX Checker & Sorter PRO* 🎯\n\n"
                "🔑 *Please purchase a key to continue*",
                message.chat.id,
                message.message_id,
                parse_mode='Markdown',
                reply_markup=main_menu()
            )
        return
    
    elif call.data == 'plan_trial':
        bot.answer_callback_query(call.id)
        
        # Check if trial already used
        if check_free_trial_used(user_id):
            bot.edit_message_text(
                "❌ *Trial Already Used*\n\n"
                "You have already used your free trial.\n"
                "Please purchase a subscription plan.",
                message.chat.id,
                message.message_id,
                parse_mode='Markdown',
                reply_markup=plans_menu()
            )
            return
        
        # Activate trial (1 hour = 1/24 days)
        days = 1/24
        activate_key(user_id, "Trial", days, "free_trial", 0, "USD")
        register_free_trial(user_id)
        
        bot.edit_message_text(
            "✅ *TRIAL ACTIVATED!* ✅\n\n"
            "🎁 *Plan:* 1 Hour Trial\n"
            "⏰ *Duration:* 1 Hour\n\n"
            "Enjoy the bot! Use /start to access all features.\n\n"
            "⚠️ *Note:* Trial available only once per user.",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=main_menu_after_auth()
        )
        return
    
    elif call.data.startswith('plan_'):
        plan = call.data.replace('plan_', '')
        bot.answer_callback_query(call.id)
        
        days, price_usd, plan_name = get_plan_info(plan)
        
        # Handle trial separately
        if plan == "trial":
            if check_free_trial_used(user_id):
                bot.edit_message_text(
                    "❌ *Trial Already Used*\n\nYou have already used your free trial.",
                    message.chat.id,
                    message.message_id,
                    parse_mode='Markdown',
                    reply_markup=plans_menu()
                )
                return
            
            # Activate trial (1 hour)
            days = 1/24
            activate_key(user_id, plan, days, "free_trial", 0, "USD")
            register_free_trial(user_id)
            
            bot.edit_message_text(
                f"✅ *Trial Activated!*\n\n"
                f"🎁 {plan_name}\n"
                f"⏰ Duration: 1 Hour\n\n"
                f"Enjoy the bot!",
                message.chat.id,
                message.message_id,
                parse_mode='Markdown',
                reply_markup=main_menu_after_auth()
            )
            return
        
        # Show payment methods for paid plans
        username = message.from_user.username or f"user_{user_id}"
        show_payment_methods(bot, message.chat.id, user_id, username, plan, plan_name, days, price_usd)
        return
    
    elif call.data.startswith('crypto_pay_'):
        parts = call.data.split('_')
        if len(parts) < 5:
            bot.answer_callback_query(call.id, "Invalid payment request", show_alert=True)
            return
        
        plan = parts[2]
        currency = parts[3]
        user_id = int(parts[4])
        
        bot.answer_callback_query(call.id)
        
        days, price_usd, plan_name = get_plan_info(plan)
        
        if price_usd == 0:
            if check_free_trial_used(user_id):
                bot.edit_message_text(
                    "❌ *Trial Already Used*\n\nYou have already used your free trial.",
                    message.chat.id,
                    message.message_id,
                    parse_mode='Markdown'
                )
                return
            
            activate_key(user_id, plan, days, "free_trial", 0, "USD")
            register_free_trial(user_id)
            
            bot.edit_message_text(
                f"✅ *Trial Activated!*\n\n"
                f"🎁 {plan_name}\n"
                f"⏰ Duration: 1 Hour\n\n"
                f"Enjoy the bot!",
                message.chat.id,
                message.message_id,
                parse_mode='Markdown',
                reply_markup=main_menu_after_auth()
            )
            return
        
        # For paid plans, this callback shouldn't be triggered
        bot.edit_message_text(
            "❌ *Invalid Selection*\n\n"
            "Please go back and select your plan again.",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=plans_menu()
        )
        return
    
    elif call.data.startswith('check_payment_'):
        parts = call.data.split('_')
        if len(parts) < 3:
            bot.answer_callback_query(call.id, "Invalid payment check", show_alert=True)
            return
        
        invoice_id = parts[2]
        chat_id = int(parts[3])
        check_payment_status(bot, call, invoice_id, chat_id, activate_key)
        return
    
    # ============= SPOTIFY CHECKER CALLBACKS =============
    elif call.data == 'spotify_checker':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'spotify_checker'}
        bot.send_message(message.chat.id,
            f"🎵 *Spotify Email Checker* 🎵\n\n"
            f"Upload your email/combo list (TXT file)\n\n"
            f"📋 *Format:* Email or email:password (will extract email)\n"
            f"📊 *Max emails:* 50,000\n\n"
            f"⚡ *Features:*\n"
            f"• Checks if email is registered with Spotify\n"
            f"• Multiple speed modes (Safe to Insane)\n"
            f"• Live/Invalid/Unknown results\n"
            f"• ZIP file with all results\n\n"
            f"📤 *Upload your file:*",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data.startswith('spotify_mode_'):
        parts = call.data.split('_')
        mode = int(parts[2])
        user_id = int(parts[3])
        
        bot.answer_callback_query(call.id)
        
        import sys
        main_module = sys.modules['__main__']
        user_state = main_module.USER_STATES.get(user_id, {})
        emails = user_state.get('spotify_emails', [])
        
        run_spotify_checker(bot, call.message.chat.id, emails, mode, user_id, update_user_stats, MAX_WORKERS)
        return
    
    elif call.data.startswith('spotify_stop_'):
        user_id = int(call.data.split('_')[2])
        handle_spotify_stop(bot, call, user_id)
        return
    
    # ============= EMAIL CRACKER CALLBACKS =============
    elif call.data.startswith('cracker_proxyless_'):
        user_id = int(call.data.split('_')[2])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        ask_about_targets(bot, call.message.chat.id, user_id, combos, False, [])
        return

    elif call.data.startswith('cracker_use_proxy_'):
        user_id = int(call.data.split('_')[3])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        USER_STATES[user_id] = {'action': 'cracker_awaiting_proxies', 'combos': combos}
        bot.edit_message_text(
            "🔒 *Proxy Configuration*\n\n"
            "Send proxies in format:\n"
            "`host:port:username:password`\n\n"
            "Or send 'skip' to continue:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode='Markdown'
        )
        return

    elif call.data.startswith('cracker_skip_targets_'):
        user_id = int(call.data.split('_')[3])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        use_proxy = user_state.get('use_proxy', False)
        proxies = user_state.get('proxies', [])
        ask_show_option(bot, call.message.chat.id, user_id, combos, [], use_proxy, proxies)
        return

    elif call.data.startswith('cracker_add_targets_'):
        user_id = int(call.data.split('_')[3])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        use_proxy = user_state.get('use_proxy', False)
        proxies = user_state.get('proxies', [])
        USER_STATES[user_id] = {
            'action': 'cracker_awaiting_targets',
            'combos': combos,
            'use_proxy': use_proxy,
            'proxies': proxies
        }
        bot.edit_message_text(
            "🎯 *Enter target email addresses*\n\n"
            "Send one or more email addresses (comma or new line separated)\n"
            "Or send 'skip' to continue:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode='Markdown'
        )
        return

    elif call.data.startswith('cracker_show_all_'):
        user_id = int(call.data.split('_')[3])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        targets = user_state.get('targets', [])
        use_proxy = user_state.get('use_proxy', False)
        proxies = user_state.get('proxies', [])
        run_email_cracker(bot, call.message.chat.id, combos, targets, True, user_id, use_proxy, proxies, update_user_stats, MAX_WORKERS)
        return

    elif call.data.startswith('cracker_show_hits_'):
        user_id = int(call.data.split('_')[3])
        user_state = USER_STATES.get(user_id, {})
        combos = user_state.get('combos', [])
        targets = user_state.get('targets', [])
        use_proxy = user_state.get('use_proxy', False)
        proxies = user_state.get('proxies', [])
        run_email_cracker(bot, call.message.chat.id, combos, targets, False, user_id, use_proxy, proxies, update_user_stats, MAX_WORKERS)
        return

    elif call.data.startswith('cracker_stop_'):
        user_id = int(call.data.split('_')[2])
        handle_cracker_stop(bot, call, user_id)
        return
    
    # ============= WEBMAIL SORTER CALLBACKS =============
    elif call.data == 'webmail_sorter':
        bot.answer_callback_query(call.id)
        keyboard = types.InlineKeyboardMarkup(row_width=2)
        keyboard.add(
            types.InlineKeyboardButton("🎯 Target Domain", callback_data='webmail_target'),
            types.InlineKeyboardButton("📁 All Domains (ZIP)", callback_data='webmail_all')
        )
        bot.edit_message_text(
            "📧 *Webmail Domain Sorter* 📧\n\n"
            "Choose how you want to sort your emails:\n\n"
            "🎯 *Target Domain* - Extract emails containing a specific domain or keyword\n"
            "   Example: `charter.com`, `.us`, `.rr.com`, `@gmail.com`\n\n"
            "📁 *All Domains* - Create ZIP file with separate files for each domain\n\n"
            "*Choose an option:*",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=keyboard
        )
        return

    elif call.data == 'webmail_target':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'webmail_target'}
        bot.send_message(message.chat.id,
            "🎯 *Enter target domain or keyword*\n\n"
            "Examples:\n"
            "• `charter.com` - exact domain\n"
            "• `.us` - all .us domains\n"
            "• `.rr.com` - all rr.com domains (like rr.com, twcny.rr.com, etc.)\n"
            "• `@gmail.com` - all gmail addresses\n\n"
            "Send the domain/keyword now:",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_webmail_target_input)
        return

    elif call.data == 'webmail_all':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'webmail_all'}
        bot.send_message(message.chat.id,
            "📁 *All Domains Extraction*\n\n"
            "Upload your email/combo list (TXT file)\n\n"
            "✅ *Result:* ZIP file with:\n"
            "• Separate .txt file for each domain\n"
            "• summary.txt with statistics\n"
            "• unknown_domains.txt for invalid emails\n\n"
            "📤 *Upload your file:*",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    # ============= REGULAR CALLBACKS =============
    elif call.data == 'my_stats':
        bot.answer_callback_query(call.id)
        has_sub, key_type, expiry = check_user_subscription(user_id)
        stats = get_user_stats(user_id)
        
        if has_sub:
            days_left = (datetime.fromisoformat(expiry) - datetime.now()).days if expiry else 0
            
            stats_text = "📊 *Your Statistics*\n\n"
            stats_text += f"✅ *Subscription:* Active ({key_type})\n"
            stats_text += f"📅 *Expires:* {expiry} ({days_left} days left)\n"
            stats_text += f"🔍 *MX Checks:* {stats[0] if stats else 0:,}\n"
            stats_text += f"🔐 *Combo Checks:* {stats[2] if stats else 0:,}\n"
            stats_text += f"🔓 *Cracker Checks:* {stats[3] if stats else 0:,}\n"
            stats_text += f"🎵 *Spotify Checks:* {stats[4] if stats else 0:,}\n"
            stats_text += f"📂 *Total Sorts:* {stats[1] if stats else 0:,}\n"
            stats_text += f"⏱️ *Last Active:* {datetime.fromisoformat(stats[5]).strftime('%Y-%m-%d %H:%M') if stats and stats[5] else 'Never'}\n"
            stats_text += f"\n⚡ *Speed:* {MAX_WORKERS}x parallel threads"
        else:
            stats_text = "❌ *No active subscription*\n\nPlease purchase a key to use the bot."
        
        bot.edit_message_text(stats_text, message.chat.id, message.message_id, parse_mode='Markdown', reply_markup=main_menu_after_auth())
        return
    
    elif call.data == 'office365_checker':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'office365_checker'}
        bot.send_message(message.chat.id, 
            f"📧 *Office365 Checker*\n\n"
            f"Upload your email list (TXT file, max 25,000 emails)\n\n"
            f"⚡ *Speed:* {MAX_WORKERS}x parallel threads",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data == 'combo_checker':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'combo_checker'}
        bot.send_message(message.chat.id, 
            f"🔐 *O365 Combo Checker*\n\n"
            f"Upload your combo list (TXT file with email:pass format, max 15,000 combos)\n\n"
            f"📋 *Format:* `email:password`\n\n"
            f"⚡ *Speed:* {MAX_WORKERS}x parallel threads",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data == 'country_sorter':
        bot.answer_callback_query(call.id)
        keyboard = types.InlineKeyboardMarkup(row_width=2)
        keyboard.add(
            types.InlineKeyboardButton("🌍 Sort All Countries (ZIP)", callback_data='sort_all_countries'),
            types.InlineKeyboardButton("🎯 Extract Specific Country", callback_data='sort_unique_country')
        )
        bot.edit_message_text(
            "📍 *Country Sorting Options*\n\n"
            "🌍 *Sort All Countries* - Create ZIP with separate files for each country\n"
            "🎯 *Extract Specific Country* - Get emails from one country only\n\n"
            "*Choose an option:*",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=keyboard
        )
        return
    
    elif call.data == 'email_cracker':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'email_cracker'}
        bot.send_message(message.chat.id, 
            f"🔓 *Email Cracker* 🔓\n\n"
            f"Upload your combo list (TXT file with email:pass format, max 10,000 combos)\n\n"
            f"📋 *Format:* `email:password`\n\n"
            f"⚡ *Speed:* 300x parallel threads\n\n"
            f"🌍 *Country Detection:* WHOIS + TLD\n\n"
            f"📤 *Output:* Valid.txt + Countries.zip",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data == 'sort_all_countries':
        bot.answer_callback_query(call.id)
        USER_STATES[user_id] = {'action': 'country_sort', 'sort_type': 'all'}
        bot.send_message(message.chat.id,
            "📧 Upload your email/combo list (TXT file)\n\n"
            "✅ *Result:* ZIP file with separate files for each country\n"
            "🌍 *Method:* TLD detection + WHOIS verification",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data == 'sort_unique_country':
        bot.answer_callback_query(call.id)
        from country_sorter import COUNTRY_TLDS
        keyboard = types.InlineKeyboardMarkup(row_width=2)
        popular = ['Australia', 'USA', 'UK', 'France', 'Germany', 'Japan', 'Brazil', 'Canada', 'Italy', 'Spain']
        for i in range(0, len(popular), 2):
            row = []
            if i < len(popular):
                row.append(types.InlineKeyboardButton(popular[i], callback_data=f'select_country_{popular[i]}'))
            if i+1 < len(popular):
                row.append(types.InlineKeyboardButton(popular[i+1], callback_data=f'select_country_{popular[i+1]}'))
            keyboard.add(*row)
        keyboard.add(types.InlineKeyboardButton("🔍 Custom Country", callback_data='custom_country'))
        keyboard.add(types.InlineKeyboardButton("🔙 Back", callback_data='country_sorter'))
        bot.edit_message_text(
            "🌍 *Select country to extract:*",
            message.chat.id,
            message.message_id,
            parse_mode='Markdown',
            reply_markup=keyboard)
        return
    
    elif call.data.startswith('select_country_'):
        country = call.data.replace('select_country_', '')
        USER_STATES[user_id] = {'action': 'country_sort', 'sort_type': 'unique', 'target_country': country}
        bot.answer_callback_query(call.id)
        bot.send_message(message.chat.id,
            f"📧 Upload your email/combo list to extract *{country}* emails\n\n"
            f"🌍 *Method:* TLD detection + WHOIS verification",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_file)
        return
    
    elif call.data == 'custom_country':
        bot.answer_callback_query(call.id)
        bot.send_message(message.chat.id,
            "🌍 *Enter country name:*\n\n"
            "Examples: `Switzerland`, `New Zealand`, `South Korea`\n\n"
            "Send the country name as a message.",
            parse_mode='Markdown')
        bot.register_next_step_handler(message, process_custom_country)
        return


def process_custom_country(message):
    """Process custom country input"""
    country = message.text.strip()
    user_id = message.from_user.id
    USER_STATES[user_id] = {'action': 'country_sort', 'sort_type': 'unique', 'target_country': country}
    bot.send_message(message.chat.id,
        f"📧 Upload your email/combo list to extract *{country}* emails\n\n"
        f"🌍 *Method:* TLD detection + WHOIS verification",
        parse_mode='Markdown')
    bot.register_next_step_handler(message, process_file)


def process_webmail_target_input(message):
    """Process target domain input from user"""
    target_domain = message.text.strip()
    user_id = message.from_user.id
    
    if not target_domain:
        bot.send_message(message.chat.id, "❌ Please enter a valid domain or keyword")
        return
    
    USER_STATES[user_id] = {'action': 'webmail_target_process', 'target_domain': target_domain}
    bot.send_message(message.chat.id,
        f"🎯 *Target Domain:* `{target_domain}`\n\n"
        f"Upload your email/combo list (TXT file)\n\n"
        f"*Result:* TXT file with all lines containing `{target_domain}`\n\n"
        f"📤 *Upload your file:*",
        parse_mode='Markdown')
    bot.register_next_step_handler(message, process_file)


def process_file(message):
    """Process uploaded file"""
    user_id = message.from_user.id
    
    # Check subscription
    has_sub, _, _ = check_user_subscription(user_id)
    if not has_sub:
        bot.send_message(message.chat.id, "❌ *Subscription Expired!*\n\nPlease purchase a key to continue.", parse_mode='Markdown')
        return
    
    if not message.document or not message.document.file_name.endswith('.txt'):
        bot.send_message(message.chat.id, "❌ Please upload a valid TXT file")
        return
    
    # Download file
    file_info = bot.get_file(message.document.file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    user_state = USER_STATES.get(user_id, {})
    action = user_state.get('action')
    
    try:
        file_content = downloaded_file.decode('utf-8', errors='ignore')
        
        # Office365 Checker
        if action == 'office365_checker':
            emails = [line.strip() for line in file_content.splitlines() if line.strip() and '@' in line]
            if len(emails) > 25000:
                bot.send_message(message.chat.id, "❌ Too many emails! Maximum 25,000 allowed.")
                return
            if len(emails) == 0:
                bot.send_message(message.chat.id, "❌ No valid emails found in the file")
                return
            process_office365_check(message.chat.id, emails, user_id)
        
        # Combo Checker
        elif action == 'combo_checker':
            combos = []
            for line in file_content.splitlines():
                line = line.strip()
                if line and ':' in line and '@' in line.split(':')[0]:
                    combos.append(line)
            if len(combos) > 15000:
                bot.send_message(message.chat.id, "❌ Too many combos! Maximum 15,000 allowed.")
                return
            if len(combos) == 0:
                bot.send_message(message.chat.id, "❌ No valid combos found in the file (Format: email:password)")
                return
            process_combo_check(message.chat.id, combos, user_id)
        
        # Email Cracker
        elif action == 'email_cracker':
            combos = []
            for line in file_content.splitlines():
                line = line.strip()
                if line and ':' in line and '@' in line.split(':')[0]:
                    combos.append(line)
            if len(combos) > MAX_EMAIL_CRACKER_COMBOS:
                bot.send_message(message.chat.id, f"❌ Too many combos! Maximum {MAX_EMAIL_CRACKER_COMBOS:,} allowed.")
                return
            if len(combos) == 0:
                bot.send_message(message.chat.id, "❌ No valid combos found in the file (Format: email:password)")
                return
            USER_STATES[user_id] = {'combos': combos}
            keyboard = types.InlineKeyboardMarkup(row_width=2)
            keyboard.add(
                types.InlineKeyboardButton("🚀 ProxyLess (Faster)", callback_data=f'cracker_proxyless_{user_id}'),
                types.InlineKeyboardButton("🔒 Use Proxy", callback_data=f'cracker_use_proxy_{user_id}')
            )
            bot.send_message(message.chat.id,
                f"🔓 *Email Cracker Configuration* 🔓\n\n"
                f"📊 Total combos: `{len(combos):,}`\n\n"
                f"🔌 *Proxy Settings:*\n"
                f"• ProxyLess: Faster (recommended)\n"
                f"• Use Proxy: Slower, for anonymity\n\n"
                f"*Choose an option:*",
                parse_mode='Markdown',
                reply_markup=keyboard)
        
        # Spotify Checker
        elif action == 'spotify_checker':
            # Parse emails (supports both plain email and email:pass)
            emails = []
            for line in file_content.splitlines():
                line = line.strip()
                if not line:
                    continue
                if ':' in line:
                    email = line.split(':')[0].strip()
                    if '@' in email:
                        emails.append(email)
                elif '@' in line:
                    emails.append(line)
            
            if len(emails) > 50000:
                bot.send_message(message.chat.id, "❌ Too many emails! Maximum 50,000 allowed.")
                return
            
            if len(emails) == 0:
                bot.send_message(message.chat.id, "❌ No valid emails found in the file")
                return
            
            # Store emails and show mode selection
            USER_STATES[user_id] = {'spotify_emails': emails}
            
            keyboard = types.InlineKeyboardMarkup(row_width=2)
            keyboard.add(
                types.InlineKeyboardButton("🚀 Insane Mode (10 threads)", callback_data=f'spotify_mode_4_{user_id}'),
                types.InlineKeyboardButton("⚡ Fast Mode (5 threads)", callback_data=f'spotify_mode_3_{user_id}'),
                types.InlineKeyboardButton("⚖️ Balanced Mode (3 threads)", callback_data=f'spotify_mode_2_{user_id}'),
                types.InlineKeyboardButton("🐢 Safe Mode (1 thread)", callback_data=f'spotify_mode_1_{user_id}')
            )
            
            bot.send_message(message.chat.id,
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
            return
        
        # Country Sort
        elif action == 'country_sort':
            sort_type = user_state.get('sort_type', 'all')
            target_country = user_state.get('target_country', '')
            process_country_sort_bot(message.chat.id, file_content, sort_type, target_country, user_id)
        
        # Webmail Target Process
        elif action == 'webmail_target_process':
            target_domain = user_state.get('target_domain', '')
            process_webmail_target_bot(message.chat.id, file_content, target_domain, user_id)
        
        # Webmail All Domains
        elif action == 'webmail_all':
            process_webmail_all_bot(message.chat.id, file_content, user_id)
        
        else:
            bot.send_message(message.chat.id, "❌ Invalid action. Please start over with /start")
    
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Error processing file: {str(e)}")


def process_office365_check(chat_id, emails, user_id):
    """Process Office365 checker"""
    from office365_checker import process_office365_check_parallel
    
    total = len(emails)
    
    progress_msg = bot.send_message(chat_id,
        f"⚡ *Office365 Checker Active* ⚡\n\n"
        f"📊 Total: `{total:,}`\n"
        f"⚡ Threads: `{MAX_WORKERS}`\n\n"
        f"`[░░░░░░░░░░░░░░░░░░░░]` 0%\n\n"
        f"✅ Valid: 0  •  ❌ Invalid: 0\n\n"
        f"⏱️ 0s  •  ⚡️ 0 acc/s",
        parse_mode='Markdown')
    
    start_time = time.time()
    
    def update_progress(completed, total, valid_count):
        progress = completed / total
        bar_length = 20
        filled = int(bar_length * progress)
        bar = '█' * filled + '░' * (bar_length - filled)
        elapsed = int(time.time() - start_time)
        speed = completed / elapsed if elapsed > 0 else 0
        try:
            bot.edit_message_text(
                f"⚡ *Office365 Checker Active* ⚡\n\n"
                f"📊 Total: `{total:,}`\n"
                f"⚡ Threads: `{MAX_WORKERS}`\n\n"
                f"`[{bar}]` {int(progress * 100)}%\n\n"
                f"✅ Valid: `{valid_count:,}`  •  ❌ Invalid: `{completed - valid_count:,}`\n\n"
                f"⏱️ {elapsed}s  •  ⚡️ {speed:.1f} acc/s",
                chat_id,
                progress_msg.message_id,
                parse_mode='Markdown'
            )
        except:
            pass
    
    valid_office365 = process_office365_check_parallel(emails, update_progress, MAX_WORKERS)
    update_user_stats(user_id, 'check')
    
    if valid_office365:
        output_file = f"office365_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(valid_office365))
        with open(output_file, 'rb') as f:
            bot.send_document(chat_id, f,
                caption=f"✅ *Office365 Results*\n\n"
                       f"📊 Total: `{total:,}`\n"
                       f"✅ Found: `{len(valid_office365):,}`\n"
                       f"📈 Success Rate: `{(len(valid_office365)/total*100):.1f}%`",
                parse_mode='Markdown')
        os.remove(output_file)
    else:
        bot.send_message(chat_id, "❌ *No Office365 emails found*", parse_mode='Markdown')


def process_combo_check(chat_id, combos, user_id):
    """Process combo checker"""
    from combo_checker import process_combo_checker_parallel
    
    total = len(combos)
    
    progress_msg = bot.send_message(chat_id,
        f"🔐 *O365 Combo Checker Active* 🔐\n\n"
        f"📊 Total combos: `{total:,}`\n"
        f"⚡ Threads: `{MAX_WORKERS}`\n\n"
        f"`[░░░░░░░░░░░░░░░░░░░░]` 0%\n\n"
        f"✅ Valid: 0  •  📧 Webmail: 0  •  ❌ Invalid: 0\n\n"
        f"⏱️ 0s  •  ⚡️ 0 acc/s",
        parse_mode='Markdown')
    
    start_time = time.time()
    
    def update_progress(completed, total, valid_count, skipped_count, invalid_count):
        progress = completed / total
        bar_length = 20
        filled = int(bar_length * progress)
        bar = '█' * filled + '░' * (bar_length - filled)
        elapsed = int(time.time() - start_time)
        speed = completed / elapsed if elapsed > 0 else 0
        try:
            bot.edit_message_text(
                f"🔐 *O365 Combo Checker Active* 🔐\n\n"
                f"📊 Total combos: `{total:,}`\n"
                f"⚡ Threads: `{MAX_WORKERS}`\n\n"
                f"`[{bar}]` {int(progress * 100)}%\n\n"
                f"✅ Valid: `{valid_count:,}`  •  📧 Webmail: `{skipped_count:,}`  •  ❌ Invalid: `{invalid_count:,}`\n\n"
                f"⏱️ {elapsed}s  •  ⚡️ {speed:.1f} acc/s",
                chat_id,
                progress_msg.message_id,
                parse_mode='Markdown'
            )
        except:
            pass
    
    valid_office365, skipped_webmail, invalid_mx = process_combo_checker_parallel(combos, update_progress, MAX_WORKERS)
    update_user_stats(user_id, 'combo')
    
    if valid_office365:
        output_file = f"o365_combos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(valid_office365))
        with open(output_file, 'rb') as f:
            business_checked = total - skipped_webmail
            success_rate = (len(valid_office365) / business_checked * 100) if business_checked > 0 else 0
            bot.send_document(chat_id, f,
                caption=f"✅ *O365 Combo Checker Results*\n\n"
                       f"📊 Total combos: `{total:,}`\n"
                       f"📧 Webmail skipped: `{skipped_webmail:,}`\n"
                       f"✅ Valid O365 combos: `{len(valid_office365):,}`\n"
                       f"📈 Success rate: `{success_rate:.1f}%`",
                parse_mode='Markdown')
        os.remove(output_file)
    else:
        bot.send_message(chat_id, "❌ *No Office365 combos found*", parse_mode='Markdown')


def process_country_sort_bot(chat_id, file_content, sort_type, target_country, user_id):
    """Process country sorting for bot"""
    from country_sorter import process_file_for_country_sort, create_country_zip_from_results
    
    status_msg = bot.send_message(chat_id, "🌍 *Processing countries...*", parse_mode='Markdown')
    
    def progress_callback(completed, total, countries_found):
        try:
            bot.edit_message_text(
                f"🌍 *Processing countries...*\n\n"
                f"📊 Progress: `{completed}/{total}`\n"
                f"🌐 Countries found: `{countries_found}`",
                chat_id,
                status_msg.message_id,
                parse_mode='Markdown'
            )
        except:
            pass
    
    result, country_dict, unknown = process_file_for_country_sort(
        file_content,
        sort_type=sort_type,
        target_country=target_country,
        use_whois=True,
        progress_callback=progress_callback
    )
    
    update_user_stats(user_id, 'sort')
    
    if sort_type == 'unique' and target_country:
        if result:
            output_file = f"{target_country.lower().replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(result))
            with open(output_file, 'rb') as f:
                bot.send_document(chat_id, f,
                    caption=f"✅ *{target_country} Extracted*\n\n"
                           f"📊 Found: `{len(result):,}` emails\n"
                           f"🌍 *Method:* TLD detection + WHOIS verification",
                    parse_mode='Markdown')
            os.remove(output_file)
        else:
            bot.send_message(chat_id, f"❌ *No emails found from {target_country}*", parse_mode='Markdown')
    else:
        if country_dict:
            zip_path = create_country_zip_from_results(country_dict, unknown)
            with open(zip_path, 'rb') as f:
                total = sum(len(emails) for emails in country_dict.values()) + len(unknown)
                bot.send_document(chat_id, f,
                    caption=f"✅ *Country Sort Complete*\n\n"
                           f"📊 Total emails: `{total:,}`\n"
                           f"🌍 Countries found: `{len([c for c in country_dict if c != 'Unknown'])}`\n"
                           f"📁 *ZIP contains:*\n"
                           f"• Separate file for each country\n"
                           f"• unknown_countries.txt\n"
                           f"• summary.txt with statistics\n\n"
                           f"🌍 *Method:* TLD detection + WHOIS verification",
                    parse_mode='Markdown')
            os.remove(zip_path)
        else:
            bot.send_message(chat_id, "❌ *No valid emails found*", parse_mode='Markdown')
    
    bot.delete_message(chat_id, status_msg.message_id)


def process_webmail_target_bot(chat_id, file_content, target_domain, user_id):
    """Process webmail target filtering"""
    from webmail_sorter import process_file_for_webmail_sort
    
    status_msg = bot.send_message(chat_id, f"📧 *Filtering for `{target_domain}`...*", parse_mode='Markdown')
    
    output_file, zip_path, domain_dict = process_file_for_webmail_sort(
        file_content,
        sort_type='target',
        target_domain=target_domain
    )
    
    update_user_stats(user_id, 'sort')
    
    if output_file:
        with open(output_file, 'rb') as f:
            line_count = sum(1 for _ in open(output_file, 'r', encoding='utf-8'))
            bot.send_document(chat_id, f,
                caption=f"✅ *Target Domain Results*\n\n"
                       f"🎯 Domain/Keyword: `{target_domain}`\n"
                       f"📊 Found: `{line_count}` lines\n\n"
                       f"📌 *File contains all lines matching your target*",
                parse_mode='Markdown')
        os.remove(output_file)
    else:
        bot.send_message(chat_id, 
            f"❌ *No results found for* `{target_domain}`\n\n"
            f"Try a different keyword or check your file format.",
            parse_mode='Markdown')
    
    bot.delete_message(chat_id, status_msg.message_id)


def process_webmail_all_bot(chat_id, file_content, user_id):
    """Process all domains extraction"""
    from webmail_sorter import process_file_for_webmail_sort, get_domain_statistics
    
    status_msg = bot.send_message(chat_id, "📧 *Extracting all domains...*", parse_mode='Markdown')
    
    output_file, zip_path, domain_dict = process_file_for_webmail_sort(
        file_content,
        sort_type='all'
    )
    
    update_user_stats(user_id, 'sort')
    
    if zip_path:
        stats = get_domain_statistics(domain_dict)
        
        with open(zip_path, 'rb') as f:
            bot.send_document(chat_id, f,
                caption=f"✅ *Domain Extraction Complete*\n\n"
                       f"📊 Total entries: `{stats['total_entries']:,}`\n"
                       f"🌐 Unique domains: `{stats['total_domains']:,}`\n\n"
                       f"📧 Webmail domains: `{stats['domain_types']['webmail']:,}`\n"
                       f"🏢 Business domains: `{stats['domain_types']['business']:,}`\n"
                       f"❓ Unknown: `{stats['domain_types']['unknown']:,}`\n\n"
                       f"📁 *ZIP contains:*\n"
                       f"• Separate file for each domain\n"
                       f"• summary.txt with statistics\n"
                       f"• unknown_domains.txt",
                parse_mode='Markdown')
        os.remove(zip_path)
    else:
        bot.send_message(chat_id, 
            "❌ *No valid emails found*\n\n"
            "Make sure your file contains email addresses or email:pass format.",
            parse_mode='Markdown')
    
    bot.delete_message(chat_id, status_msg.message_id)


# ============= EMAIL CRACKER MESSAGE HANDLERS =============

@bot.message_handler(func=lambda message: USER_STATES.get(message.from_user.id, {}).get('action') == 'cracker_awaiting_proxies')
def handle_proxy_input_message(message):
    user_id = message.from_user.id
    user_state = USER_STATES.get(user_id, {})
    combos = user_state.get('combos', [])
    handle_proxy_input(bot, message, user_id, combos)


@bot.message_handler(func=lambda message: USER_STATES.get(message.from_user.id, {}).get('action') == 'cracker_awaiting_targets')
def handle_targets_input_message(message):
    user_id = message.from_user.id
    user_state = USER_STATES.get(user_id, {})
    combos = user_state.get('combos', [])
    use_proxy = user_state.get('use_proxy', False)
    proxies = user_state.get('proxies', [])
    handle_targets_input(bot, message, user_id, combos, use_proxy, proxies)


@bot.message_handler(func=lambda message: True)
def handle_unknown(message):
    """Handle unknown messages"""
    bot.send_message(message.chat.id, 
        "❓ *Unknown command*\n\nPlease use /start to begin using the bot.",
        parse_mode='Markdown')


# ============= START BOT =============

def start_bot():
    """Start the bot with retry logic"""
    retry_count = 0
    max_retries = 5
    
    print("=" * 50)
    print("🤖 VPX Checker & Sorter PRO Bot")
    print("=" * 50)
    print("✅ Database initialized")
    print("✅ Payment system initialized")
    print("✅ Payment monitor started")
    print("✅ Key redemption system loaded")
    print(f"⚡ Parallel threads: {MAX_WORKERS}")
    print(f"🔓 Email Cracker: Integrated (max {MAX_EMAIL_CRACKER_COMBOS} combos)")
    print(f"🌍 Country Sorter: WHOIS enabled")
    print(f"📧 Webmail Sorter: Domain extraction enabled")
    print(f"🎵 Spotify Checker: Email validation enabled")
    print(f"💳 Payment: CryptoBot with {', '.join(SUPPORTED_CURRENCIES)}")
    print("-" * 50)
    
    while retry_count < max_retries:
        try:
            bot_info = bot.get_me()
            print(f"✅ Bot connected successfully!")
            print(f"📱 Bot username: @{bot_info.username}")
            print(f"🆔 Bot ID: {bot_info.id}")
            print("-" * 50)
            print("Bot is now running and listening for commands...")
            print("Press Ctrl+C to stop the bot")
            print("-" * 50)
            
            bot.polling(none_stop=True, interval=1, timeout=30)
            break
            
        except Exception as e:
            retry_count += 1
            print(f"❌ Error (attempt {retry_count}/{max_retries}): {e}")
            if retry_count < max_retries:
                wait_time = 5 * retry_count
                print(f"Waiting {wait_time} seconds before retry...")
                time.sleep(wait_time)
            else:
                print("❌ Max retries reached. Please check your configuration.")
                print("Make sure BOT_TOKEN is correct in the script.")


if __name__ == "__main__":
    start_bot()