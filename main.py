import telebot
import requests
import threading
import schedule
import time
import json
import os
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from telebot import types

BOT_TOKEN = "8524283165:AAFrV2rRPq1MPCBsXiRq_yzxCMhd_LXaVAg"
bot = telebot.TeleBot(BOT_TOKEN)

ALERTS_FILE = "alerts.json"


def load_alerts():
    if os.path.exists(ALERTS_FILE):
        try:
            with open(ALERTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_alerts():
    try:
        with open(ALERTS_FILE, "w", encoding="utf-8") as f:
            json.dump(alerts, f, ensure_ascii=False, indent=2)
    except:
        pass


alerts = load_alerts()


def get_price(crypto_id, vs_currency="usd"):
    url = "https://api.coingecko.com/api/v3/simple/price"
    try:
        r = requests.get(
            url, params={"ids": crypto_id, "vs_currencies": vs_currency}, timeout=10
        )
        if r.status_code == 200:
            data = r.json()
            return data.get(crypto_id, {}).get(vs_currency)
    except:
        pass
    return None


def main_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("💱 Конвертер", callback_data="convert"),
        InlineKeyboardButton("🔔 Установить алерт", callback_data="set_alert"),
        InlineKeyboardButton("📋 Мои алерты", callback_data="list_alerts"),
    )
    return markup


@bot.message_handler(commands=["start", "help"])
def start(message):
    bot.send_message(
        message.chat.id,
        "Привет! Я бот-конвертер криптовалют с алертами.\n\n"
        "• Нажми кнопку или пиши текст (например: 'bitcoin 0.5 usd').\n"
        "• Для алерта: 'bitcoin 100000 above'.",
        reply_markup=main_menu(),
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    if call.data == "convert":
        bot.edit_message_text(
            "Напиши: крипта количество валюта\nПример: bitcoin 0.5 usd",
            call.message.chat.id,
            call.message.id,
        )
    elif call.data == "set_alert":
        bot.edit_message_text(
            "Напиши: крипта порог above/below\nПример: bitcoin 100000 above",
            call.message.chat.id,
            call.message.id,
        )
    elif call.data == "list_alerts":
        show_alerts(call.message.chat.id)
        bot.answer_callback_query(call.id)
    elif call.data.startswith("delete_"):
        alert_id = call.data.split("_")[1]
        user_id = str(call.from_user.id)
        if user_id in alerts:
            alerts[user_id] = [a for a in alerts[user_id] if a["id"] != alert_id]
            save_alerts()
        bot.answer_callback_query(call.id, "Алерт удалён!")
        show_alerts(call.message.chat.id)
    elif call.data == "back":
        bot.edit_message_text(
            "Главное меню:",
            call.message.chat.id,
            call.message.id,
            reply_markup=main_menu(),
        )


@bot.message_handler(func=lambda message: True)
def handle_text(message):
    text = message.text.strip().lower()
    user_id = message.from_user.id
    chat_id = message.chat.id

    parts = text.split()
    if len(parts) >= 3:
        if parts[-1] not in ["above", "below"]:
            try:
                crypto = parts[0]
                amount = float(parts[1])
                currency = " ".join(parts[2:]).lower()

                currencies_to_try = [currency]
                if " " in currency:
                    currencies_to_try.append(currency.split()[-1])

                price = None
                used_cur = None
                for cur in currencies_to_try:
                    price = get_price(crypto, cur)
                    if price:
                        used_cur = cur.upper()
                        break

                if price:
                    result = amount * price
                    bot.reply_to(
                        message,
                        f"{amount} {crypto.upper()} = {result:,.4f} {used_cur}",
                        reply_markup=main_menu(),
                    )
                    return
                else:
                    bot.reply_to(
                        message,
                        f"Не нашёл цену для {crypto}. Попробуй: bitcoin, ethereum, usd, eur, rub.",
                        reply_markup=main_menu(),
                    )
                    return
            except ValueError:
                pass

    if len(parts) >= 3 and parts[-1] in ["above", "below"]:
        try:
            crypto = parts[0].lower()
            threshold = float(parts[1])
            direction = parts[-1]

            u_id = str(user_id)
            if u_id not in alerts:
                alerts[u_id] = []

            if any(
                a["crypto"] == crypto
                and a["threshold"] == threshold
                and a["direction"] == direction
                for a in alerts[u_id]
            ):
                bot.reply_to(
                    message, "Такой алерт уже установлен!", reply_markup=main_menu()
                )
                return

            alerts[u_id].append(
                {
                    "id": str(time.time()),
                    "crypto": crypto,
                    "threshold": threshold,
                    "direction": direction,
                }
            )
            save_alerts()

            bot.reply_to(
                message,
                f"✅ Алерт установлен!\n{crypto.upper()} {direction} ${threshold:,}",
                reply_markup=main_menu(),
            )
            return
        except ValueError:
            pass

    bot.reply_to(
        message,
        "Не понял сообщение. Используй меню или примеры:",
        reply_markup=main_menu(),
    )


def show_alerts(chat_id):
    u_id = str(chat_id)
    if u_id not in alerts or not alerts[u_id]:
        bot.send_message(chat_id, "У тебя нет алертов", reply_markup=main_menu())
        return

    markup = InlineKeyboardMarkup(row_width=1)
    txt = "📋 Твои алерты:\n\n"
    for a in alerts[u_id]:
        txt += f"• {a['crypto'].upper()} {a['direction']} ${a['threshold']:,}\n"
        markup.add(
            InlineKeyboardButton(
                f"❌ Удалить {a['crypto'].upper()}", callback_data=f"delete_{a['id']}"
            )
        )

    markup.add(InlineKeyboardButton("🔙 Назад", callback_data="back"))
    bot.send_message(chat_id, txt, reply_markup=markup)


def check_alerts_job():
    for u_id, user_alerts in list(alerts.items()):
        for alert in user_alerts[:]:
            price = get_price(alert["crypto"], "usd")
            if price is None:
                continue
            triggered = (
                alert["direction"] == "above" and price >= alert["threshold"]
            ) or (alert["direction"] == "below" and price <= alert["threshold"])
            if triggered:
                try:
                    bot.send_message(
                        int(u_id),
                        f"🚨 АЛЕРТ!\n"
                        f"{alert['crypto'].upper()} = ${price:,.2f}\n"
                        f"Порог: {alert['direction']} ${alert['threshold']:,}",
                    )
                    user_alerts.remove(alert)
                    save_alerts()
                except:
                    pass


schedule.every(60).seconds.do(check_alerts_job)


def scheduler():
    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    print("🚀 Бот запущен! Тестируем...")
    threading.Thread(target=scheduler, daemon=True).start()
    bot.infinity_polling()
