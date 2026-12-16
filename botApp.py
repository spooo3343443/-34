import json
import os
import threading
import time

import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from flask import Flask, request, jsonify, send_from_directory, abort
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

# ==========================================================
# НАСТРОЙКИ (из .env)
# ==========================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEB_APP_URL = os.getenv("WEB_APP_URL", "https://spooo3343443.github.io/-34/")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))

# URL туннеля cloudflared (пишется start.ps1 в tunnel_url.txt)
_TUNNEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tunnel_url.txt")

def _read_tunnel_url():
    try:
        if os.path.exists(_TUNNEL_FILE):
            with open(_TUNNEL_FILE, "r", encoding="ascii", errors="ignore") as f:
                t = f.read().strip()
            if t.startswith("https://"):
                return t.rstrip("/")
    except Exception:
        pass
    return None

API_URL = os.getenv("API_URL") or _read_tunnel_url() or "http://localhost:8080"

if not BOT_TOKEN or ":" not in BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN пустой или невалидный. Проверь файл .env")

BASE = os.path.dirname(os.path.abspath(__file__))
CATALOG_FILE = os.path.join(BASE, "catalog.json")
ADMINS_FILE = os.path.join(BASE, "admins.json")
ORDERS_FILE = os.path.join(BASE, "orders.json")
REFERRALS_FILE = os.path.join(BASE, "referrals.json")

# ==========================================================
# ФАЙЛЫ
# ==========================================================
def load_catalog():
    with open(CATALOG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_catalog(data):
    with open(CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_admins():
    if not os.path.exists(ADMINS_FILE):
        return set()
    with open(ADMINS_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f).get("admins", []))

def load_orders():
    if not os.path.exists(ORDERS_FILE):
        return []
    with open(ORDERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_orders(orders):
    with open(ORDERS_FILE, "w", encoding="utf-8") as f:
        json.dump(orders, f, ensure_ascii=False, indent=2)

def load_referrals():
    if not os.path.exists(REFERRALS_FILE):
        return {}
    with open(REFERRALS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_referrals(data):
    with open(REFERRALS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ==========================================================
# FLASK API
# ==========================================================
app = Flask(__name__)
CORS(app)

def is_admin_request():
    tg_id = request.args.get("tg_id") or request.form.get("tg_id")
    if tg_id:
        try:
            return int(tg_id) in load_admins()
        except ValueError:
            return False
    return False

@app.route("/api/catalog", methods=["GET"])
def api_catalog():
    return jsonify(load_catalog())

@app.route("/api/catalog", methods=["POST"])
def api_catalog_save():
    if not is_admin_request():
        abort(403)
    data = request.get_json()
    if not data:
        abort(400)
    save_catalog(data)
    return jsonify({"ok": True})

@app.route("/api/me", methods=["GET"])
def api_me():
    return jsonify({"is_admin": is_admin_request()})

@app.route("/api/order", methods=["POST"])
def api_order():
    data = request.get_json()
    if not data:
        abort(400)
    username = (data.get("username") or "").strip()
    address = (data.get("address") or "").strip()
    if not username or not address:
        return jsonify({"ok": False, "error": "Укажи username и адрес"}), 400

    order = {
        "id": int(time.time() * 1000),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tg_id": data.get("tg_id"),
        "username": username.lstrip("@"),
        "name": (data.get("name") or "").strip(),
        "comment": (data.get("comment") or "").strip(),
        "address": address,
        "items": data.get("items", []),
        "total": data.get("total", 0),
        "status": "pending"
    }
    orders = load_orders()
    orders.append(order)
    save_orders(orders)

    threading.Thread(target=notify_admins_sync, args=(order,), daemon=True).start()
    return jsonify({"ok": True, "id": order["id"]})

@app.route("/api/orders", methods=["GET"])
def api_orders():
    if not is_admin_request():
        abort(403)
    return jsonify(load_orders())

# ==========================================================
# РЕФЕРАЛЬНАЯ СИСТЕМА
# ==========================================================
@app.route("/api/referral", methods=["GET"])
def api_referral():
    """Получить реферальную ссылку и статистику пользователя"""
    tg_id = request.args.get("tg_id")
    if not tg_id:
        return jsonify({"error": "tg_id required"}), 400
    
    referrals = load_referrals()
    user_key = str(tg_id)
    
    # Считаем сколько людей пригласил пользователь
    invited_count = sum(1 for v in referrals.values() if str(v.get("referrer_id")) == user_key)
    
    # Есть ли скидка у пользователя (его кто-то пригласил)
    has_discount = user_key in referrals and referrals[user_key].get("referrer_id") is not None
    
    # Ссылка: deep link на бота
    try:
        bot_info = bot.get_me()
        referral_link = f"https://t.me/{bot_info.username}?start=ref_{tg_id}"
    except Exception:
        referral_link = f"https://t.me/your_bot?start=ref_{tg_id}"
    
    return jsonify({
        "link": referral_link,
        "invited_count": invited_count,
        "has_discount": has_discount,
        "discount_percent": 10 if has_discount else 0
    })

@app.route("/api/referral/accept", methods=["POST"])
def api_referral_accept():
    """Принять реферальную ссылку (новый пользователь перешёл по ссылке)"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data"}), 400
    
    new_user_id = str(data.get("tg_id"))
    referrer_id = str(data.get("ref"))
    
    if not new_user_id or not referrer_id:
        return jsonify({"error": "tg_id and ref required"}), 400
    
    if new_user_id == referrer_id:
        return jsonify({"error": "Cannot refer yourself"}), 400
    
    referrals = load_referrals()
    
    # Если пользователь уже есть — не перезаписываем
    if new_user_id in referrals:
        return jsonify({"ok": True, "already": True})
    
    referrals[new_user_id] = {
        "referrer_id": referrer_id,
        "accepted_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    save_referrals(referrals)
    
    return jsonify({"ok": True, "discount": 10})

@app.route("/api/discount", methods=["GET"])
def api_discount():
    """Проверить скидку пользователя"""
    tg_id = request.args.get("tg_id")
    if not tg_id:
        return jsonify({"has_discount": False, "discount_percent": 0})
    
    referrals = load_referrals()
    user_key = str(tg_id)
    has_discount = user_key in referrals
    
    return jsonify({
        "has_discount": has_discount,
        "discount_percent": 10 if has_discount else 0
    })

def run_flask():
    app.run(host=HOST, port=PORT, debug=False, use_reloader=False)

# ==========================================================
# TELEGRAM BOT (telebot)
# ==========================================================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

def order_text(order):
    return (
        f"🛒 <b>Новый заказ #{order['id']}</b>\n"
        f"Пользователь: @{order['username']}\n"
        f"Имя: {order.get('name') or '—'}\n"
        f"Адрес: {order['address']}\n"
        f"Комментарий: {order.get('comment') or '—'}\n"
        f"Состав:\n" + "\n".join(
            f"• {i['name']} x{i['qty']} — {i['price'] * i['qty']} ₽"
            for i in order['items']
        ) + f"\n<b>Итого: {order['total']} ₽</b>"
    )

def order_kb(order):
    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("✅ Принять", callback_data=f"order_accept:{order['id']}"),
        InlineKeyboardButton("❌ Отклонить", callback_data=f"order_decline:{order['id']}")
    )
    kb.add(
        InlineKeyboardButton(
            "💬 Открыть чат с покупателем",
            url=f"tg://user?id={order.get('tg_id') or ''}"
        )
    )
    return kb

def notify_admins_sync(order):
    try:
        for admin_id in load_admins():
            try:
                bot.send_message(admin_id, order_text(order), reply_markup=order_kb(order))
            except Exception as e:
                print("send_message error:", e)
    except Exception as e:
        print("notify_admins_sync error:", e)

def update_order_status(order_id, status):
    orders = load_orders()
    for o in orders:
        if o["id"] == order_id:
            o["status"] = status
            save_orders(orders)
            return o
    return None

@bot.callback_query_handler(func=lambda call: call.data.startswith("order_"))
def callback_order(call):
    action, order_id_str = call.data.split(":")
    order_id = int(order_id_str)
    status = "accepted" if action == "order_accept" else "declined"
    order = update_order_status(order_id, status)
    if not order:
        bot.answer_callback_query(call.id, "Заказ не найден")
        return

    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    except Exception:
        pass

    buyer_id = order.get("tg_id")
    if buyer_id:
        if status == "accepted":
            text = f"✅ Ваш заказ #{order['id']} принят! С вами свяжется админ (@{order['username']})."
        else:
            text = f"❌ Ваш заказ #{order['id']} отклонён."
        try:
            bot.send_message(int(buyer_id), text)
        except Exception as e:
            print("buyer notify error:", e)

    bot.answer_callback_query(call.id, "Готово")

@bot.message_handler(commands=["start"])
def cmd_start(message):
    # Обработка реферальной ссылки: /start ref_123456
    parts = (message.text or "").split()
    referrer_id = None
    if len(parts) > 1 and parts[1].startswith("ref_"):
        referrer_id = parts[1][4:]
        try:
            referrals = load_referrals()
            user_key = str(message.from_user.id)
            if user_key not in referrals and referrer_id != user_key:
                referrals[user_key] = {
                    "referrer_id": referrer_id,
                    "accepted_at": time.strftime("%Y-%m-%d %H:%M:%S")
                }
                save_referrals(referrals)
                bot.send_message(
                    message.chat.id,
                    "🎁 Ты перешёл по реферальной ссылке! Теперь у тебя <b>скидка 10%</b> на первый заказ!"
                )
        except Exception as e:
            print("referral error:", e)

    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton(
            text="🛍 Открыть магазин",
            web_app=WebAppInfo(url=f"{WEB_APP_URL}/?tg_id={message.from_user.id}&api={API_URL}")
        )
    )
    bot.send_message(
        message.chat.id,
        "Добро пожаловать в <b>NIIKON BUST</b>!\nНажми кнопку ниже, чтобы открыть каталог.",
        reply_markup=kb
    )

    if message.from_user.id in load_admins():
        bot.send_message(message.chat.id, "Ты админ. Уведомления о заказах будут приходить сюда.")

@bot.message_handler(commands=["referral"])
def cmd_referral(message):
    """Команда /referral — отправляет реферальную ссылку"""
    user_id = message.from_user.id
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
    
    # Статистика
    referrals = load_referrals()
    invited_count = sum(1 for v in referrals.values() if str(v.get("referrer_id")) == str(user_id))
    has_discount = str(user_id) in referrals
    
    text = (
        "🎁 <b>Реферальная программа NIIKON BUST</b>\n\n"
        "Твоя ссылка:\n"
        f"<code>{ref_link}</code>\n\n"
        "Пригласи друга — получите <b>скидку 10%</b> каждый!\n\n"
        f"Приглашено: <b>{invited_count}</b>\n"
        f"Твоя скидка: <b>{'10%' if has_discount else 'нет'}</b>"
    )
    
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("📋 Скопировать ссылку", url=ref_link))
    
    bot.send_message(message.chat.id, text, reply_markup=kb)

# ==========================================================
# ЗАПУСК
# ==========================================================
if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    print(f"[+] Flask API запущен на http://{HOST}:{PORT}")
    print(f"[+] Бот запущен.")
    print(f"[+] Мини-апп: {WEB_APP_URL}")
    print(f"[+] API: {API_URL}")
    bot.infinity_polling(timeout=60, long_polling_timeout=30)
