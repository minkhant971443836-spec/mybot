import telebot
import sqlite3
from datetime import datetime
import os

# ================= CONFIG =================
TOKEN = "8731779297:AAEIrX6pL7I_CuR-t231htjFPYKkjIaC4yQ"
ADMIN_ID = 8631626702
CHANNEL_LINK = "https://t.me/earning_myanmar"

bot = telebot.TeleBot(TOKEN)

# ================= DATABASE =================
conn = sqlite3.connect("bot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 0,
    miners INTEGER DEFAULT 0,
    last_claim TEXT DEFAULT '1970-01-01',
    ref_by INTEGER,
    pending_buy INTEGER DEFAULT 0,
    blocked INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# ✅ ADD CLAIM_DAYS COLUMN (IMPORTANT)
try:
    cursor.execute("ALTER TABLE users ADD COLUMN claim_days INTEGER DEFAULT 0")
except sqlite3.OperationalError:
    pass

# message mapping
cursor.execute("""
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    chat_id INTEGER,
    message_id INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS withdraws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    status TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    type TEXT,
    amount INTEGER,
    status TEXT,
    screenshot TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS referral_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    referrer_id INTEGER,
    referred_id INTEGER,
    amount INTEGER DEFAULT 10000,
    date TEXT
)
""")

# ================= APPROVE FUNCTIONS =================
def send_to_admin(user_id, amount, tx_type, tx_id, file_id=None, miners=0):

    markup = telebot.types.InlineKeyboardMarkup(row_width=2)

    markup.add(
        telebot.types.InlineKeyboardButton("✅ APPROVE", callback_data=f"tx_approve_{tx_id}"),
        telebot.types.InlineKeyboardButton("❌ REJECT", callback_data=f"tx_reject_{tx_id}")
    )

    text = (
        "📌 NEW REQUEST\n\n"
        f"👤 User: {user_id}\n"
        f"💰 Amount: {amount}\n"
        f"📦 Type: {tx_type}\n"
        f"⛏️ Miners: {miners}\n"
        f"🆔 TX ID: {tx_id}"
    )

    if file_id:
        bot.send_photo(ADMIN_ID, file_id, caption=text, reply_markup=markup)
    else:
        bot.send_message(ADMIN_ID, text, reply_markup=markup)

# ================= MENU =================
def main_menu():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("💰 လက်ကျန်", "🎁 နေ့စဉ်ယူ")
    kb.row("👥 ဖိတ်ခေါ်", "⛏️ တူးစက်ဝယ်")
    kb.row("📥 ငွေထုတ်ရန်", "🏆 ငွေထုတ်ထားသူများ")
    return kb

# ================= START =================
@bot.message_handler(commands=['start'])
def start(message):

    user_id = message.from_user.id
    today = datetime.now().strftime("%Y-%m-%d")

    args = message.text.split()

    try:
        ref_by = int(args[1])
    except:
        ref_by = None

    cursor.execute("""
    INSERT OR IGNORE INTO users (user_id, ref_by)
    VALUES (?,?)
    """, (user_id, ref_by))

    cursor.execute("""
    UPDATE users
    SET ref_by=COALESCE(ref_by, ?)
    WHERE user_id=?
    """, (ref_by, user_id))

    conn.commit()

# ================= REFERRAL REWARD =================
    if ref_by and ref_by != user_id:

        cursor.execute("""
        SELECT 1 FROM referral_log
        WHERE referrer_id=? AND referred_id=? AND date=?
        """, (ref_by, user_id, today))

        if not cursor.fetchone():

            cursor.execute("""
            UPDATE users 
            SET balance = balance + 10000 
            WHERE user_id=?
            """, (ref_by,))

            cursor.execute("""
            INSERT INTO referral_log (referrer_id, referred_id, date)
            VALUES (?,?,?)
            """, (ref_by, user_id, today))

            conn.commit()

    # ================= WELCOME MESSAGE =================
    bot.send_message(
        message.chat.id,
        "👋 EarningMyanmar မှ ကြိုဆိုပါတယ်",
        reply_markup=main_menu()
    )

# ================= BALANCE =================
@bot.message_handler(func=lambda m: m.text == "💰 လက်ကျန်")
def balance(message):
    user_id = message.from_user.id
    cursor.execute("SELECT balance, miners FROM users WHERE user_id=?", (user_id,))
    data = cursor.fetchone()

    if not data:
        return

    balance = data[0]
    miners = data[1]

    withdraw_need = 200000

    bot.send_message(
        message.chat.id,
        f"""💰 Balance: {balance} Ks
⛏️ Miners: {miners}

📥 ငွေထုတ်ရန်လိုအပ်သောပမာဏ: {withdraw_need} Ks
"""
    )

WITHDRAW_LIMIT = 200000

# ================= DAILY CLAIM =================
@bot.message_handler(func=lambda m: m.text == "🎁 နေ့စဉ်ယူ")
def claim(message):
    user_id = message.from_user.id
    today = datetime.now().strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT balance, miners, last_claim, claim_days 
        FROM users 
        WHERE user_id=?
    """, (user_id,))

    data = cursor.fetchone()

    if not data:
        return

    balance, miners, last_claim, claim_days = data

    # ❌ already claimed today
    if last_claim == today:
        bot.reply_to(message, "❌ ဒီနေ့ယူပြီးပါပြီ")
        return

    # ================= 5 DAY FREE =================
    if claim_days < 5:

        if miners == 0:
            earn = 7000
        elif miners == 1:
            earn = 14000
        elif miners == 2:
            earn = 21000
        else:
            earn = 28000

        new_balance = balance + earn
        new_days = claim_days + 1

        cursor.execute("""
            UPDATE users 
            SET balance=?, last_claim=?, claim_days=? 
            WHERE user_id=?
        """, (new_balance, today, new_days, user_id))

        conn.commit()

        # 🔥 Need calculation
        need = WITHDRAW_LIMIT - new_balance
        if need <= 0:
            text = "✅ ငွေထုတ်နိုင်ပါပြီ"
        else:
            text = f"🏧 ငွေထုတ်ရန် လိုသေး: {need} Ks"

        bot.reply_to(
            message,
            f"""🎁 နေ့စဉ်ဝင်ငွေရရှိပါပြီ

💰 ရရှိငွေ: {earn} Ks
{text}"""
        )

    # ================= AFTER 5 DAYS =================
    else:
        if miners == 0:
            bot.reply_to(
                message,
                "❌ 5 ရက်အခမဲ့ပြီးပါပြီ\n⛏️ တူးစက်ဝယ်မှသာ ဆက်လက်ဝင်ငွေရနိုင်မယ်"
            )
            return

        if miners == 1:
            earn = 14000
        elif miners == 2:
            earn = 21000
        else:
            earn = 28000

        new_balance = balance + earn

        cursor.execute("""
            UPDATE users 
            SET balance=?, last_claim=? 
            WHERE user_id=?
        """, (new_balance, today, user_id))

        conn.commit()

        # 🔥 Need calculation
        need = WITHDRAW_LIMIT - new_balance
        if need <= 0:
            text = "✅ ငွေထုတ်နိုင်ပါပြီ"
        else:
            text = f"🏧 ငွေထုတ်ရန် လိုသေး: {need} Ks"

        bot.reply_to(
            message,
            f"""🎁 ဝင်ငွေရရှိပါပြီ

💰 ရရှိငွေ: {earn} Ks
{text}

⛏️ တူးစက်: {miners} လုံး"""
        )

# ================= REFERRAL =================
@bot.message_handler(func=lambda m: m.text == "👥 ဖိတ်ခေါ်")
def ref(message):
    user_id = message.from_user.id
    today = datetime.now().strftime("%Y-%m-%d")

    # 👉 မင်း bot username ဒီမှာထည့်
    bot_username = "dailyearninngmyanmar_bot"

    # ================= DAILY LIMIT CHECK =================
    cursor.execute("""
        SELECT COUNT(*)
        FROM referral_log
        WHERE referrer_id=? AND date=?
    """, (user_id, today))

    count = cursor.fetchone()[0]

    if count >= 1:
        bot.send_message(
            message.chat.id,
            "❌ ဒီနေ့ ဖိတ်ခေါ်ပြီးပါပြီ\n⏳ မနက်ဖြန်မှ ထပ်ရပါမယ်"
        )
        return

    # ================= REF LINK =================
    ref_link = f"https://t.me/{bot_username}?start={user_id}"

    bot.send_message(
        message.chat.id,
        f"""👥 လင့်ခ်ကိုကူးယူပြီးမိတ်ဆွေများကိုပို့ပြီးဖိတ်ခေါ်လိုက်ပါ

🔗 သင့်ဖိတ်ခေါ်လင့်:
{ref_link}

💰 Reward: 10000 Ks
📌 တစ်နေ့ 1 ယောက်သာ reward ရမယ်"""
    )

# ================= BUY MINER =================
@bot.message_handler(func=lambda m: m.text == "⛏️ တူးစက်ဝယ်")
def buy_menu(message):

    markup = telebot.types.InlineKeyboardMarkup()

    markup.add(
        telebot.types.InlineKeyboardButton("⛏️ ၁ လုံးဝယ်ရန် (15000 Ks)", callback_data="buy_1"),
        telebot.types.InlineKeyboardButton("⛏️ ၂ လုံးဝယ်ရန် (30000 Ks)", callback_data="buy_2"),
        telebot.types.InlineKeyboardButton("⛏️ ၃ လုံးဝယ်ရန် (45000 Ks)", callback_data="buy_3")
    )

    # ✅ ပြင်ထားတဲ့ message
    bot.send_message(
        message.chat.id,
        """⛏️ တူးစက်ဝယ်ယူရန်

⛏️ တူးစက် ၁ လုံး = 15000 ကျပ် (ဝယ်ရမည့်ဈေး)
နေ့စဉ်ဝင်ငွေ = 14000 ကျပ်

⛏️ တူးစက် ၂ လုံး = 30000 ကျပ် (ဝယ်ရမည့်ဈေး)
နေ့စဉ်ဝင်ငွေ = 21000 ကျပ်

⛏️ တူးစက် ၃ လုံး = 45000 ကျပ် (ဝယ်ရမည့်ဈေး)
နေ့စဉ်ဝင်ငွေ = 28000 ကျပ်

📌 မှတ်ချက်
- ဝယ်ယူပြီးနောက်နေ့မှ စတင်ဝင်ငွေရရှိပါမည်။
- တစ်နေ့လျှင် တစ်ကြိမ်သာ ဝင်ငွေယူနိုင်ပါသည်။
"""
    )

    # ပုံ + button
    bot.send_photo(
        message.chat.id,
        photo=open("miner.jpg", "rb"),
        reply_markup=markup
    )


# ================= BUY HANDLER =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_"))
def buy_handler(call):

    user_id = call.from_user.id
    miners = int(call.data.split("_")[1])
    amount = miners * 15000

    cursor.execute("UPDATE users SET pending_buy=? WHERE user_id=?", (miners, user_id))
    conn.commit()

    with open("kpay.jpg", "rb") as f:
        bot.send_photo(user_id, f, caption="💙 KPay ဖြင့် ငွေပေးချေပါ")

    with open("wave.jpg", "rb") as f:
        bot.send_photo(user_id, f, caption="💛 Wave Pay ဖြင့် ငွေပေးချေပါ")

    bot.send_message(
        user_id,
        f"""💳 ငွေပေးချေပါ

💰 ဝယ်ယူငွေ: {amount} Ks
⛏️ တူးစက်: {miners} လုံး

📌 ဤငွေသည် ဝယ်ယူကြေးဖြစ်ပါသည်။
📄 ငွေလွှဲပြီး screenshot ပို့ပေးပါ"""
    )

    bot.answer_callback_query(call.id)

# ================= RECEIVE RECEIPT =================
@bot.message_handler(content_types=['photo'])
def handle_all_photos(message):

    user_id = message.from_user.id

    cursor.execute("SELECT pending_buy FROM users WHERE user_id=?", (user_id,))
    data = cursor.fetchone()

    if not data:
        bot.send_message(user_id, "⚠️ သင့်အကောင့်မတွေ့ပါ")
        return

    # ================= SAVE FIRST =================
    bot.send_message(user_id, "✅ ပြေစာလက်ခံပြီး Admin စစ်ဆေးနေပါပြီ")

    if data[0] > 0:

        miners = data[0]
        amount = miners * 15000

        cursor.execute("UPDATE users SET pending_buy=0 WHERE user_id=?", (user_id,))
        conn.commit()

        # save transaction
        cursor.execute("""
            INSERT INTO transactions (user_id, type, amount, status)
            VALUES (?, 'deposit', ?, 'pending')
        """, (user_id, amount))

        tx_id = cursor.lastrowid

        # ================= INLINE BUTTON =================
        markup = telebot.types.InlineKeyboardMarkup(row_width=2)

        markup.add(
            telebot.types.InlineKeyboardButton(
                "✅ လက်ခံ",
                callback_data=f"tx_approve_{tx_id}"
            ),
            telebot.types.InlineKeyboardButton(
                "❌ ငြင်းပယ်",
                callback_data=f"tx_reject_{tx_id}"
            )
        )

        # ================= IMPORTANT FIX =================
        bot.send_photo(
            chat_id=ADMIN_ID,
            photo=message.photo[-1].file_id,
            caption=(
                "📌 NEW DEPOSIT\n\n"
                f"👤 User: {user_id}\n"
                f"💰 Amount: {amount}\n"
                f"⛏️ Miners: {miners}\n"
                f"🆔 TX ID: {tx_id}"
            ),
            reply_markup=markup
        )


# ================= WITHDRAW =================
@bot.message_handler(func=lambda m: m.text == "📥 ငွေထုတ်ရန်")
def withdraw(message):
    user_id = message.from_user.id

    cursor.execute("SELECT balance, miners FROM users WHERE user_id=?", (user_id,))
    data = cursor.fetchone()

    if not data:
        return

    balance, miners = data

    if miners < 1:
        bot.send_message(message.chat.id, "❌ တူးစက် အနည်းဆုံး ၁ လုံးရှိရပါမည်")
        return

    if balance < 200000:
        bot.send_message(message.chat.id, "❌ အနည်းဆုံး 200000 ထုတ်ရပါမည်")
        return

    msg = bot.send_message(
        message.chat.id,
        "📱 ငွေလက်ခံမည့် ဖုန်းနံပါတ်ပေးပါ"
    )

    bot.register_next_step_handler(msg, get_phone)

# ✅ 👉 ဒီနေရာမှာထည့် (STEP 2)
def get_phone(message):
    user_id = message.from_user.id
    phone = message.text

    cursor.execute("""
        INSERT OR REPLACE INTO withdraw_req (user_id, step, phone)
        VALUES (?, 'confirm_phone', ?)
    """, (user_id, phone))
    conn.commit()

    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(
        telebot.types.InlineKeyboardButton("✅ သေချာတယ်", callback_data="confirm_phone_yes"),
        telebot.types.InlineKeyboardButton("❌ မသေချာဘူး", callback_data="confirm_phone_no")
    )

    bot.send_message(
        message.chat.id,
        f"📱 ဖုန်းနံပါတ်: {phone}\n\nသေချာစစ်ဆေးပါ",
        reply_markup=markup
    )

def get_amount(message):
    user_id = message.from_user.id
    amount_text = message.text

    # ❌ number check
    if not amount_text.isdigit():
        msg = bot.send_message(user_id, "❌ English number ဖြင့်သာရေးပါ")
        bot.register_next_step_handler(msg, get_amount)
        return

    amount = int(amount_text)

    # ❌ minimum withdraw check
    if amount < 200000:
        msg = bot.send_message(user_id, "❌ အနည်းဆုံး 200000 Ks ထုတ်ရပါမည်")
        bot.register_next_step_handler(msg, get_amount)
        return

    # ❌ balance check
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    data_balance = cursor.fetchone()

    if not data_balance:
        return

    balance = data_balance[0]

    if amount > balance:
        msg = bot.send_message(user_id, "❌ Balance မလုံလောက်ပါ")
        bot.register_next_step_handler(msg, get_amount)
        return

    # ✅ get phone
    cursor.execute("SELECT phone FROM withdraw_req WHERE user_id=?", (user_id,))
    data = cursor.fetchone()

    if not data:
        bot.send_message(user_id, "❌ Error ဖြစ်နေပါသည်")
        return

    phone = data[0]

    # ✅ save transaction
    cursor.execute("""
        INSERT INTO transactions (user_id, type, amount, status, screenshot)
        VALUES (?, 'withdraw', ?, 'pending', ?)
    """, (user_id, amount, phone))

    conn.commit()
    tx_id = cursor.lastrowid

    # ✅ admin button
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(
        telebot.types.InlineKeyboardButton("✅ APPROVE", callback_data=f"tx_approve_{tx_id}"),
        telebot.types.InlineKeyboardButton("❌ REJECT", callback_data=f"tx_reject_{tx_id}")
    )

    # ✅ send to admin
    bot.send_message(
        ADMIN_ID,
        f"📤 Withdraw\nUser: {user_id}\nPhone: {phone}\nAmount: {amount}",
        reply_markup=markup
    )

    # ✅ user notify
    bot.send_message(
        user_id,
        "⏳ ခနစောင့်ဆိုင်းပေးပါ။ Admin စစ်ဆေးနေပါသည်။"
    )

# ================= WITHDRAW LIST =================
@bot.message_handler(func=lambda m: m.text == "🏆 ငွေထုတ်ထားသူများ")
def wlist(message):

    text = f"""🏆 ငွေထုတ်ထားသူများ

👉 ကျွန်ုပ်တို့ရဲ့ channel ကိုဝင်ကြည့်ရန်👇
{CHANNEL_LINK}
"""

    bot.send_message(message.chat.id, text)

# ✅ 👉 ဒီနေရာမှာထည့် (STEP 3)
@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_phone"))
def confirm_phone(call):
    user_id = call.from_user.id

    if call.data == "confirm_phone_no":
        msg = bot.send_message(user_id, "❌ ဖုန်းနံပါတ်ပြန်ပို့ပါ")
        bot.register_next_step_handler(msg, get_phone)
        return

    # ✅ ဒီ 4 ကြောင်းထည့်
    cursor.execute("""
        UPDATE withdraw_req
        SET step='amount'
        WHERE user_id=?
    """, (user_id,))
    conn.commit()

    msg = bot.send_message(
        user_id,
        "💰 ငွေထုတ်မည့်ပမာဏကို English number ဖြင့်ရေးပါ"
    )
    bot.register_next_step_handler(msg, get_amount)

# ================= TX APPROVE / REJECT =================
@bot.callback_query_handler(func=lambda call: call.data.startswith("tx_"))
def handle_tx(call):

    parts = call.data.split("_")
    action = parts[1]
    tx_id = int(parts[2])

    cursor.execute("SELECT status FROM transactions WHERE id=?", (tx_id,))
    status = cursor.fetchone()

    if not status:
        bot.answer_callback_query(call.id, "မတွေ့ပါ")
        return

    if status[0] != "pending":
        bot.answer_callback_query(call.id, "ပြီးသားဖြစ်နေပါပြီ")
        return

    cursor.execute("SELECT user_id, amount, type FROM transactions WHERE id=?", (tx_id,))
    data = cursor.fetchone()

    if not data:
        bot.answer_callback_query(call.id, "မတွေ့ပါ")
        return

    user_id, amount, tx_type = data

    # ================= APPROVE =================
    if action == "approve":

        if tx_type == "deposit":

            miners_added = amount // 15000

            cursor.execute("""
                UPDATE users
                SET miners = miners + ?
                WHERE user_id=?
            """, (miners_added, user_id))

            text = f"💰 သင့်ငွေလွှဲမှုကို အတည်ပြုပြီးပါပြီ။\n\n🎉 သင် တူးစက် {miners_added} လုံး ရရှိပါပြီ။⛏️"

        else:

            # ✅ FIX: balance check added
            cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
            bal_data = cursor.fetchone()

            if not bal_data:
                bot.answer_callback_query(call.id, "User မတွေ့ပါ")
                return

            balance = bal_data[0]

            if balance < amount:
                bot.answer_callback_query(call.id, "Balance မလုံလောက်ပါ")
                return

            cursor.execute("""
                UPDATE users
                SET balance = balance - ?
                WHERE user_id=?
            """, (amount, user_id))

            text = "💸 သင်၏ငွေထုတ်မှု အောင်မြင်စွာ ပြီးဆုံးပါပြီ။"

        cursor.execute("UPDATE transactions SET status='approved' WHERE id=?", (tx_id,))
        conn.commit()

        bot.send_message(user_id, text)
        bot.answer_callback_query(call.id, "✔ အတည်ပြုပြီး")

    # ================= REJECT =================
    else:

        cursor.execute("UPDATE transactions SET status='rejected' WHERE id=?", (tx_id,))
        conn.commit()

        if tx_type == "deposit":
            text = "🚫 သင့်ငွေလွှဲမှု မမှန်ကန်ပါ။⚠️"
        else:
            text = """⚠️ သင်သည် Level အဆင့်မြင့်လာပါသည်။
⛏️ တူးစက် 1 လုံး ထပ်ဝယ်ရန်လိုအပ်ပါသည်။
💡 ထို့နောက် ချက်ချင်းငွေထုတ်နိုင်ပါမည်။"""

        bot.send_message(user_id, text)
        bot.answer_callback_query(call.id, "❌ ငြင်းပယ်ပြီး")

# ================= ADMIN REPLY (FIXED) =================
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.reply_to_message)
def admin_reply(message):

    try:
        msg_id = message.reply_to_message.message_id

        cursor.execute("""
            SELECT user_id FROM messages
            WHERE message_id=?
        """, (msg_id,))

        data = cursor.fetchone()

        if not data:
            return

        user_id = data[0]

        bot.copy_message(
            chat_id=user_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id
        )

    except Exception as e:
        print("ADMIN REPLY ERROR:", e)

# ================= FORWARD ALL (FIXED) =================
@bot.message_handler(content_types=['photo', 'text', 'video', 'document'])
def handle_message(message):

    user_id = message.from_user.id

    # admin ignore
    if user_id == ADMIN_ID:
        return

    # safe copy (IMPORTANT)
    sent = bot.copy_message(
        ADMIN_ID,
        message.chat.id,
        message.message_id
    )

    # save mapping (CRITICAL)
    cursor.execute("""
        INSERT INTO messages (user_id, chat_id, message_id)
        VALUES (?,?,?)
    """, (user_id, message.chat.id, sent.message_id))

    conn.commit()

# ================= REMINDER =================
import threading
import time
from datetime import datetime

def send_reminder():
    while True:
        now = datetime.now().strftime("%H:%M")

        if now in ["02:00", "14:00"]:

            cursor.execute("SELECT user_id FROM users")
            users = cursor.fetchall()

            for user in users:
                try:
                    bot.send_message(
                        user[0],
                        "⏰ မမေ့နဲ့နော်!\n\n🎁 နေ့စဉ် ဝင်ငွေရယူဖို့ မမေ့ပါနဲ့ 💰\nကျေးဇူးတင်ပါတယ် 🙏"
                    )
                except:
                    pass

            time.sleep(60)

        time.sleep(61)


# ================= RUN =================

# 👉 Reminder ကို background မှာ run
threading.Thread(target=send_reminder, daemon=True).start()

bot.remove_webhook()   # 👈 ဒီမှာထည့်

# 👉 Bot ကို မပိတ်အောင် loop
while True:
    try:
        print("Bot Running...")
        bot.infinity_polling()
    except Exception as e:
        print("Error:", e)
        time.sleep(5)