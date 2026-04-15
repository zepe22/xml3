import asyncio
import random
import re
import json
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

# ========== КОНФИГ ==========
TOKEN = "8633484150:AAG3dLKHIJGihtiSpKrhmAOMfFXMoqxiRdo"
ADMIN_ID = 8771387242
DATA_FILE = "bot_data.json"
TRC20_WALLET = "TQjdTdXiJFwrqaadEY8NanpZjy4fU1eCX6"

# ========== ДАННЫЕ ==========
users = {}
pending_applications = {}
pending_card_requests = {}
pending_payments = {}
payment_counter = 0
card_request_counter = 0
regions = ["Germany", "USA", "Japan", "France", "Italy", "Spain", "Canada", "Australia"]

CARD_PATTERN = re.compile(r'^\d{16}\s+\d{2}/\d{2,4}\s+\d{3}$')

# ========== МАГАЗИН ==========
def generate_shop_items():
    items = []
    for i in range(50):
        card_count = random.randint(1, 25)
        month = random.randint(1, 12)
        year = random.choice([2025, 2026])
        price = round(card_count * random.uniform(8, 12), 2)
        price = max(20, min(300, price))
        items.append({
            "id": i + 1,
            "name": f"Data Base {month:02d}.{year} Card to not 3DS. Fishing",
            "card_count": card_count,
            "price": round(price, 2),
            "description": f"База данных карт, слитая с рыбалки. Карты без 3DS. Балансы не гарантируются. {card_count} карт в одной базе. Master Card, премиальные банки."
        })
    return items

SHOP_ITEMS = generate_shop_items()
ITEMS_PER_PAGE = 5

# ========== ГЕНЕРАТОР КАРТ ==========
def generate_random_cards(count):
    cards = []
    for _ in range(count):
        card_number = ''.join([str(random.randint(0, 9)) for _ in range(16)])
        formatted_number = ' '.join([card_number[i:i+4] for i in range(0, 16, 4)])
        month = random.randint(1, 12)
        year = random.randint(25, 30)
        cvv = random.randint(100, 999)
        cards.append({
            "number": formatted_number,
            "expiry": f"{month:02d}/{year}",
            "cvv": cvv
        })
    return cards

# ========== FSM СОСТОЯНИЯ ==========
class ApplyState(StatesGroup):
    waiting_for_region = State()
    waiting_for_data = State()

class WithdrawState(StatesGroup):
    waiting_for_admin_check = State()

class AdminBindWalletState(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_wallet_address = State()

class AdminBanState(StatesGroup):
    waiting_for_user_id = State()

# ========== ИНИЦИАЛИЗАЦИЯ ==========
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ========== ФУНКЦИИ ДЛЯ СОХРАНЕНИЯ ДАННЫХ ==========
def save_data():
    data = {
        "users": users,
        "pending_applications": pending_applications,
        "pending_card_requests": pending_card_requests,
        "pending_payments": pending_payments,
        "payment_counter": payment_counter,
        "card_request_counter": card_request_counter
    }
    try:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print("✅ Данные сохранены")
    except Exception as e:
        print(f"❌ Ошибка при сохранении данных: {e}")

def load_data():
    global users, pending_applications, pending_card_requests, pending_payments, payment_counter, card_request_counter
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                users = data.get("users", {})
                pending_applications = data.get("pending_applications", {})
                pending_card_requests = data.get("pending_card_requests", {})
                pending_payments = data.get("pending_payments", {})
                payment_counter = data.get("payment_counter", 0)
                card_request_counter = data.get("card_request_counter", 0)
            print("✅ Данные загружены")
        except Exception as e:
            print(f"❌ Ошибка при загрузке данных: {e}")
    else:
        print("📁 Файл с данными не найден, создаю новый...")

# ========== ПРОВЕРКА БАНА ==========
def is_banned(user_id):
    return users.get(user_id, {}).get("banned", False)

def is_admin(user_id):
    return user_id == ADMIN_ID

# ========== КЛАВИАТУРЫ ==========
def main_menu(user_id):
    if is_banned(user_id):
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Вы забанены", callback_data="no_action")]
        ])
    
    if user_id in users and users[user_id].get("status") == "approved":
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👤 Личный кабинет", callback_data="profile")],
            [InlineKeyboardButton(text="💼 Панель отработки", callback_data="work_panel")],
            [InlineKeyboardButton(text="🛒 SHOP WWH", callback_data="shop")],
            [InlineKeyboardButton(text="📖 Мануал", callback_data="manual")],
            [InlineKeyboardButton(text="❓ Поддержка", callback_data="support")]
        ])
    else:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📝 Подать заявку в команду", callback_data="apply")]
        ])

def shop_keyboard(page=0):
    start_idx = page * ITEMS_PER_PAGE
    end_idx = min(start_idx + ITEMS_PER_PAGE, len(SHOP_ITEMS))
    
    keyboard = []
    for item in SHOP_ITEMS[start_idx:end_idx]:
        keyboard.append([InlineKeyboardButton(
            text=f"📦 {item['name']} | {item['card_count']} карт | ${item['price']}",
            callback_data=f"shop_item_{item['id']}"
        )])
    
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"shop_page_{page - 1}"))
    if end_idx < len(SHOP_ITEMS):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"shop_page_{page + 1}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    keyboard.append([InlineKeyboardButton(text="◀️ В главное меню", callback_data="back_to_menu")])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def item_detail_keyboard(item_id, page):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Купить", callback_data=f"buy_item_{item_id}")],
        [InlineKeyboardButton(text="◀️ Назад к списку", callback_data=f"shop_page_{page}")],
        [InlineKeyboardButton(text="◀️ В главное меню", callback_data="back_to_menu")]
    ])

def payment_keyboard(payment_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"paid_{payment_id}")],
        [InlineKeyboardButton(text="◀️ Отмена", callback_data="shop")]
    ])

def admin_payment_keyboard(payment_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить оплату", callback_data=f"confirm_payment_{payment_id}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_payment_{payment_id}")]
    ])

def admin_panel():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять заявку", callback_data="admin_accept")],
        [InlineKeyboardButton(text="❌ Отклонить заявку", callback_data="admin_reject")],
        [InlineKeyboardButton(text="🔗 Привязать кошелек", callback_data="admin_bind_wallet")]
    ])

def admin_main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список пользователей", callback_data="admin_users_list")],
        [InlineKeyboardButton(text="🔗 Привязать кошелек", callback_data="admin_bind_wallet")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="💳 Заявки на реквизиты", callback_data="admin_card_requests")],
        [InlineKeyboardButton(text="💸 Ожидают оплаты", callback_data="admin_pending_payments")],
        [InlineKeyboardButton(text="🔨 Управление банами", callback_data="admin_ban_menu")]
    ])

def admin_ban_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Забанить пользователя", callback_data="admin_ban_user")],
        [InlineKeyboardButton(text="✅ Разбанить пользователя", callback_data="admin_unban_user")],
        [InlineKeyboardButton(text="📋 Список забаненных", callback_data="admin_banned_list")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
    ])

# ========== ГЕНЕРАТОР СУММ ==========
def generate_realistic_amount():
    if random.random() < 0.3:
        dollars = random.randint(400, 4000)
    else:
        if random.random() < 0.9:
            dollars = random.randint(4000, 5000)
        else:
            dollars = random.randint(5000, 52000)
    cents = random.randint(0, 99)
    return dollars + cents / 100

# ========== МИДЛВАР ДЛЯ ПРОВЕРКИ БАНА ==========
async def check_ban(callback: CallbackQuery, next_handler):
    if is_banned(callback.from_user.id) and callback.data not in ["no_action"]:
        await callback.answer("❌ Вы забанены и не можете использовать бота!", show_alert=True)
        return
    await next_handler()

# ========== ХЕНДЛЕРЫ ==========
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    
    if is_banned(user_id):
        await message.answer("❌ **Ваш аккаунт заблокирован!**\n\nВы не можете использовать бота.\n\nПо вопросам разблокировки: @xmlwezzy")
        return
    
    if user_id == ADMIN_ID:
        await message.answer("👋 Здравствуйте, Админ!\n\nДоступные команды:\n/admin - панель администратора", reply_markup=admin_main_menu())
    elif user_id in users and users[user_id].get("status") == "approved":
        await message.answer("Добро пожаловать в бот! Выберите действие:", reply_markup=main_menu(user_id))
    else:
        await message.answer("🔥 Привет! Для работы в боте нужно подать заявку.", reply_markup=main_menu(user_id))

@dp.message(Command("admin"))
async def admin_command(message: types.Message):
    if message.from_user.id == ADMIN_ID:
        await message.answer("🔧 Панель администратора:", reply_markup=admin_main_menu())
    else:
        await message.answer("❌ У вас нет прав администратора!")

# ========== АДМИН: УПРАВЛЕНИЕ БАНАМИ ==========
@dp.callback_query(F.data == "admin_ban_menu")
async def admin_ban_menu_handler(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "🔨 **Управление банами**\n\n"
        "Выберите действие:",
        parse_mode="Markdown",
        reply_markup=admin_ban_menu()
    )
    await callback.answer()

@dp.callback_query(F.data == "admin_ban_user")
async def admin_ban_user_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "🚫 **Блокировка пользователя**\n\n"
        "Введите ID пользователя, которого хотите заблокировать:",
        parse_mode="Markdown"
    )
    await state.set_state(AdminBanState.waiting_for_user_id)
    await state.update_data(ban_action="ban")
    await callback.answer()

@dp.callback_query(F.data == "admin_unban_user")
async def admin_unban_user_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "✅ **Разблокировка пользователя**\n\n"
        "Введите ID пользователя, которого хотите разблокировать:",
        parse_mode="Markdown"
    )
    await state.set_state(AdminBanState.waiting_for_user_id)
    await state.update_data(ban_action="unban")
    await callback.answer()

@dp.message(AdminBanState.waiting_for_user_id)
async def admin_process_ban(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет прав!")
        return
    
    data = await state.get_data()
    action = data.get("ban_action")
    
    try:
        user_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Некорректный ID! Введите число.")
        return
    
    if user_id == ADMIN_ID:
        await message.answer("❌ Нельзя заблокировать администратора!")
        await state.clear()
        return
    
    if user_id not in users:
        await message.answer("❌ Пользователь с таким ID не найден!")
        await state.clear()
        return
    
    if action == "ban":
        if users[user_id].get("banned", False):
            await message.answer(f"⚠️ Пользователь @{users[user_id]['username']} (ID: {user_id}) уже заблокирован!")
        else:
            users[user_id]["banned"] = True
            save_data()
            await bot.send_message(user_id, "❌ **Ваш аккаунт был заблокирован администратором!**\n\nВы больше не можете использовать бота.")
            await message.answer(f"✅ Пользователь @{users[user_id]['username']} (ID: {user_id}) заблокирован!")
    
    elif action == "unban":
        if not users[user_id].get("banned", False):
            await message.answer(f"⚠️ Пользователь @{users[user_id]['username']} (ID: {user_id}) не заблокирован!")
        else:
            users[user_id]["banned"] = False
            save_data()
            await bot.send_message(user_id, "✅ **Ваш аккаунт был разблокирован!**\n\nВы снова можете пользоваться ботом.")
            await message.answer(f"✅ Пользователь @{users[user_id]['username']} (ID: {user_id}) разблокирован!")
    
    await state.clear()
    await message.answer("🔧 Панель администратора:", reply_markup=admin_main_menu())

@dp.callback_query(F.data == "admin_banned_list")
async def admin_banned_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    banned_users = []
    for uid, data in users.items():
        if data.get("banned", False):
            banned_users.append((uid, data))
    
    if not banned_users:
        await callback.message.edit_text(
            "📋 **Список заблокированных пользователей**\n\n"
            "Нет заблокированных пользователей.",
            parse_mode="Markdown",
            reply_markup=admin_ban_menu()
        )
        await callback.answer()
        return
    
    text = "🚫 **СПИСОК ЗАБЛОКИРОВАННЫХ ПОЛЬЗОВАТЕЛЕЙ**\n\n"
    for uid, data in banned_users:
        text += f"🆔 ID: `{uid}`\n👤 Username: @{data['username']}\n💰 Баланс: ${data['balance']:.2f}\n\n"
    
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=admin_ban_menu())
    await callback.answer()

# ========== МАГАЗИН ==========
@dp.callback_query(F.data == "shop")
async def open_shop(callback: CallbackQuery):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "🛒 **Добро пожаловать в SHOP WWH!**\n\n"
        "Здесь вы можете приобрести базы данных карт.\n"
        "Выберите товар из списка:",
        parse_mode="Markdown",
        reply_markup=shop_keyboard(0)
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("shop_page_"))
async def shop_page(callback: CallbackQuery):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    page = int(callback.data.split("_")[2])
    await callback.message.edit_text(
        "🛒 **SHOP WWH**\n\nВыберите товар:",
        parse_mode="Markdown",
        reply_markup=shop_keyboard(page)
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("shop_item_"))
async def show_item_detail(callback: CallbackQuery):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    item_id = int(callback.data.split("_")[2])
    item = next((i for i in SHOP_ITEMS if i["id"] == item_id), None)
    
    if not item:
        await callback.answer("Товар не найден!")
        return
    
    page = 0
    for i, it in enumerate(SHOP_ITEMS):
        if it["id"] == item_id:
            page = i // ITEMS_PER_PAGE
            break
    
    text = (f"📦 **{item['name']}**\n\n"
            f"📊 **Количество карт:** {item['card_count']}\n"
            f"💰 **Цена:** ${item['price']}\n\n"
            f"📝 **Описание:**\n{item['description']}")
    
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=item_detail_keyboard(item_id, page))
    await callback.answer()

@dp.callback_query(F.data.startswith("buy_item_"))
async def buy_item_start(callback: CallbackQuery, state: FSMContext):
    global payment_counter
    
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    user_id = callback.from_user.id
    item_id = int(callback.data.split("_")[2])
    item = next((i for i in SHOP_ITEMS if i["id"] == item_id), None)
    
    if not item:
        await callback.answer("Товар не найден!")
        return
    
    if user_id not in users:
        await callback.answer("Вы не авторизованы!", show_alert=True)
        return
    
    payment_counter += 1
    payment_id = payment_counter
    
    pending_payments[payment_id] = {
        "user_id": user_id,
        "item_id": item_id,
        "item_name": item['name'],
        "card_count": item['card_count'],
        "amount": item['price'],
        "status": "pending"
    }
    save_data()
    
    payment_text = (f"💳 **Оплата товара**\n\n"
                    f"📦 Товар: {item['name']}\n"
                    f"📊 Количество карт: {item['card_count']}\n"
                    f"💰 Сумма к оплате: ${item['price']}\n\n"
                    f"💎 **Реквизиты для оплаты TRC20:**\n"
                    f"`{TRC20_WALLET}`\n\n"
                    f"⚠️ После перевода нажмите кнопку **«Я оплатил»**\n"
                    f"Оплата проверяется администратором вручную.")
    
    await callback.message.edit_text(payment_text, parse_mode="Markdown", reply_markup=payment_keyboard(payment_id))
    await callback.answer()

@dp.callback_query(F.data.startswith("paid_"))
async def user_paid(callback: CallbackQuery, state: FSMContext):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    payment_id = int(callback.data.split("_")[1])
    payment = pending_payments.get(payment_id)
    
    if not payment or payment['status'] != 'pending':
        await callback.answer("Платеж не найден или уже обработан!", show_alert=True)
        return
    
    user_id = callback.from_user.id
    if payment['user_id'] != user_id:
        await callback.answer("Это не ваш платеж!", show_alert=True)
        return
    
    admin_text = (f"💸 **НОВАЯ ОПЛАТА ОЖИДАЕТ ПОДТВЕРЖДЕНИЯ**\n\n"
                  f"🆔 Платеж #{payment_id}\n"
                  f"👤 Пользователь: @{users[user_id]['username']} (ID: {user_id})\n"
                  f"📦 Товар: {payment['item_name']}\n"
                  f"💰 Сумма: ${payment['amount']}\n\n"
                  f"Пользователь сообщил об оплате.\n"
                  f"Проверьте поступление средств и подтвердите.")
    
    await bot.send_message(ADMIN_ID, admin_text, reply_markup=admin_payment_keyboard(payment_id))
    
    await callback.message.edit_text(
        "✅ **Запрос на подтверждение оплаты отправлен администратору!**\n\n"
        "Ожидайте проверки. После подтверждения вы получите базу данных.",
        parse_mode="Markdown"
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("confirm_payment_"))
async def admin_confirm_payment(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    payment_id = int(callback.data.split("_")[2])
    payment = pending_payments.get(payment_id)
    
    if not payment or payment['status'] != 'pending':
        await callback.answer("Платеж не найден или уже обработан!", show_alert=True)
        return
    
    payment['status'] = 'completed'
    user_id = payment['user_id']
    card_count = payment['card_count']
    
    if is_banned(user_id):
        await callback.message.edit_text(f"⚠️ Пользователь забанен! Платеж #{payment_id} нельзя подтвердить.")
        return
    
    cards = generate_random_cards(card_count)
    
    cards_text = f"✅ **Оплата подтверждена!**\n\n📦 Товар: {payment['item_name']}\n\n💳 **Ваши реквизиты карт:**\n\n"
    for i, card in enumerate(cards, 1):
        cards_text += f"🎴 **Карта #{i}**\n"
        cards_text += f"📇 Номер: `{card['number']}`\n"
        cards_text += f"📅 Срок: `{card['expiry']}`\n"
        cards_text += f"🔐 CVV: `{card['cvv']}`\n\n"
    
    await bot.send_message(user_id, cards_text, parse_mode="Markdown")
    await bot.send_message(user_id, "🎉 Спасибо за покупку! Хорошего дня!")
    
    await callback.message.edit_text(f"✅ Платеж #{payment_id} подтвержден! Пользователь получил базу данных.")
    
    del pending_payments[payment_id]
    save_data()
    await callback.answer()

@dp.callback_query(F.data.startswith("reject_payment_"))
async def admin_reject_payment(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    payment_id = int(callback.data.split("_")[2])
    payment = pending_payments.get(payment_id)
    
    if not payment or payment['status'] != 'pending':
        await callback.answer("Платеж не найден или уже обработан!", show_alert=True)
        return
    
    payment['status'] = 'rejected'
    user_id = payment['user_id']
    
    await bot.send_message(user_id, "❌ **Оплата не подтверждена!**\n\nСредства не поступили на кошелек. Попробуйте еще раз или обратитесь в поддержку.")
    
    await callback.message.edit_text(f"❌ Платеж #{payment_id} отклонен!")
    
    del pending_payments[payment_id]
    save_data()
    await callback.answer()

@dp.callback_query(F.data == "admin_pending_payments")
async def admin_show_pending_payments(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    pending = {k: v for k, v in pending_payments.items() if v['status'] == 'pending'}
    
    if not pending:
        await callback.message.edit_text("📭 Нет платежей, ожидающих подтверждения.", reply_markup=admin_main_menu())
        await callback.answer()
        return
    
    text = "💸 **ПЛАТЕЖИ, ОЖИДАЮЩИЕ ПОДТВЕРЖДЕНИЯ**\n\n"
    for pid, pay in pending.items():
        text += f"🆔 #{pid} | @{users[pay['user_id']]['username']} | ${pay['amount']}\n"
    
    await callback.message.edit_text(text, reply_markup=admin_main_menu())
    await callback.answer()

# ========== ОСТАЛЬНЫЕ ХЕНДЛЕРЫ ==========
@dp.callback_query(F.data == "manual")
async def show_manual(callback: CallbackQuery):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "📖 **Мануал по работе с ботом**\n\n"
        "Нажмите на ссылку ниже, чтобы открыть подробную инструкцию:\n\n"
        "🔗 [Manual po vbivu](https://telegra.ph/Manual-po-vbivu-04-15)\n\n"
        "Там вы найдете:\n"
        "• Основы безопасности\n"
        "• Пошаговый процесс работы\n"
        "• Различия между 2DS и 3DS\n"
        "• И многое другое!",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Открыть мануал", url="https://telegra.ph/Manual-po-vbivu-04-15")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
        ])
    )
    await callback.answer()

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    total_users = len(users)
    total_balance = sum(u['balance'] for u in users.values())
    total_logs = sum(u['logs_count'] for u in users.values())
    total_profit = sum(u['profit_sum'] for u in users.values())
    banned_count = sum(1 for u in users.values() if u.get("banned", False))
    
    stats_text = (f"📊 **СТАТИСТИКА БОТА**\n\n"
                  f"👥 Всего пользователей: {total_users}\n"
                  f"🚫 Забаненных: {banned_count}\n"
                  f"💰 Общий баланс: ${total_balance:.2f}\n"
                  f"📊 Всего логов: {total_logs}\n"
                  f"💵 Общая сумма профитов: ${total_profit:.2f}")
    
    await callback.message.edit_text(stats_text, reply_markup=admin_main_menu())
    await callback.answer()

@dp.callback_query(F.data == "admin_users_list")
async def admin_users_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    if not users:
        await callback.message.edit_text("📭 Нет зарегистрированных пользователей.", reply_markup=admin_main_menu())
        await callback.answer()
        return
    
    users_text = "📋 **СПИСОК ПОЛЬЗОВАТЕЛЕЙ**\n\n"
    for uid, data in users.items():
        banned_status = "🚫 ЗАБАНЕН" if data.get("banned", False) else "✅ АКТИВЕН"
        users_text += f"🆔 ID: `{uid}`\n👤 Username: @{data['username']}\n💰 Баланс: ${data['balance']:.2f}\n💎 Кошелек: {data['wallet']}\n📊 Логов: {data['logs_count']}\n{banned_status}\n\n"
    
    await callback.message.edit_text(users_text, parse_mode="Markdown", reply_markup=admin_main_menu())
    await callback.answer()

@dp.callback_query(F.data == "admin_bind_wallet")
async def admin_bind_wallet_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    await callback.message.edit_text("🔗 **Привязка кошелька TRC20**\n\nВведите ID пользователя (число):")
    await state.set_state(AdminBindWalletState.waiting_for_user_id)
    await callback.answer()

@dp.message(AdminBindWalletState.waiting_for_user_id)
async def admin_get_user_id(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет прав!")
        return
    
    try:
        user_id = int(message.text.strip())
        if user_id not in users:
            await message.answer("❌ Пользователь с таким ID не найден! Попробуйте снова:")
            return
        
        await state.update_data(target_user_id=user_id)
        await message.answer(f"✅ Найден пользователь: @{users[user_id]['username']}\n\nТеперь отправьте адрес TRC20 кошелька:")
        await state.set_state(AdminBindWalletState.waiting_for_wallet_address)
    except ValueError:
        await message.answer("❌ Некорректный ID! Введите число:")

@dp.message(AdminBindWalletState.waiting_for_wallet_address)
async def admin_set_wallet(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет прав!")
        return
    
    data = await state.get_data()
    user_id = data.get('target_user_id')
    wallet_address = message.text.strip()
    
    users[user_id]["wallet"] = wallet_address
    save_data()
    
    await bot.send_message(user_id, f"✅ **Ваш кошелек TRC20 привязан!**\n\n💎 Адрес: `{wallet_address}`\n\nТеперь вы можете выводить средства.", parse_mode="Markdown")
    
    await message.answer(f"✅ Кошелек успешно привязан пользователю @{users[user_id]['username']} (ID: {user_id})!\n\n💎 Адрес: {wallet_address}")
    await message.answer("🔧 Панель администратора:", reply_markup=admin_main_menu())
    await state.clear()

@dp.callback_query(F.data == "apply")
async def apply_team(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    if user_id in pending_applications:
        await callback.answer("Заявка уже отправлена и ожидает рассмотрения!", show_alert=True)
        return
    if user_id in users and users[user_id].get("status") == "approved":
        await callback.answer("Вы уже в команде!", show_alert=True)
        return

    pending_applications[user_id] = callback.from_user.username or callback.from_user.first_name
    save_data()
    await bot.send_message(ADMIN_ID, f"📬 Новая заявка!\nОт: @{pending_applications[user_id]}\nID: {user_id}", reply_markup=admin_panel())
    await callback.message.edit_text("✅ Заявка отправлена! Ожидайте решения администратора.")
    await callback.answer()

@dp.callback_query(F.data == "admin_accept")
async def accept_application(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    if not pending_applications:
        await callback.message.edit_text("Нет активных заявок.")
        return

    user_id = list(pending_applications.keys())[0]
    username = pending_applications.pop(user_id)

    users[user_id] = {
        "wallet": "не привязан",
        "logs_count": 0,
        "profit_sum": 0.0,
        "balance": 0.0,
        "status": "approved",
        "username": username,
        "banned": False
    }
    save_data()

    await bot.send_message(user_id, "🎉 Поздравляю! Ваша заявка принята!\n\n⚠️ **Для привязки кошелька TRC20 обратитесь в поддержку: @xmlwezzy**")
    await callback.message.edit_text(f"✅ Заявка от {username} принята!")
    await callback.answer()

@dp.callback_query(F.data == "admin_reject")
async def reject_application(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    if not pending_applications:
        await callback.message.edit_text("Нет активных заявок.")
        return

    user_id = list(pending_applications.keys())[0]
    username = pending_applications.pop(user_id)
    await bot.send_message(user_id, "❌ К сожалению, ваша заявка отклонена.")
    await callback.message.edit_text(f"❌ Заявка от {username} отклонена.")
    save_data()
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    data = users.get(user_id)
    if not data or data.get("status") != "approved":
        await callback.answer("Доступ запрещен", show_alert=True)
        return

    text = (f"👤 Личный кабинет\n"
            f"🆔 User ID: {user_id}\n"
            f"💰 Баланс: ${data['balance']:.2f}\n"
            f"📊 Успешных логов: {data['logs_count']}\n"
            f"💵 Сумма профитов: ${data['profit_sum']:.2f}\n"
            f"📈 % с профита: 50%\n"
            f"💎 Кошелек TRC20: {data['wallet']}\n\n"
            f"⚠️ Для привязки/смены кошелька напишите: @xmlwezzy")

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Вывести средства", callback_data="withdraw")],
        [InlineKeyboardButton(text="❓ Поддержка", callback_data="support")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
    ])
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "withdraw")
async def withdraw(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    balance = users[user_id]["balance"]
    
    if balance <= 0:
        await callback.answer("❌ Недостаточно средств для вывода!", show_alert=True)
        return
    
    if users[user_id]["wallet"] == "не привязан":
        await callback.answer("⚠️ Сначала привяжите кошелек TRC20 в поддержке: @xmlwezzy", show_alert=True)
        return
    
    await state.update_data(withdraw_user_id=user_id, withdraw_amount=balance)
    
    admin_text = (f"💸 **ЗАПРОС НА ВЫВОД СРЕДСТВ**\n\n"
                  f"👤 Пользователь: @{users[user_id]['username']}\n"
                  f"🆔 ID: {user_id}\n"
                  f"💰 Сумма вывода: ${balance:.2f}\n"
                  f"💎 Кошелек TRC20: `{users[user_id]['wallet']}`\n\n"
                  f"⬇️ Отправьте чек пользователю:")
    
    await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
    await callback.message.edit_text("🔄 Запрос на вывод отправлен администратору. Ожидайте чек...")
    await callback.answer()
    await state.set_state(WithdrawState.waiting_for_admin_check)

@dp.message(WithdrawState.waiting_for_admin_check, F.chat.id == ADMIN_ID)
async def admin_send_check(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user_id = data.get("withdraw_user_id")
    amount = data.get("withdraw_amount")
    
    if not user_id or not amount:
        await message.answer("❌ Ошибка: данные запроса не найдены.")
        await state.clear()
        return
    
    if is_banned(user_id):
        await message.answer("❌ Пользователь забанен! Вывод невозможен.")
        await state.clear()
        return
    
    if message.text:
        await bot.send_message(user_id, f"🧾 Ваш чек на сумму ${amount:.2f}:\n\n{message.text}\n\n✅ Средства списаны с баланса.")
    elif message.photo:
        caption = f"🧾 Ваш чек на сумму ${amount:.2f}:\n\n✅ Средства списаны с баланса."
        await bot.send_photo(user_id, message.photo[-1].file_id, caption=caption)
    elif message.document:
        caption = f"🧾 Ваш чек на сумму ${amount:.2f}:\n\n✅ Средства списаны с баланса."
        await bot.send_document(user_id, message.document.file_id, caption=caption)
    else:
        await message.answer("❌ Отправьте текст, фото или файл с чеком.")
        return
    
    users[user_id]["balance"] = 0
    save_data()
    await message.answer(f"✅ Чек отправлен пользователю @{users[user_id]['username']} (ID: {user_id}). Баланс списан.")
    await state.clear()

@dp.callback_query(F.data == "work_panel")
async def work_panel(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    if users[user_id]["wallet"] == "не привязан":
        await callback.answer("⚠️ Сначала привяжите кошелек в поддержке!", show_alert=True)
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 История отработок", callback_data="history")],
        [InlineKeyboardButton(text="🚀 Отработка", callback_data="new_work")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
    ])
    await callback.message.edit_text("💼 Панель отработки:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "history")
async def show_history(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    history_text = f"📜 История отработок (ID {user_id}):\n\n"
    if users[user_id]["logs_count"] == 0:
        history_text += "Пока нет успешных отработок."
    else:
        history_text += f"✅ Успешных логов: {users[user_id]['logs_count']}\n"
        history_text += f"💵 Общая сумма профитов: ${users[user_id]['profit_sum']:.2f}"
    await callback.message.edit_text(history_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="work_panel")]]))
    await callback.answer()

@dp.callback_query(F.data == "new_work")
async def choose_region(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=reg, callback_data=f"region_{reg}")] for reg in regions])
    await callback.message.edit_text("🌍 Выберите регион:", reply_markup=keyboard)
    await state.set_state(ApplyState.waiting_for_region)
    await callback.answer()

@dp.callback_query(ApplyState.waiting_for_region, F.data.startswith("region_"))
async def process_region(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    
    if is_banned(user_id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    region = callback.data.split("_")[1]
    await state.update_data(region=region)
    await callback.message.edit_text(f"🎲 Выбран регион: {region}\n\n🔄 Создание кассового платежа...")
    await asyncio.sleep(2)
    
    example_message = (
        "📝 **Укажите данные карты в формате:**\n\n"
        "`4532756941802357 12/27 456`\n\n"
        "📌 Формат: 16 цифр, пробел, месяц/год (MM/YY), пробел, 3 цифры CVV"
    )
    await callback.message.edit_text(example_message, parse_mode="Markdown")
    await state.set_state(ApplyState.waiting_for_data)
    await callback.answer()

@dp.message(ApplyState.waiting_for_data)
async def process_work(message: types.Message, state: FSMContext):
    global card_request_counter
    
    user_id = message.from_user.id
    
    if is_banned(user_id):
        await message.answer("❌ Вы забанены и не можете использовать бота!")
        return
    
    data = await state.get_data()
    region = data.get("region")
    
    card_data = message.text.strip()
    
    if not CARD_PATTERN.match(card_data):
        error_message = (
            "❌ **Неверный формат данных!**\n\n"
            "Пожалуйста, введите данные в правильном формате:\n"
            "`4532756941802357 12/27 456`\n\n"
            "📌 Формат: 16 цифр, пробел, месяц/год (MM/YY), пробел, 3 цифры CVV"
        )
        await message.answer(error_message, parse_mode="Markdown")
        return
    
    await message.answer("📤 Отправка кассового платежа...")
    await asyncio.sleep(1.5)
    await message.answer("⚙️ Обработка кассового платежа...")
    await asyncio.sleep(2)
    await message.answer("⏳ Ожидание ответа от платежного сервиса...")
    await asyncio.sleep(2)
    await message.answer("🔄 Ожидание ответа...")
    await asyncio.sleep(1.5)
    
    card_request_counter += 1
    request_id = card_request_counter
    
    pending_card_requests[request_id] = {
        'user_id': user_id,
        'region': region,
        'card_data': card_data,
        'status': 'pending'
    }
    save_data()
    
    admin_notify = (f"💳 **НОВАЯ ЗАЯВКА НА РЕКВИЗИТЫ**\n\n"
                    f"🆔 Заявка #{request_id}\n"
                    f"👤 Пользователь: @{users[user_id]['username']} (ID: {user_id})\n"
                    f"🌍 Регион: {region}\n"
                    f"💳 Данные: `{card_data}`\n\n"
                    f"📋 Для обработки перейдите в раздел 'Заявки на реквизиты'")
    
    await bot.send_message(ADMIN_ID, admin_notify, parse_mode="Markdown")
    
    await message.answer("⏳ **Ожидание ответа от платежной системы...**\n\nРезультат будет известен через несколько секунд.")
    
    await state.clear()

@dp.callback_query(F.data == "admin_card_requests")
async def admin_card_requests_menu_handler(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    await callback.message.edit_text("💳 **Управление заявками на реквизиты**\n\nЗдесь вы можете одобрять или отклонять заявки пользователей.", reply_markup=admin_card_requests_menu())
    await callback.answer()

def admin_card_requests_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список заявок", callback_data="admin_show_requests")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
    ])

@dp.callback_query(F.data == "admin_show_requests")
async def admin_show_requests(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    if not pending_card_requests:
        await callback.message.edit_text("📭 Нет активных заявок на реквизиты.", reply_markup=admin_card_requests_menu())
        await callback.answer()
        return
    
    requests_text = "💳 **АКТИВНЫЕ ЗАЯВКИ НА РЕКВИЗИТЫ**\n\n"
    for req_id, data in pending_card_requests.items():
        if data['status'] == 'pending':
            requests_text += (f"🆔 Заявка #{req_id}\n"
                             f"👤 Пользователь: @{users[data['user_id']]['username']} (ID: {data['user_id']})\n"
                             f"🌍 Регион: {data['region']}\n"
                             f"💳 Данные: `{data['card_data']}`\n\n")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Одобрить заявку", callback_data="admin_approve_card")],
        [InlineKeyboardButton(text="❌ Отклонить заявку", callback_data="admin_reject_card")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_card_requests")]
    ])
    
    await callback.message.edit_text(requests_text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "admin_approve_card")
async def admin_approve_card_start(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    if not pending_card_requests:
        await callback.answer("Нет активных заявок!", show_alert=True)
        return
    
    await callback.message.edit_text("💳 **Одобрение заявки**\n\nВведите номер заявки, которую хотите одобрить:")
    await callback.answer()

@dp.callback_query(F.data == "admin_reject_card")
async def admin_reject_card_start(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    if not pending_card_requests:
        await callback.answer("Нет активных заявок!", show_alert=True)
        return
    
    await callback.message.edit_text("❌ **Отклонение заявки**\n\nВведите номер заявки, которую хотите отклонить:")
    await callback.answer()

@dp.message(lambda msg: msg.from_user.id == ADMIN_ID and msg.text and msg.text.isdigit())
async def admin_process_card_decision(message: types.Message):
    req_id = int(message.text.strip())
    
    if req_id not in pending_card_requests or pending_card_requests[req_id]['status'] != 'pending':
        await message.answer("❌ Заявка с таким номером не найдена или уже обработана!")
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Одобрить", callback_data=f"card_approve_{req_id}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"card_reject_{req_id}")]
    ])
    await message.answer(f"Что сделать с заявкой #{req_id}?", reply_markup=keyboard)

@dp.callback_query(lambda c: c.data.startswith("card_approve_"))
async def admin_approve_card(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    req_id = int(callback.data.split("_")[2])
    request = pending_card_requests.get(req_id)
    
    if not request or request['status'] != 'pending':
        await callback.answer("Заявка не найдена или уже обработана!", show_alert=True)
        return
    
    user_id = request['user_id']
    
    if is_banned(user_id):
        await callback.message.edit_text(f"⚠️ Пользователь забанен! Заявку #{req_id} нельзя одобрить.")
        return
    
    request['status'] = 'approved'
    region = request['region']
    spent = generate_realistic_amount()
    
    await bot.send_message(user_id, "✅ **РЕЗУЛЬТАТ ОБРАБОТКИ**\n\n"
                           f"💰 Сумма: ${spent:.2f}\n"
                           f"🌍 Регион: {region}\n\n"
                           f"Статус: УСПЕШНО")
    
    profit = spent * 0.5
    users[user_id]["balance"] += profit
    users[user_id]["logs_count"] += 1
    users[user_id]["profit_sum"] += spent
    save_data()
    
    await bot.send_message(user_id, f"🎉 Вам начислено ${profit:.2f} (50% от суммы профита)!")
    
    await callback.message.edit_text(f"✅ Заявка #{req_id} одобрена! Пользователю начислено ${profit:.2f}")
    
    del pending_card_requests[req_id]
    save_data()
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("card_reject_"))
async def admin_reject_card(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет прав!", show_alert=True)
        return
    
    req_id = int(callback.data.split("_")[2])
    request = pending_card_requests.get(req_id)
    
    if not request or request['status'] != 'pending':
        await callback.answer("Заявка не найдена или уже обработана!", show_alert=True)
        return
    
    request['status'] = 'rejected'
    user_id = request['user_id']
    
    await bot.send_message(user_id, "❌ **РЕЗУЛЬТАТ ОБРАБОТКИ**\n\n"
                           "Статус: НЕУСПЕШНО\n"
                           "Причина: ошибка платежного шлюза\n\n"
                           "Попробуйте другой регион.")
    
    await callback.message.edit_text(f"❌ Заявка #{req_id} отклонена!")
    
    del pending_card_requests[req_id]
    save_data()
    await callback.answer()

@dp.callback_query(F.data == "support")
async def support(callback: CallbackQuery):
    if is_banned(callback.from_user.id):
        await callback.answer("❌ Вы забанены!", show_alert=True)
        return
    
    await callback.message.edit_text("👨‍💻 Поддержка: @xmlwezzy\n\nПо всем вопросам обращайтесь сюда.")
    await callback.answer()

@dp.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id == ADMIN_ID:
        await callback.message.edit_text("🔧 Панель администратора:", reply_markup=admin_main_menu())
    else:
        if is_banned(user_id):
            await callback.message.edit_text("❌ Вы забанены и не можете использовать бота!")
        else:
            await callback.message.edit_text("Главное меню:", reply_markup=main_menu(user_id))
    await callback.answer()

@dp.callback_query(F.data == "no_action")
async def no_action(callback: CallbackQuery):
    await callback.answer("❌ Вы забанены! Обратитесь к администратору.", show_alert=True)

# ========== ЗАПУСК ==========
async def main():
    print("🤖 Бот запущен...")
    print(f"👑 Администратор: {ADMIN_ID}")
    print(f"🛒 В магазине {len(SHOP_ITEMS)} товаров")
    print(f"💎 TRC20 кошелек для оплаты: {TRC20_WALLET}")
    load_data()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())