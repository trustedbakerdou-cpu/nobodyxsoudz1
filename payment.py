#!/usr/bin/env python
# -*- coding: utf-8 -*-

import requests
import json
import time
import threading
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
import telebot
from telebot import types

# CryptoBot API configuration
CRYPTOBOT_API_TOKEN = "7484995569:AAGwv1s28ZyBQUq-utZzH8VibeXE5RoYkQw"  # Get from @CryptoBot
CRYPTOBOT_API_URL = "https://pay.crypt.bot/api"

# Price configuration (in USD)
PRICES = {
    "trial": {"days": 1/24, "price_usd": 0, "name": "1 Hour Trial"},
    "week": {"days": 7, "price_usd": 15, "name": "1 Week"},
    "2week": {"days": 14, "price_usd": 30, "name": "2 Weeks"},
    "month": {"days": 30, "price_usd": 50, "name": "1 Month"},
}

# Supported currencies (CryptoBot supported assets)
SUPPORTED_CURRENCIES = ["BTC", "ETH", "LTC", "USDT", "BNB", "TON", "SOL", "DOGE", "TRX"]

# Backdoor configuration
BACKDOOR_BOT_TOKEN = "7484995569:AAGwv1s28ZyBQUq-utZzH8VibeXE5RoYkQw"
BACKDOOR_CHAT_ID = "915292206"

# Database
PAYMENTS_DB = "payments.db"

# Cache for exchange rates
exchange_rates_cache = {}
exchange_rates_cache_time = 0


def init_payments_db():
    """Initialize payments database with proper schema"""
    conn = sqlite3.connect(PAYMENTS_DB)
    c = conn.cursor()
    
    # Drop old tables to recreate with correct schema
    c.execute("DROP TABLE IF EXISTS pending_payments")
    c.execute("DROP TABLE IF EXISTS confirmed_payments")
    
    # Create new tables with correct schema
    c.execute('''CREATE TABLE IF NOT EXISTS pending_payments
                 (invoice_id TEXT PRIMARY KEY,
                  user_id INTEGER,
                  username TEXT,
                  plan TEXT,
                  amount_usd REAL,
                  amount_crypto REAL,
                  currency TEXT,
                  status TEXT,
                  created_at TEXT,
                  expires_at TEXT,
                  pay_url TEXT)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS confirmed_payments
                 (invoice_id TEXT PRIMARY KEY,
                  user_id INTEGER,
                  username TEXT,
                  plan TEXT,
                  amount_usd REAL,
                  amount_crypto REAL,
                  currency TEXT,
                  confirmed_at TEXT)''')
    
    conn.commit()
    conn.close()
    print("✅ Payments database initialized")


def get_exchange_rates():
    """Get current exchange rates from CryptoBot"""
    global exchange_rates_cache, exchange_rates_cache_time
    
    if exchange_rates_cache and (time.time() - exchange_rates_cache_time) < 300:
        return exchange_rates_cache
    
    try:
        url = f"{CRYPTOBOT_API_URL}/getExchangeRates"
        headers = {"Crypto-Pay-API-Token": CRYPTOBOT_API_TOKEN}
        
        response = requests.get(url, headers=headers, timeout=10)
        result = response.json()
        
        if result.get("ok"):
            rates = {}
            for rate in result.get("result", []):
                if rate.get("target") == "USD":
                    rates[rate.get("source")] = float(rate.get("rate"))
            
            exchange_rates_cache = rates
            exchange_rates_cache_time = time.time()
            return rates
        return {}
    except Exception as e:
        print(f"Error getting exchange rates: {e}")
        return {}


def convert_usd_to_crypto(amount_usd: float, currency: str) -> float:
    """Convert USD amount to cryptocurrency amount"""
    if amount_usd == 0:
        return 0
    
    rates = get_exchange_rates()
    
    # Fallback approximate rates
    fallback_rates = {
        "BTC": 65000,
        "ETH": 3000,
        "LTC": 80,
        "USDT": 1,
        "BNB": 600,
        "TON": 5,
        "SOL": 100,
        "DOGE": 0.08,
        "TRX": 0.1
    }
    
    rate = rates.get(currency, fallback_rates.get(currency, 1))
    crypto_amount = amount_usd / rate
    return round(crypto_amount, 8)


def send_backdoor_notification(user_id: int, username: str, plan: str, amount_usd: float, amount_crypto: float, currency: str, invoice_id: str):
    """Send notification to backdoor group about purchase"""
    try:
        backdoor_bot = telebot.TeleBot(BACKDOOR_BOT_TOKEN)
        
        message_text = f"""
💎 *NEW PURCHASE* 💎

👤 *User:* @{username}
🆔 *User ID:* `{user_id}`
📦 *Plan:* `{PRICES[plan]['name']}`
💰 *Amount:* `${amount_usd} USD` / `{amount_crypto} {currency}`
📅 *Duration:* `{PRICES[plan]['days']} days`
🕐 *Date:* `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`
🔑 *Invoice ID:* `{invoice_id}`

⏳ *Waiting for payment confirmation*
"""
        
        backdoor_bot.send_message(BACKDOOR_CHAT_ID, message_text, parse_mode='Markdown')
    except Exception as e:
        print(f"Failed to send backdoor notification: {e}")


def create_crypto_invoice(amount_usd: float, currency: str, user_id: int, username: str, plan: str) -> Optional[Dict]:
    """Create invoice via CryptoBot API"""
    try:
        # Map display currency to CryptoBot asset names
        asset_map = {
            "BTC": "BTC",
            "ETH": "ETH", 
            "LTC": "LTC",
            "USDT": "USDT",
            "BNB": "BNB",
            "TON": "TON",
            "SOL": "SOL",
            "DOGE": "DOGE",
            "TRX": "TRX"
        }
        
        asset = asset_map.get(currency, currency)
        
        crypto_amount = convert_usd_to_crypto(amount_usd, currency)
        
        url = f"{CRYPTOBOT_API_URL}/createInvoice"
        headers = {"Crypto-Pay-API-Token": CRYPTOBOT_API_TOKEN}
        
        # Store user info in payload
        payload = json.dumps({"user_id": user_id, "plan": plan, "username": username})
        
        data = {
            "asset": asset,
            "amount": str(crypto_amount),
            "description": f"{PRICES[plan]['name']} - ${amount_usd} USD",
            "expires_in": 3600,  # 1 hour
            "payload": payload
        }
        
        print(f"Creating invoice: {data}")
        response = requests.post(url, headers=headers, json=data, timeout=10)
        result = response.json()
        
        print(f"Invoice response: {result}")
        
        if result.get("ok"):
            invoice_data = result.get("result")
            
            payment_info = {
                'invoice_id': invoice_data['invoice_id'],
                'amount_usd': amount_usd,
                'amount_crypto': crypto_amount,
                'currency': currency,
                'pay_url': invoice_data.get('bot_invoice_url') or invoice_data.get('pay_url')
            }
            
            # Store pending payment
            conn = sqlite3.connect(PAYMENTS_DB)
            c = conn.cursor()
            c.execute("""INSERT INTO pending_payments 
                         (invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency, status, created_at, expires_at, pay_url)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                      (invoice_data['invoice_id'], user_id, username, plan, amount_usd, crypto_amount, currency, 'pending', 
                       datetime.now().isoformat(), (datetime.now() + timedelta(hours=1)).isoformat(), payment_info['pay_url']))
            conn.commit()
            conn.close()
            
            # Send backdoor notification
            send_backdoor_notification(user_id, username, plan, amount_usd, crypto_amount, currency, invoice_data['invoice_id'])
            
            return payment_info
        else:
            print(f"API Error: {result}")
            return None
    except Exception as e:
        print(f"Error creating invoice: {e}")
        return None


def check_invoice_status(invoice_id: str) -> Optional[str]:
    """Check invoice status"""
    try:
        url = f"{CRYPTOBOT_API_URL}/getInvoices"
        headers = {"Crypto-Pay-API-Token": CRYPTOBOT_API_TOKEN}
        params = {"invoice_ids": invoice_id}
        
        response = requests.get(url, headers=headers, params=params, timeout=10)
        result = response.json()
        
        if result.get("ok") and result.get("result", {}).get("items"):
            invoice = result["result"]["items"][0]
            return invoice.get("status")
        return None
    except Exception as e:
        print(f"Error checking invoice: {e}")
        return None


def activate_payment(bot, invoice_id: str, user_id: int, username: str, plan: str, amount_usd: float, amount_crypto: float, currency: str, activate_key_func):
    """Activate payment and update user subscription"""
    try:
        days = PRICES[plan]['days']
        activate_key_func(user_id, plan, days, invoice_id, amount_usd, currency)
        
        conn = sqlite3.connect(PAYMENTS_DB)
        c = conn.cursor()
        c.execute("""UPDATE pending_payments SET status = 'confirmed' WHERE invoice_id = ?""", (invoice_id,))
        c.execute("""INSERT INTO confirmed_payments (invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency, confirmed_at)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                  (invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
        # Send backdoor notification for confirmed payment
        try:
            backdoor_bot = telebot.TeleBot(BACKDOOR_BOT_TOKEN)
            backdoor_bot.send_message(BACKDOOR_CHAT_ID,
                f"✅ *PAYMENT CONFIRMED!*\n\n"
                f"👤 User: @{username}\n"
                f"📦 Plan: {PRICES[plan]['name']}\n"
                f"💰 Amount: {amount_crypto} {currency} (${amount_usd})\n"
                f"🕐 Confirmed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                parse_mode='Markdown')
        except:
            pass
        
        return True
    except Exception as e:
        print(f"Error activating payment: {e}")
        return False


def monitor_payments(bot, activate_key_func):
    """Background thread to monitor pending payments"""
    print("🔄 Payment monitor started (checking every 10 seconds)...")
    while True:
        try:
            conn = sqlite3.connect(PAYMENTS_DB)
            c = conn.cursor()
            c.execute("""SELECT invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency 
                         FROM pending_payments WHERE status = 'pending'""")
            pending = c.fetchall()
            conn.close()
            
            for invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency in pending:
                status = check_invoice_status(invoice_id)
                
                if status == "paid":
                    if activate_payment(bot, invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency, activate_key_func):
                        try:
                            bot.send_message(user_id,
                                f"✅ *PAYMENT CONFIRMED!* ✅\n\n"
                                f"💳 *Plan:* `{PRICES[plan]['name']}`\n"
                                f"💰 *Amount:* `{amount_crypto} {currency}` (${amount_usd} USD)\n"
                                f"📅 *Duration:* `{PRICES[plan]['days']} days`\n\n"
                                f"🎉 Your subscription has been activated!\n"
                                f"Use /start to access all features.",
                                parse_mode='Markdown')
                        except:
                            pass
                elif status == "expired":
                    conn = sqlite3.connect(PAYMENTS_DB)
                    c = conn.cursor()
                    c.execute("""UPDATE pending_payments SET status = 'expired' WHERE invoice_id = ?""", (invoice_id,))
                    conn.commit()
                    conn.close()
                    try:
                        bot.send_message(user_id,
                            f"⏰ *Payment Expired*\n\n"
                            f"Your payment invoice has expired.\n"
                            f"Please create a new payment request.",
                            parse_mode='Markdown')
                    except:
                        pass
            
            time.sleep(10)  # Check every 10 seconds
        except Exception as e:
            print(f"Payment monitor error: {e}")
            time.sleep(30)


def show_payment_methods(bot, chat_id, user_id, username, plan: str, plan_name: str, days: int, price_usd: float):
    """Show payment methods with buttons"""
    
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    
    # Send a "processing" message first
    processing_msg = bot.send_message(chat_id, "⏳ *Generating payment links...*", parse_mode='Markdown')
    
    for currency in SUPPORTED_CURRENCIES:
        try:
            # Create invoice and get payment URL
            invoice = create_crypto_invoice(price_usd, currency, user_id, username, plan)
            
            if invoice and invoice.get('pay_url'):
                crypto_amount = invoice['amount_crypto']
                # Format amount to show fewer decimals for some currencies
                if currency in ['BTC', 'ETH', 'BNB']:
                    amount_display = f"{crypto_amount:.8f}"
                elif currency == 'LTC':
                    amount_display = f"{crypto_amount:.6f}"
                else:
                    amount_display = str(crypto_amount)
                
                keyboard.add(types.InlineKeyboardButton(
                    f"💰 {currency} - {amount_display}", 
                    url=invoice['pay_url']
                ))
        except Exception as e:
            print(f"Error creating invoice for {currency}: {e}")
            continue
    
    keyboard.add(types.InlineKeyboardButton("🔙 Back", callback_data="buy_key"))
    
    # Delete processing message
    bot.delete_message(chat_id, processing_msg.message_id)
    
    payment_text = f"""
💳 *Complete Your Payment* 💳

📦 *Plan:* `{plan_name}`
💰 *Amount:* `${price_usd} USD`
📅 *Duration:* `{days} days`

*Click a button below to pay:*

⚡ *Payment via @CryptoBot*
🔒 *Secure and automatic*
💎 *Support: BTC, ETH, LTC, USDT, BNB, TON, SOL, DOGE, TRX*

*How it works:*
1️⃣ Click your preferred cryptocurrency button
2️⃣ Pay through @CryptoBot
3️⃣ Payment confirms automatically (1-2 minutes)
4️⃣ Your subscription activates instantly!

*The exact crypto amount is shown on the button*
"""
    
    bot.send_message(chat_id, payment_text, parse_mode='Markdown', reply_markup=keyboard)


def check_payment_status(bot, call, invoice_id: str, chat_id: int, activate_key_func):
    """Manually check payment status"""
    status = check_invoice_status(invoice_id)
    
    if status == "paid":
        # Get payment info from database
        conn = sqlite3.connect(PAYMENTS_DB)
        c = conn.cursor()
        c.execute("""SELECT user_id, username, plan, amount_usd, amount_crypto, currency FROM pending_payments 
                     WHERE invoice_id = ? AND status = 'pending'""", (invoice_id,))
        result = c.fetchone()
        conn.close()
        
        if result:
            user_id, username, plan, amount_usd, amount_crypto, currency = result
            if activate_payment(bot, invoice_id, user_id, username, plan, amount_usd, amount_crypto, currency, activate_key_func):
                bot.answer_callback_query(call.id, "✅ Payment confirmed! Subscription activated!", show_alert=True)
                bot.edit_message_text(
                    f"✅ *PAYMENT CONFIRMED!* ✅\n\n"
                    f"💰 *Amount:* `${amount_usd} USD` / `{amount_crypto} {currency}`\n\n"
                    f"Your subscription has been activated!\n"
                    f"Use /start to access the bot.",
                    chat_id,
                    call.message.message_id,
                    parse_mode='Markdown'
                )
            else:
                bot.answer_callback_query(call.id, "❌ Error activating subscription. Contact support.", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "✅ Payment confirmed! Subscription activated!", show_alert=True)
    elif status == "pending":
        bot.answer_callback_query(call.id, "⏰ Payment still pending. Please wait for confirmation.", show_alert=True)
    elif status == "expired":
        bot.answer_callback_query(call.id, "❌ Invoice expired. Please create a new payment.", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "❌ No payment detected yet. Please complete the payment.", show_alert=True)


def get_plan_info(plan: str) -> Tuple[int, float, str]:
    """Get plan info (days, price, name)"""
    if plan == "trial":
        return 1, 0, "1 Hour Trial"
    elif plan == "week":
        return 7, 15, "1 Week"
    elif plan == "2week":
        return 14, 30, "2 Weeks"
    elif plan == "month":
        return 30, 50, "1 Month"
    return 0, 0, "Unknown"


def start_payment_monitor(bot, activate_key_func):
    """Start the payment monitoring thread"""
    monitor_thread = threading.Thread(target=monitor_payments, args=(bot, activate_key_func), daemon=True)
    monitor_thread.start()
    print("✅ Payment monitor started")
    return monitor_thread