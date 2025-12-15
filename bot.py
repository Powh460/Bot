import os
import telebot
import json
import logging
import time
from pymongo import MongoClient
from datetime import datetime, timedelta
import certifi
import asyncio
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
from threading import Thread

# =========================
# CONFIG
# =========================
TOKEN = "PUT_YOUR_BOT_TOKEN_HERE"
MONGO_URI = "PUT_YOUR_MONGO_URI_HERE"
CHANNEL_ID = 6149599877

REQUEST_INTERVAL = 1
blocked_ports = [8700, 20000, 443, 17500, 9031, 20002, 20001]

# =========================
# SETUP
# =========================
logging.basicConfig(level=logging.INFO)
client = MongoClient(MONGO_URI, tlsCAFile=certifi.where())
db = client['NOOB']
users_collection = db.users
bot = telebot.TeleBot(TOKEN)

loop = asyncio.get_event_loop()
running_processes = []

# =========================
# SIMULATED PROV TASK
# =========================
async def run_prov_task(target_ip, target_port, duration, chat_id, username, start_msg_id):
    max_duration = 420
    duration = min(int(duration), max_duration)

    try:
        await asyncio.sleep(duration)

        bot.delete_message(chat_id, start_msg_id)

        finished_msg = bot.send_message(
            chat_id,
            f"*✅ PROV SESSION COMPLETED ✅*\n\n"
            f"📌 **Target:** {target_ip}:{target_port}\n"
            f"⏰ **Duration:** {duration} seconds\n"
            f"👤 **Operator:** @{username}\n"
            f"🎯 **Status:** Finished (PROV MODE)*",
            parse_mode='Markdown'
        )

        await asyncio.sleep(15)
        bot.delete_message(chat_id, finished_msg.message_id)

    except Exception as e:
        logging.error(e)

# =========================
# USER CHECK
# =========================
def check_user_approval(user_id):
    user_data = users_collection.find_one({"user_id": user_id})
    return bool(user_data and user_data['plan'] > 0)

def send_not_approved_message(chat_id):
    bot.send_message(
        chat_id,
        "*🚫 ACCESS DENIED 🚫*\n\n"
        "You are not approved to start PROV sessions.\n"
        "Contact admin.",
        parse_mode='Markdown'
    )

# =========================
# ADMIN APPROVAL
# =========================
@bot.message_handler(commands=['approve', 'disapprove'])
def approve_or_disapprove_user(message):
    user_id = message.from_user.id
    chat_id = message.chat.id

    if not is_user_admin(user_id, CHANNEL_ID):
        bot.send_message(chat_id, "*Unauthorized*", parse_mode='Markdown')
        return

    parts = message.text.split()
    target_user_id = int(parts[1])
    plan = int(parts[2]) if len(parts) > 2 else 0
    days = int(parts[3]) if len(parts) > 3 else 0

    if message.text.startswith("/approve"):
        valid_until = (datetime.now() + timedelta(days=days)).date().isoformat()
        users_collection.update_one(
            {"user_id": target_user_id},
            {"$set": {"plan": plan, "valid_until": valid_until}},
            upsert=True
        )
        bot.send_message(chat_id, f"*User {target_user_id} approved*", parse_mode='Markdown')
    else:
        users_collection.update_one(
            {"user_id": target_user_id},
            {"$set": {"plan": 0}},
            upsert=True
        )
        bot.send_message(chat_id, f"*User {target_user_id} disapproved*", parse_mode='Markdown')

# =========================
# PROV COMMAND
# =========================
@bot.message_handler(commands=['Attack'])
def prov_command(message):
    if not check_user_approval(message.from_user.id):
        send_not_approved_message(message.chat.id)
        return

    bot.send_message(
        message.chat.id,
        "*Provide details:\n`<IP> <PORT> <DURATION>`*",
        parse_mode='Markdown'
    )
    bot.register_next_step_handler(message, process_prov_command)

def process_prov_command(message):
    try:
        ip, port, duration = message.text.split()
        port = int(port)
        duration = int(duration)

        if port in blocked_ports:
            bot.send_message(message.chat.id, "*Port blocked*", parse_mode='Markdown')
            return

        username = message.from_user.username or "user"

        start_msg = bot.send_message(
            message.chat.id,
            f"*🚀 PROV SESSION STARTED 🚀*\n\n"
            f"📌 Target: {ip}:{port}\n"
            f"⏰ Duration: {duration}s\n"
            f"👤 Operator: @{username}*",
            parse_mode='Markdown'
        )

        asyncio.run_coroutine_threadsafe(
            run_prov_task(ip, port, duration, message.chat.id, username, start_msg.message_id),
            loop
        )

    except:
        bot.send_message(message.chat.id, "*Invalid format*", parse_mode='Markdown')

# =========================
# UI
# =========================
@bot.message_handler(commands=['start'])
def start(message):
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(
        KeyboardButton("Attack 🚀"),
        KeyboardButton("My Info ℹ️"),
        KeyboardButton("Buy Access! 💰"),
        KeyboardButton("Rules 🔰")
    )
    bot.send_message(message.chat.id, "*WELCOME TO BGMI PROV PANEL*", reply_markup=markup, parse_mode='Markdown')

# =========================
# MISC
# =========================
def is_user_admin(user_id, chat_id):
    try:
        return bot.get_chat_member(chat_id, user_id).status in ['administrator', 'creator']
    except:
        return False

def start_asyncio_thread():
    asyncio.set_event_loop(loop)
    loop.run_forever()

if __name__ == "__main__":
    Thread(target=start_asyncio_thread, daemon=True).start()
    bot.polling(none_stop=True)