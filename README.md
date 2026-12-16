# NIIKON BUST — Telegram Mini App

Telegram-бот с мини-аппом для магазина: каталог товаров, корзина, оформление заказов, админ-панель.

## Структура проекта

```
.
├── botApp.py          # Бот + Flask-сервер (API + раздача сайта)
├── index.html         # Фронтенд мини-аппа
├── catalog.json       # Каталог товаров
├── admins.json        # Список Telegram ID администраторов
├── orders.json        # Заказы (создаётся автоматически)
├── requirements.txt   # Зависимости Python
├── .env.example       # Шаблон переменных окружения
└── .gitignore
```

## Быстрый старт

1. **Создай файл `.env`** (на основе `.env.example`) и впиши токен бота:
   ```env
   BOT_TOKEN=123456:ABC-DEF...
   WEB_APP_URL=https://your-domain.com
   ```

2. **Установи зависимости:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Запусти:**
   ```bash
   python botApp.py
   ```

## Настройка Telegram-бота

1. Создай бота через [@BotFather](https://t.me/BotFather) и получи токен.
2. Установи кнопку меню:
   - `/setmenubutton` → выбери бота → введи URL твоего мини-аппа.
3. Установи команду `/start`:
   - `/setcommands` → выбери бота → `start - Открыть магазин`.

## Настройка админов

В файл `admins.json` впиши свой Telegram ID:
```json
{
  "admins": [123456789]
}
```

Узнать свой ID: [@userinfobot](https://t.me/userinfobot).

## Деплой

Мини-апп должен быть доступен по **HTTPS-адресу**. Варианты:

| Сервис | Примечание |
|--------|-----------|
| **Render.com** | Free-план, легко, нужен `requirements.txt` |
| **Railway.app** | Free-план с лимитами |
| **VPS (any)** | `python botApp.py` + nginx + certbot |
| **ngrok** | Только для тестов, не для прода |

### Пример: Render.com

1. Загрузи репозиторий на GitHub.
2. На [render.com](https://render.com) создай **Web Service**.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python botApp.py`
5. Добавь переменные окружения: `BOT_TOKEN`, `WEB_APP_URL`.

## API эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/` | Главная страница (index.html) |
| GET | `/api/catalog` | Получить каталог |
| POST | `/api/catalog` | Сохранить каталог (только админ) |
| GET | `/api/me?tg_id=...` | Проверить, админ ли пользователь |
| POST | `/api/order` | Оформить заказ |
| GET | `/api/orders` | Получить заказы (только админ) |

## Лицензия

Private / All rights reserved.
