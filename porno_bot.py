import asyncio
import random
from datetime import datetime, timedelta
from telethon import TelegramClient, events
import sqlite3
import logging
import os

# 🎭 настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 🔑 данные api telegram
api_id = '23585587'
api_hash = '66f4f5a499a8f91c82afdb2cd69b7a3f'
bot_token = '7783658682:AAFJAXcxHr8o8dacmnvwbQz5p68BkAh0SBI'

# 🚀 инициализация клиента
client = TelegramClient('bot_session', api_id, api_hash).start(bot_token=bot_token)

# 🗄️ подключение к базе данных
conn = sqlite3.connect('porno_bot.db', check_same_thread=False)
cursor = conn.cursor()

# 🏗️ пересоздаем все таблицы с правильной структурой
cursor.execute('DROP TABLE IF EXISTS users')
cursor.execute('DROP TABLE IF EXISTS actresses')
cursor.execute('DROP TABLE IF EXISTS actress_types')
cursor.execute('DROP TABLE IF EXISTS user_upgrades')
cursor.execute('DROP TABLE IF EXISTS donations')

# создаем таблицы заново
cursor.execute('''
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    balance INTEGER DEFAULT 0,
    is_producer INTEGER DEFAULT 0,
    is_studio_owner INTEGER DEFAULT 0,
    last_porno_time TIMESTAMP,
    studio_income INTEGER DEFAULT 0,
    total_earned INTEGER DEFAULT 0,
    level INTEGER DEFAULT 1,
    experience INTEGER DEFAULT 0,
    is_donator INTEGER DEFAULT 0,
    donator_level INTEGER DEFAULT 0,
    last_donation_time TIMESTAMP,
    bonus_activations INTEGER DEFAULT 0,
    total_donated REAL DEFAULT 0
)
''')

cursor.execute('''
CREATE TABLE actresses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    actress_type TEXT,
    hire_time TIMESTAMP,
    income_rate INTEGER,
    is_working INTEGER DEFAULT 0,
    last_work_time TIMESTAMP,
    cooldown_minutes INTEGER,
    FOREIGN KEY (user_id) REFERENCES users (user_id)
)
''')

cursor.execute('''
CREATE TABLE actress_types (
    type_name TEXT PRIMARY KEY,
    cost INTEGER,
    base_income INTEGER,
    min_cooldown INTEGER,
    max_cooldown INTEGER,
    emoji TEXT
)
''')

cursor.execute('''
CREATE TABLE user_upgrades (
    user_id INTEGER,
    upgrade_type TEXT,
    level INTEGER DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users (user_id)
)
''')

cursor.execute('''
CREATE TABLE donations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount REAL,
    currency TEXT,
    donation_time TIMESTAMP,
    bonus_activated INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users (user_id)
)
''')

# 🌟 добавление типов актрис с эмодзи и диапазоном КД
actress_types_data = [
    ('новичок', 10000, 10000, 45, 60, '👧'),
    ('вип', 80000, 80000, 30, 45, '💃'),
    ('премиум', 200000, 120000, 20, 30, '🔥'),
    ('элита', 500000, 300000, 15, 20, '👑'),
    ('королева', 1000000, 800000, 10, 15, '✨'),
    ('богиня', 2000000, 1500000, 5, 10, '🌙'),
    ('легенда', 5000000, 3000000, 3, 5, '⭐')
]

cursor.executemany('''
INSERT OR IGNORE INTO actress_types (type_name, cost, base_income, min_cooldown, max_cooldown, emoji)
VALUES (?, ?, ?, ?, ?, ?)
''', actress_types_data)

conn.commit()


class porno_business_bot:
    def __init__(self):
        self.cooldowns = {}

    async def get_user(self, user_id, username):
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        user = cursor.fetchone()

        if not user:
            cursor.execute('''
            INSERT INTO users (user_id, username, balance, is_producer, is_studio_owner, level, experience)
            VALUES (?, ?, 0, 0, 0, 1, 0)
            ''', (user_id, username))
            conn.commit()
            cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
            user = cursor.fetchone()
        return user

    async def update_balance(self, user_id, amount):
        cursor.execute('UPDATE users SET balance = balance + ?, total_earned = total_earned + ? WHERE user_id = ?',
                       (amount, amount, user_id))
        conn.commit()

    async def add_experience(self, user_id, exp):
        cursor.execute('UPDATE users SET experience = experience + ? WHERE user_id = ?', (exp, user_id))
        cursor.execute('SELECT experience, level FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()

        exp_needed = result[1] * 1000
        if result[0] >= exp_needed:
            cursor.execute('UPDATE users SET level = level + 1, experience = experience - ? WHERE user_id = ?',
                           (exp_needed, user_id))
            conn.commit()
            return True
        return False

    async def can_make_porno(self, user_id):
        cursor.execute('SELECT last_porno_time FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()

        if not result or not result[0]:
            return True

        last_time = datetime.fromisoformat(result[0])
        cooldown = timedelta(minutes=30)

        # уменьшаем кулдаун для донатеров
        user = await self.get_user(user_id, "")
        if user[10]:  # если донатер
            if user[11] == 1:  # базовый донатер
                cooldown = timedelta(minutes=20)
            elif user[11] == 2:  # продвинутый донатер
                cooldown = timedelta(minutes=15)
            elif user[11] >= 3:  # vip донатер
                cooldown = timedelta(minutes=10)

        return datetime.now() - last_time >= cooldown

    async def update_porno_time(self, user_id):
        cursor.execute('UPDATE users SET last_porno_time = ? WHERE user_id = ?',
                       (datetime.now().isoformat(), user_id))
        conn.commit()

    async def can_collect_income(self, actress_id):
        """Проверяет, можно ли собрать доход с конкретной актрисы"""
        cursor.execute('SELECT last_work_time, cooldown_minutes FROM actresses WHERE id = ?', (actress_id,))
        result = cursor.fetchone()

        if not result or not result[0]:
            return True

        last_time = datetime.fromisoformat(result[0])
        cooldown = timedelta(minutes=result[1])
        return datetime.now() - last_time >= cooldown

    async def get_remaining_cooldown(self, actress_id):
        """Возвращает оставшееся время до сбора дохода с актрисы"""
        cursor.execute('SELECT last_work_time, cooldown_minutes FROM actresses WHERE id = ?', (actress_id,))
        result = cursor.fetchone()

        if not result or not result[0]:
            return 0

        last_time = datetime.fromisoformat(result[0])
        cooldown = timedelta(minutes=result[1])
        time_passed = datetime.now() - last_time

        if time_passed >= cooldown:
            return 0

        remaining = cooldown - time_passed
        return int(remaining.total_seconds() / 60)  # возвращаем в минутах

    async def update_actress_work_time(self, actress_id):
        """Обновляет время последней работы актрисы"""
        cursor.execute('UPDATE actresses SET last_work_time = ? WHERE id = ?',
                       (datetime.now().isoformat(), actress_id))
        conn.commit()

    async def calculate_actress_income(self, user_id):
        """Расчет общего дохода от всех актрис пользователя"""
        cursor.execute('''
        SELECT SUM(at.base_income) 
        FROM actresses a 
        JOIN actress_types at ON a.actress_type = at.type_name 
        WHERE a.user_id = ?
        ''', (user_id,))
        result = cursor.fetchone()
        base_income = result[0] or 0

        # увеличиваем доход для донатеров
        user = await self.get_user(user_id, "")
        if user[10]:
            if user[11] == 1:  # базовый донатер
                base_income = int(base_income * 1.3)
            elif user[11] == 2:  # продвинутый донатер
                base_income = int(base_income * 1.6)
            elif user[11] >= 3:  # vip донатер
                base_income = int(base_income * 2.0)

        return base_income

    async def calculate_income_from_views(self, views):
        """Расчет дохода в зависимости от просмотров"""
        if views < 1000:
            return 5000
        elif views < 5000:
            return random.randint(5000, 10000)
        elif views < 10000:
            return random.randint(10000, 20000)
        elif views < 50000:
            return random.randint(20000, 40000)
        elif views < 100000:
            return random.randint(40000, 75000)
        elif views < 500000:
            return random.randint(75000, 150000)
        else:
            return random.randint(150000, 250000)

    async def activate_donation_bonus(self, user_id, amount):
        user = await self.get_user(user_id, "")

        if amount >= 0.5:
            donator_level = 1
            if amount >= 1.0:
                donator_level = 2
            if amount >= 3.0:
                donator_level = 3
            if amount >= 5.0:
                donator_level = 4

            cursor.execute('''
            UPDATE users 
            SET is_donator = 1, 
                donator_level = ?,
                last_donation_time = ?,
                bonus_activations = bonus_activations + 1,
                total_donated = total_donated + ?
            WHERE user_id = ?
            ''', (donator_level, datetime.now().isoformat(), amount, user_id))

            # добавляем бонусные VB coins
            bonus_coins = int(amount * 20000)  # 20k VB за 1$
            cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (bonus_coins, user_id))

            cursor.execute('''
            INSERT INTO donations (user_id, amount, currency, donation_time, bonus_activated)
            VALUES (?, ?, 'USD', ?, 1)
            ''', (user_id, amount, datetime.now().isoformat()))

            conn.commit()
            return donator_level, bonus_coins
        return 0, 0

    async def get_random_emoji(self):
        emojis = ['💋', '🍑', '🍒', '🔥', '💦', '🎬', '🌟', '✨', '💫', '🎭']
        return random.choice(emojis)

    async def generate_random_cooldown(self, min_cd, max_cd):
        """Генерирует случайное КД в заданном диапазоне"""
        return random.randint(min_cd, max_cd)


bot = porno_business_bot()


# 🎯 обработчики команд
@client.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    user = await bot.get_user(event.sender_id, event.sender.username)
    await event.reply(
        f"🎬 **Добро пожаловать в порно-бизнес с Вероникой!** {await bot.get_random_emoji()}\n\n"
        "💫 **Доступные команды:**\n"
        "• `вероника снять порно` - начать карьеру\n"
        "• `вероника профиль` - твой профиль\n"
        "• `вероника открыть студию` - открыть студию (400k VB)\n"
        "• `вероника актрисы` - управление актрисами\n"
        "• `вероника магазин` - покупка улучшений\n"
        "• `вероника топ` - топ игроков\n"
        "• `вероника топ донатеры` - топ донатеров\n"
        "• `вероника собрать доход` - сбор дохода с актрис\n"
        "• `вероника донат` - информация о донатах\n"
        "• `вероника уничтожить студию <user_id>` - уничтожить студию другого игрока (5 триллионов VB)\n"
        "• `вероника помощь` - справка по командам\n\n"
        f"🌟 *Удачи в бизнесе!* {await bot.get_random_emoji()}"
    )


@client.on(events.NewMessage(pattern='вероника снять порно'))
async def make_porno_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if not await bot.can_make_porno(user_id):
        user_data = await bot.get_user(user_id, username)
        cooldown_minutes = 30
        if user_data[10]:
            if user_data[11] == 1:
                cooldown_minutes = 20
            elif user_data[11] == 2:
                cooldown_minutes = 15
            elif user_data[11] >= 3:
                cooldown_minutes = 10

        await event.reply(
            f"⏳ **Команда будет доступна через {cooldown_minutes} минут!** {await bot.get_random_emoji()}\n*Приходи еще!* ✨")
        return

    # 🎥 базовая логика заработка
    views = random.randint(1000, 1000000)
    income = await bot.calculate_income_from_views(views)
    exp_gain = random.randint(50, 300)
    emoji = await bot.get_random_emoji()

    # бонусы для донатеров
    income_multiplier = 1.0
    exp_multiplier = 1.0

    if user[10]:  # если донатер
        if user[11] == 1:  # базовый донатер
            income_multiplier = 1.5
            exp_multiplier = 1.2
        elif user[11] == 2:  # продвинутый донатер
            income_multiplier = 2.0
            exp_multiplier = 1.5
        elif user[11] >= 3:  # vip донатер
            income_multiplier = 3.0
            exp_multiplier = 2.0

    if user[3]:  # если продюсер
        income = int(income * 2 * income_multiplier)
        exp_gain = int(exp_gain * exp_multiplier)
        message = (
            f"🎥 **{username}, ты снял свое порно в роли продюсера!** {emoji}\n\n"
            f"📊 **Просмотры:** `{views:,}` 👀\n"
            f"💵 **Ты заработал:** `{income:,} VB Coins`\n"
            f"🌟 **Опыт:** `+{exp_gain}`\n"
        )

        if user[10]:
            message += f"💰 **Бонус донатера:** `x{income_multiplier}`\n"

        cooldown_time = 30
        if user[10]:
            if user[11] == 1:
                cooldown_time = 20
            elif user[11] == 2:
                cooldown_time = 15
            elif user[11] >= 3:
                cooldown_time = 10

        message += f"\n⏰ *Команда будет доступна через {cooldown_time} минут!* ✨"
    else:
        income = int(income * income_multiplier)
        exp_gain = int(exp_gain * exp_multiplier)
        message = (
            f"🎬 **{username}, ты снял порно!** {emoji}\n"
            f"📊 **Оно набрало:** `{views:,} просмотров!` 👀\n\n"
            f"💵 **Ты заработал:** `{income:,} VB Coins`\n"
            f"🌟 **Опыт:** `+{exp_gain}`\n"
        )

        if user[10]:
            message += f"💰 **Бонус донатера:** `x{income_multiplier}`\n"

        message += f"\n💼 *Стать продюсером за 40,000 VB?* 👇"

    await bot.update_balance(user_id, income)
    await bot.update_porno_time(user_id)
    level_up = await bot.add_experience(user_id, exp_gain)

    if level_up:
        cursor.execute('SELECT level FROM users WHERE user_id = ?', (user_id,))
        new_level = cursor.fetchone()[0]
        message += f"\n\n🎊 **Уровень повышен!** 🎉\n*Теперь у тебя {new_level} уровень!* ✨"

    # предложение стать продюсером
    if not user[3] and user[2] >= 40000:
        message += f"\n\n💼 **Стать продюсером за 40,000 VB Coins?**\n*Команда:* `вероника стать продюсером` 🎬"

    await event.reply(message)


@client.on(events.NewMessage(pattern='вероника донат'))
async def donation_handler(event):
    user_id = event.sender_id
    user = await bot.get_user(user_id, event.sender.username or f"пользователь_{user_id}")

    donation_info = (
        f"💎 **Система донатов** {await bot.get_random_emoji()}\n\n"
        f"💰 **Донат 0.5$ - Базовый пакет:**\n"
        f"• 🎬 Уменьшение кулдауна до 20 минут\n"
        f"• 💰 +50% к заработку с порно\n"
        f"• 🌟 +20% к получаемому опыту\n"
        f"• 🏆 Статус 'Базовый донатер'\n"
        f"• 🎁 10,000 VB Coins бонусом\n\n"

        f"💎 **Донат 1$ - Продвинутый пакет:**\n"
        f"• ⏰ Кулдаун 15 минут\n"
        f"• 💵 +100% к заработку\n"
        f"• 🌟 +50% к опыту\n"
        f"• 👑 Статус 'Продвинутый донатер'\n"
        f"• 🎁 20,000 VB Coins бонусом\n\n"

        f"👑 **Донат 3$ - VIP пакет:**\n"
        f"• 🚀 Кулдаун 10 минут\n"
        f"• 💰 +200% к заработку\n"
        f"• 🌟 +100% к опыту\n"
        f"• 💎 Статус 'VIP донатер'\n"
        f"• 🎁 60,000 VB Coins бонусом\n\n"

        f"🌙 **Донат 5$ - Премиум пакет:**\n"
        f"• ⚡ Кулдаун 5 минут\n"
        f"• 💵 +300% к заработку\n"
        f"• 🌟 +200% к опыту\n"
        f"• ✨ Статус 'Премиум донатер'\n"
        f"• 🎁 100,000 VB Coins бонусом\n\n"

        f"📧 **Для доната писать создателю:** @CreepyDoors\n"
        f"💳 **Укажите ваш ID:** `{user_id}`\n"
        f"💸 **Способы оплаты:** USDT (TRC20), карта\n"
        f"⚡ **Бонусы активируются в течение 5 минут!**\n\n"

        f"💫 **После перевода напиши:** `вероника активировать донат`\n\n"

        f"✨ *Поддержи развитие проекта!* 💎"
    )

    await event.reply(donation_info)


@client.on(events.NewMessage(pattern='вероника активировать донат'))
async def activate_donation_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    # проверяем есть ли донаты для активации
    cursor.execute(
        'SELECT amount FROM donations WHERE user_id = ? AND bonus_activated = 0 ORDER BY donation_time DESC LIMIT 1',
        (user_id,))
    donation = cursor.fetchone()

    if donation:
        amount = donation[0]
        donator_level, bonus_coins = await bot.activate_donation_bonus(user_id, amount)

        if donator_level > 0:
            level_names = {1: "🥉 Базовый донатер", 2: "🥈 Продвинутый донатер", 3: "🥇 VIP донатер",
                           4: "👑 Премиум донатер"}

            await event.reply(
                f"🎉 **Спасибо за донат!** {await bot.get_random_emoji()}\n\n"
                f"💎 **Твой новый статус:** {level_names[donator_level]}\n"
                f"💰 **Сумма доната:** `${amount}`\n"
                f"🎁 **Бонусные Coins:** `{bonus_coins:,} VB`\n\n"
                f"💫 **Тебе доступны:**\n"
                f"• ⏰ Уменьшенный кулдаун\n"
                f"• 💰 Увеличенный заработок\n"
                f"• 🌟 Бонус к опыту\n"
                f"• 🏆 Эксклюзивный статус\n\n"
                f"✨ *Наслаждайся премиум возможностями!* 💎"
            )
        else:
            await event.reply(
                f"❌ **Ошибка активации доната!**\n"
                f"*Свяжись с @CreepyDoors для помощи.*"
            )
    else:
        await event.reply(
            f"⏳ **Ожидание подтверждения доната...**\n\n"
            f"📧 **Если ты уже перевел средства:**\n"
            f"1. Напиши @CreepyDoors\n"
            f"2. Укажи свой ID: `{user_id}`\n"
            f"3. Жди активации бонусов\n\n"
            f"💸 **Еще не перевел?**\n"
            f"*Используй команду:* `вероника донат`"
        )


@client.on(events.NewMessage(pattern='вероника профиль'))
async def profile_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    cursor.execute('SELECT COUNT(*) FROM actresses WHERE user_id = ?', (user_id,))
    actress_count = cursor.fetchone()[0]

    studio_income = await bot.calculate_actress_income(user_id)

    # прогресс уровня
    exp_needed = user[8] * 1000
    progress = min((user[7] / exp_needed) * 100, 100) if exp_needed > 0 else 0

    # статус донатера
    donator_status = "❌ Нет"
    if user[10]:
        level_names = {1: "🥉 Базовый", 2: "🥈 Продвинутый", 3: "🥇 VIP", 4: "👑 Премиум"}
        donator_status = f"{level_names.get(user[11], 'Неизвестно')}"

    profile_text = (
        f"📊 **Профиль игрока** {await bot.get_random_emoji()}\n\n"
        f"👤 **Никнейм:** `{username}`\n"
        f"🆔 **ID:** `{user_id}`\n"
        f"💫 **Уровень:** `{user[8]}`\n"
        f"🌟 **Опыт:** `{user[7]}/{exp_needed}` ({progress:.1f}%)\n"
        f"💰 **Баланс:** `{user[2]:,} VB Coins`\n"
        f"🎬 **Статус:** {'🎥 Продюсер' if user[3] else '👤 Актер'}\n"
        f"💎 **Донатер:** {donator_status}\n"
        f"💸 **Всего донатов:** `${user[14]:.2f}`\n"
        f"🏢 **Студия:** {'✅ Открыта' if user[4] else '❌ Закрыта'}\n"
        f"👩‍🎤 **Актрисы:** `{actress_count}`\n"
        f"🏦 **Доход студии:** `{studio_income:,} VB/сессия`\n"
        f"💵 **Общий заработок:** `{user[6]:,} VB Coins`\n"
        f"🎁 **Активаций бонусов:** `{user[13]}`\n\n"
    )

    if not user[10]:
        profile_text += f"💫 *Стань донатером для крутых бонусов!* `вероника донат`\n"
    else:
        cooldown = 30
        if user[11] == 1:
            cooldown = 20
        elif user[11] == 2:
            cooldown = 15
        elif user[11] >= 3:
            cooldown = 10

        profile_text += f"⚡ *Твой кулдаун:* `{cooldown} минут`\n"

    profile_text += f"✨ *Продолжай развивать свой бизнес!* 💫"

    await event.reply(profile_text)


@client.on(events.NewMessage(pattern='вероника топ донатеры'))
async def top_donators_handler(event):
    cursor.execute('''
    SELECT user_id, username, total_donated, donator_level 
    FROM users 
    WHERE total_donated > 0 
    ORDER BY total_donated DESC 
    LIMIT 15
    ''')

    top_donators = cursor.fetchall()

    if not top_donators:
        await event.reply(f"💎 **Топ донатеров пуст!** 😔\n*Стань первым донатером!* {await bot.get_random_emoji()}")
        return

    top_text = f"🏆 **Топ-15 донатеров** {await bot.get_random_emoji()}\n\n"

    for i, (donator_id, username, donated, level) in enumerate(top_donators, 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."

        # создаем ссылку на профиль
        profile_link = f"tg://user?id={donator_id}"

        level_badge = ""
        if level == 1:
            level_badge = " 💎"
        elif level == 2:
            level_badge = " 🔥"
        elif level == 3:
            level_badge = " 👑"
        elif level >= 4:
            level_badge = " ✨"

        top_text += f"{medal} [{username or f'Игрок {donator_id}'}]({profile_link}){level_badge}\n"
        top_text += f"   💰 **${donated:.2f}** | ID: `{donator_id}`\n\n"

    top_text += f"💫 *Благодарим всех донатеров за поддержку!*\n"
    top_text += f"💎 *Стань следующим:* `вероника донат`"

    await event.reply(top_text, link_preview=False)


@client.on(events.NewMessage(pattern='вероника стать продюсером'))
async def become_producer_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if user[3]:
        await event.reply(f"🎬 **Ты уже продюсер!** {await bot.get_random_emoji()}\n*Продолжай в том же духе!* 💫")
        return

    if user[2] < 40000:
        await event.reply(
            f"💸 **Недостаточно средств!** 😔\n*Нужно:* `40,000 VB Coins`\n*У тебя:* `{user[2]:,} VB`\n*Продолжай снимать порно!* 🎬")
        return

    cursor.execute('UPDATE users SET is_producer = 1, balance = balance - 40000 WHERE user_id = ?', (user_id,))
    conn.commit()

    await event.reply(
        f"🎊 **Поздравляем! Теперь ты продюсер!** 🌟\n\n"
        f"💫 **Новые возможности:**\n"
        f"• 🎥 Заработок увеличен в 2 раза\n"
        f"• 💼 Доступ к эксклюзивным командам\n"
        f"• 🚀 Новые возможности для роста!\n"
        f"• ✨ Статус продюсера в профиле\n\n"
        f"*Удачи в твоем новом статусе!* {await bot.get_random_emoji()}"
    )


@client.on(events.NewMessage(pattern='вероника открыть студию'))
async def open_studio_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if user[4]:
        await event.reply(
            f"🏢 **У тебя уже есть студия!** {await bot.get_random_emoji()}\n*Управляй актрисами через команду:* `вероника актрисы`")
        return

    if user[2] < 400000:
        await event.reply(
            f"💸 **Недостаточно средств!** 😔\n*Нужно:* `400,000 VB Coins`\n*У тебя:* `{user[2]:,} VB`\n*Продолжай снимать порно!* 🎬")
        return

    cursor.execute('UPDATE users SET is_studio_owner = 1, balance = balance - 400000 WHERE user_id = ?', (user_id,))
    conn.commit()

    await event.reply(
        f"🎉 **Поздравляем! Ты открыл свою порно-студию!** 🌟\n\n"
        f"💫 **Теперь ты можешь:**\n"
        f"• 👩‍🎤 Нанимать актрис\n"
        f"• 💰 Получать пассивный доход\n"
        f"• 🚀 Расширять бизнес\n"
        f"• 📈 Увеличивать прибыль\n\n"
        f"*Чтобы нанять актрис, введи:* `вероника актрисы` {await bot.get_random_emoji()}"
    )


@client.on(events.NewMessage(pattern='вероника актрисы'))
async def actresses_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if not user[4]:
        await event.reply(
            f"🚫 **Сначала открой студию!** 😔\n*Команда:* `вероника открыть студию`\n*Стоимость:* `400,000 VB Coins`")
        return

    cursor.execute('''
    SELECT a.id, a.actress_type, a.hire_time, at.base_income, at.emoji, a.cooldown_minutes, a.last_work_time
    FROM actresses a 
    JOIN actress_types at ON a.actress_type = at.type_name 
    WHERE a.user_id = ?
    ''', (user_id,))

    actresses = cursor.fetchall()

    if not actresses:
        response = f"👩‍🎤 **У вас пока нет актрис** {await bot.get_random_emoji()}\n\n💫 **Доступные для найма:**\n"
        cursor.execute('SELECT * FROM actress_types')
        types = cursor.fetchall()

        for type_info in types:
            response += f"\n{type_info[5]} **{type_info[0]}** - `{type_info[1]:,} VB`\n💰 Доход: `{type_info[2]:,} VB/сессия`\n⏰ КД: `{type_info[3]}-{type_info[4]} мин`\n🎯 Нанять: `вероника нанять {type_info[0]}`\n"

        response += f"\n✨ *Выбери актрису и начни зарабатывать!* 💰"
        await event.reply(response)
        return

    response = f"👩‍🎤 **Ваши актрисы** {await bot.get_random_emoji()}\n\n"
    total_income = 0
    ready_count = 0

    for actress in actresses:
        actress_id, actress_type, hire_time, income, emoji, cooldown, last_work_time = actress

        # Проверяем готовность актрисы
        remaining_cd = await bot.get_remaining_cooldown(actress_id)
        status = "✅ Готова" if remaining_cd == 0 else f"⏳ {remaining_cd} мин"

        if remaining_cd == 0:
            ready_count += 1

        response += f"{emoji} **{actress_type}**\n"
        response += f"   💰 Доход: `{income:,} VB`\n"
        response += f"   ⏰ КД: `{cooldown} мин`\n"
        response += f"   🎯 Статус: {status}\n\n"

        total_income += income

    response += f"📊 **Статистика:**\n"
    response += f"• 👩‍🎤 Всего актрис: `{len(actresses)}`\n"
    response += f"• ✅ Готовы к работе: `{ready_count}`\n"
    response += f"• 💰 Общий доход: `{total_income:,} VB/сессия`\n\n"

    if ready_count > 0:
        response += f"💰 **Собрать доход:** `вероника собрать доход`\n"
    response += f"🛒 **Нанять еще:** `вероника магазин`\n\n"
    response += f"✨ *Твои актрисы работают на тебя!* 💫"

    await event.reply(response)


@client.on(events.NewMessage(pattern='вероника нанять (.+)'))
async def hire_actress_handler(event):
    actress_type = event.pattern_match.group(1).lower()
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if not user[4]:
        await event.reply(f"🚫 **Сначала открой студию!** {await bot.get_random_emoji()}")
        return

    cursor.execute('SELECT * FROM actress_types WHERE type_name = ?', (actress_type,))
    type_info = cursor.fetchone()

    if not type_info:
        await event.reply(f"❌ **Неизвестный тип актрисы!** 😔\n*Посмотри доступные:* `вероника актрисы`")
        return

    if user[2] < type_info[1]:
        await event.reply(
            f"💸 **Недостаточно средств!**\n*Нужно:* `{type_info[1]:,} VB Coins`\n*У тебя:* `{user[2]:,} VB`")
        return

    # Генерируем случайное КД для этой актрисы
    cooldown = await bot.generate_random_cooldown(type_info[3], type_info[4])

    cursor.execute('''
    INSERT INTO actresses (user_id, actress_type, hire_time, income_rate, cooldown_minutes)
    VALUES (?, ?, ?, ?, ?)
    ''', (user_id, actress_type, datetime.now().isoformat(), type_info[2], cooldown))

    cursor.execute('UPDATE users SET balance = balance - ? WHERE user_id = ?', (type_info[1], user_id))
    conn.commit()

    await event.reply(
        f"👏 **Поздравляем! Ты нанял актрису {type_info[5]} {actress_type}!** 🌟\n\n"
        f"💫 **Детали:**\n"
        f"• 💰 Стоимость: `{type_info[1]:,} VB Coins`\n"
        f"• 💵 Доход за сессию: `{type_info[2]:,} VB Coins`\n"
        f"• ⏰ Время восстановления: `{cooldown} минут`\n"
        f"• 🎯 Эмодзи: {type_info[5]}\n\n"
        f"✨ *Теперь она будет приносить тебе пассивный доход!* 💰"
    )


@client.on(events.NewMessage(pattern='вероника магазин'))
async def shop_handler(event):
    shop_text = f"🛒 **Магазин улучшений** {await bot.get_random_emoji()}\n\n"

    shop_text += "💼 **Продюсер** - `40,000 VB`\n"
    shop_text += "• 💰 Удваивает заработок\n"
    shop_text += "• 🎬 Команда: `вероника стать продюсером`\n\n"

    shop_text += "🏢 **Студия** - `400,000 VB`\n"
    shop_text += "• 💵 Пассивный доход с актрис\n"
    shop_text += "• 🚀 Команда: `вероника открыть студию`\n\n"

    shop_text += "💥 **Уничтожение студии** - `5,000,000,000,000 VB`\n"
    shop_text += "• 💣 Уничтожает студию другого игрока\n"
    shop_text += "• 💰 Забирает весь их доход от студии\n"
    shop_text += "• 🎯 Команда: `вероника уничтожить студию <user_id>`\n\n"

    shop_text += "💎 **Премиум возможности:**\n"
    shop_text += "• `вероника донат` - крутые бонусы за донат!\n"
    shop_text += "• ⏰ Уменьшенный кулдаун\n"
    shop_text += "• 💰 Увеличенный заработок\n"
    shop_text += "• 🌟 Бонус к опыту\n\n"

    shop_text += "👩‍🎤 **Актрисы:**\n"

    cursor.execute('SELECT * FROM actress_types')
    types = cursor.fetchall()

    for type_info in types:
        shop_text += f"\n{type_info[5]} **{type_info[0]}** - `{type_info[1]:,} VB`\n"
        shop_text += f"💰 Доход: `{type_info[2]:,} VB` | ⏰ КД: `{type_info[3]}-{type_info[4]} мин`\n"

    shop_text += f"\n🎯 **Для найма:** `вероника нанять [тип]`\n"
    shop_text += f"✨ *Развивай свой бизнес!* 💫"

    await event.reply(shop_text)


@client.on(events.NewMessage(pattern='вероника собрать доход'))
async def collect_income_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"

    user = await bot.get_user(user_id, username)

    if not user[4]:
        await event.reply(f"🚫 **У тебя нет студии!** {await bot.get_random_emoji()}")
        return

    cursor.execute('''
    SELECT a.id, a.actress_type, at.base_income, at.emoji, a.cooldown_minutes
    FROM actresses a 
    JOIN actress_types at ON a.actress_type = at.type_name 
    WHERE a.user_id = ?
    ''', (user_id,))

    actresses = cursor.fetchall()

    if not actresses:
        await event.reply(f"💤 **У тебя нет актрис!** 😔\n*Нанятые актрисы будут приносить доход.* 👩‍🎤")
        return

    total_income = 0
    collected_count = 0
    ready_actresses = []

    # Сначала проверяем, какие актрисы готовы
    for actress in actresses:
        actress_id, actress_type, income, emoji, cooldown = actress

        if await bot.can_collect_income(actress_id):
            # Добавляем бонус для донатеров
            if user[10]:
                if user[11] == 1:  # базовый донатер
                    income = int(income * 1.3)
                elif user[11] == 2:  # продвинутый донатер
                    income = int(income * 1.6)
                elif user[11] >= 3:  # vip донатер
                    income = int(income * 2.0)

            ready_actresses.append((actress_id, actress_type, income, emoji, cooldown))

    if not ready_actresses:
        await event.reply(f"⏳ **Ни одна из актрис пока не готова к работе!** 😔\n*Подожди немного и возвращайся!* ⏰")
        return

    message = await event.reply("💰 **Начинаю сбор дохода с актрис...** ⏳")

    # Собираем доход с каждой готовой актрисы с задержкой
    for i, (actress_id, actress_type, income, emoji, cooldown) in enumerate(ready_actresses, 1):
        total_income += income
        collected_count += 1

        # Обновляем время работы актрисы
        await bot.update_actress_work_time(actress_id)

        # Обновляем сообщение о прогрессе
        await message.edit(
            f"💰 **Сбор дохода...** {await bot.get_random_emoji()}\n\n"
            f"👩‍🎤 **Обработано актрис:** `{collected_count}/{len(ready_actresses)}`\n"
            f"💵 **Собрано:** `{total_income:,} VB Coins`\n"
            f"⏳ **Текущая:** {emoji} {actress_type}\n"
            f"🎯 **КД актрисы:** `{cooldown} мин`\n\n"
            f"✨ *Пожалуйста, подожди...*"
        )

        # Задержка между сбором дохода с каждой актрисы (1.5 секунды)
        if i < len(ready_actresses):  # Не ждем после последней актрисы
            await asyncio.sleep(1.5)

    # Обновляем баланс пользователя
    cursor.execute('UPDATE users SET balance = balance + ?, studio_income = studio_income + ? WHERE user_id = ?',
                   (total_income, total_income, user_id))
    conn.commit()

    # Финальное сообщение
    await message.edit(
        f"💰 **Сбор дохода завершен!** 🎉\n\n"
        f"👩‍🎤 **Обработано актрис:** `{collected_count}`\n"
        f"💵 **Общий доход:** `{total_income:,} VB Coins`\n"
        f"🏦 **Баланс пополнен!**\n\n"
        f"⏰ **Следующий сбор через:** `{min([actress[4] for actress in ready_actresses])} минут`\n\n"
        f"✨ *Твои актрисы продолжают работать!* 💫"
    )


@client.on(events.NewMessage(pattern='вероника топ'))
async def top_handler(event):
    cursor.execute('''
    SELECT username, total_earned, level, is_donator, donator_level 
    FROM users 
    WHERE total_earned > 0 
    ORDER BY total_earned DESC 
    LIMIT 10
    ''')

    top_users = cursor.fetchall()

    if not top_users:
        await event.reply(f"🏆 **Топ игроков пуст!** 😔\n*Стань первым!* {await bot.get_random_emoji()}")
        return

    top_text = f"🏆 **Топ-10 игроков** {await bot.get_random_emoji()}\n\n"

    for i, (username, earned, level, is_donator, donator_level) in enumerate(top_users, 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
        donator_badge = ""
        if is_donator:
            if donator_level == 1:
                donator_badge = " 💎"
            elif donator_level == 2:
                donator_badge = " 🔥"
            elif donator_level >= 3:
                donator_badge = " 👑"

        top_text += f"{medal} `{username}`{donator_badge}\n"
        top_text += f"   💰 `{earned:,} VB` | 🌟 Ур. {level}\n\n"

    top_text += f"✨ *Стань донатером и займи первое место!* 💫\n"
    top_text += f"💎 *Команда:* `вероника донат`"

    await event.reply(top_text)


@client.on(events.NewMessage(pattern='вероника уничтожить студию (\d+)'))
async def destroy_studio_handler(event):
    user_id = event.sender_id
    username = event.sender.username or f"пользователь_{user_id}"
    target_user_id = int(event.pattern_match.group(1))

    user = await bot.get_user(user_id, username)
    target_user = await bot.get_user(target_user_id, f"пользователь_{target_user_id}")

    # проверка баланса
    cost = 5_000_000_000_000  # 5 триллионов VB Coins
    if user[2] < cost:
        await event.reply(
            f"💸 **Недостаточно средств!** 😔\n*Нужно:* `{cost:,} VB Coins`\n*У тебя:* `{user[2]:,} VB`\n*Продолжай зарабатывать!* 💰")
        return

    # проверка, есть ли студия у цели
    if not target_user[4]:
        await event.reply(
            f"🚫 **У пользователя с ID {target_user_id} нет студии!** 😔\n*Выбери другую цель!* 🎯")
        return

    # проверка, не пытается ли пользователь уничтожить свою студию
    if user_id == target_user_id:
        await event.reply(
            f"🚫 **Ты не можешь уничтожить свою собственную студию!** 😜\n*Выбери другого игрока!* 🎯")
        return

    # получаем доход студии цели
    target_studio_income = target_user[6]  # total_earned как накопленный доход

    # уничтожаем студию и забираем доход
    cursor.execute('''
    UPDATE users 
    SET is_studio_owner = 0, studio_income = 0 
    WHERE user_id = ?
    ''', (target_user_id,))

    cursor.execute('DELETE FROM actresses WHERE user_id = ?', (target_user_id,))

    cursor.execute('''
    UPDATE users 
    SET balance = balance - ?, balance = balance + ? 
    WHERE user_id = ?
    ''', (cost, target_studio_income, user_id))

    conn.commit()

    # отправляем уведомление атакующему
    await event.reply(
        f"💥 **Бум! Студия пользователя {target_user[1]} (ID: {target_user_id}) уничтожена!** 🔥\n\n"
        f"💰 **Ты забрал доход:** `{target_studio_income:,} VB Coins`\n"
        f"💸 **Стоимость атаки:** `{cost:,} VB Coins`\n"
        f"🎉 **Твой баланс теперь:** `{user[2] - cost + target_studio_income:,} VB Coins`\n\n"
        f"✨ *Ты настоящий магнат!* 💪"
    )

    # отправляем уведомление жертве
    try:
        await client.send_message(
            target_user_id,
            f"⚠️ **Катастрофа! Твоя студия была уничтожена!** 😱\n\n"
            f"💥 **Атакующий:** {username} (ID: {user_id})\n"
            f"💰 **Украденный доход:** `{target_studio_income:,} VB Coins`\n"
            f"🏢 **Твоя студия разрушена, актрисы уволены!**\n\n"
            f"🔥 *Пора строить новую империю!* `вероника открыть студию` 💪"
        )
    except Exception as e:
        logger.error(f"Не удалось отправить уведомление пользователю {target_user_id}: {e}")


@client.on(events.NewMessage(pattern='вероника помощь'))
async def help_handler(event):
    await event.reply(
        f"💫 **Справка по командам** {await bot.get_random_emoji()}\n\n"
        f"🎬 **Основные команды:**\n"
        f"• `вероника снять порно` - Начать карьеру\n"
        f"• `вероника профиль` - Твой профиль\n"
        f"• `вероника стать продюсером` - Стать продюсером\n"
        f"• `вероника открыть студию` - Открыть студию\n\n"
        f"👩‍🎤 **Команды студии:**\n"
        f"• `вероника актрисы` - Управление актрисами\n"
        f"• `вероника нанять [тип]` - Нанять актрису\n"
        f"• `вероника собрать доход` - Сбор дохода\n\n"
        f"💥 **Эксклюзивные команды:**\n"
        f"• `вероника уничтожить студию <user_id>` - Уничтожить студию другого игрока (5 триллионов VB)\n\n"
        f"💎 **Премиум команды:**\n"
        f"• `вероника донат` - Информация о донатах\n"
        f"• `вероника активировать донат` - Активация бонусов\n"
        f"• `вероника топ донатеры` - Топ донатеров\n\n"
        f"🛒 **Дополнительные команды:**\n"
        f"• `вероника магазин` - Магазин улучшений\n"
        f"• `вероника топ` - Топ игроков\n"
        f"• `вероника помощь` - Эта справка\n\n"
        f"✨ *Удачи в порно-бизнесе!* 💋"
    )


# 🚀 запуск бота
async def main():
    await client.start()
    logger.info("🎬 Бот запущен! 💫")
    print("✨ Бот успешно запущен!")
    print("💫 Используй команды:")
    print("   • вероника снять порно")
    print("   • вероника профиль")
    print("   • вероника донат")
    print("   • вероника топ донатеры")
    print("   • вероника магазин")
    print("   • вероника помощь")
    await client.run_until_disconnected()


if __name__ == '__main__':
    client.loop.run_until_complete(main())