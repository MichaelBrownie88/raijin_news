import asyncio
import json
import os
import requests
from bs4 import BeautifulSoup
from telegram import Bot

# ==========================================
# ОСНОВНЫЕ НАСТРОЙКИ
# ==========================================
TELEGRAM_BOT_TOKEN = "ВАШ_ТОКЕН_БОТА"
TELEGRAM_CHAT_ID = "ВАШ_ID_КАНАЛА"  # Например, -1001234567890 или @channelname

SITE_URL = "https://phoenixnews.io/"
SENT_NEWS_FILE = "sent_news.json"
CHECK_INTERVAL_SECONDS = 1  # Интервал проверки сайта

def load_sent_news():
    """Загружает список отправленных новостей из файла."""
    if os.path.exists(SENT_NEWS_FILE):
        try:
            with open(SENT_NEWS_FILE, "r", encoding="utf-8") as f:
                # Используем множество (set) для быстрого поиска
                return set(json.load(f))
        except Exception as e:
            print(f"[ОШИБКА ДАННЫХ] Не удалось загрузить кэш: {e}")
            return set()
    return set()

def save_sent_news(sent_news):
    """Сохраняет список отправленных новостей в файл."""
    try:
        with open(SENT_NEWS_FILE, "w", encoding="utf-8") as f:
            # Сохраняем в JSON как список
            json.dump(list(sent_news), f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"[ОШИБКА СОХРАНЕНИЯ] Не удалось записать файл: {e}")

def fetch_and_parse_news():
    """Скачивает страницу и извлекает список новостей."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(SITE_URL, headers=headers, timeout=10)
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"[ОШИБКА СЕТИ] Невозможно получить доступ к сайту: {e}")
        return []

    try:
        soup = BeautifulSoup(response.text, "html.parser")
        parsed_news = []
        
        # ВНИМАНИЕ: Теги ('article', 'h2' и т.д.) зависят от верстки сайта.
        # Если сайт имеет другую разметку, вам нужно будет изменить этот блок.
        # Например, soup.find_all("div", class_="post-item") 
        articles = soup.find_all("article") 
        
        # Если тег article не используется, попробуем искать ссылки
        if not articles:
            print("[ВНИМАНИЕ] Не удалось найти теги <article>. Проверьте структуру HTML.")
            return []

        for article in articles:
            title_element = article.find(["h1", "h2", "h3"])
            link_element = article.find("a")
            p_element = article.find("p")
            time_element = article.find("time")

            if title_element and link_element:
                title = title_element.get_text(strip=True)
                link = link_element.get("href", "")
                
                # Если ссылка относительная (например, /news/123), делаем её абсолютной
                if link and not link.startswith("http"):
                    # Убираем лишние слеши при склейке
                    link = SITE_URL.rstrip("/") + "/" + link.lstrip("/")
                
                text = p_element.get_text(strip=True) if p_element else ""
                pub_time = time_element.get_text(strip=True) if time_element else ""

                # Используем ссылку в качестве уникального ID
                news_id = link
                
                parsed_news.append({
                    "id": news_id,
                    "title": title,
                    "link": link,
                    "text": text,
                    "time": pub_time
                })
                
        return parsed_news
    except Exception as e:
        print(f"[ОШИБКА ПАРСЕРА] Сбой при обработке HTML: {e}")
        return []

async def main():
    print("[СТАРТ] Бот запущен. Страница парсится каждую 1 секунду...")
    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    sent_news = load_sent_news()
    
    while True:
        print("[ИНФО] Выполняется проверка сайта...", end="\r")
        news_list = fetch_and_parse_news()
        
        # Разворачиваем список, чтобы отправлять новости в хронологическом порядке (снизу вверх)
        news_list.reverse()
        
        for news in news_list:
            news_id = news["id"]
            
            # Если новость ещё не была отправлена
            if news_id not in sent_news:
                # Формируем текст
                message = f"<b>{news['title']}</b>\n\n"
                
                if news['time']:
                    message += f"<i>{news['time']}</i>\n\n"
                    
                if news['text']:
                    message += f"{news['text']}\n\n"
                    
                message += f"<a href='{news['link']}'>Читать источиник</a>"
                
                try:
                    # Отправляем в Telegram
                    await bot.send_message(
                        chat_id=TELEGRAM_CHAT_ID, 
                        text=message, 
                        parse_mode="HTML",
                        # disable_web_page_preview=True # раскомментируйте, если не хотите превью ссылки
                    )
                    
                    # Логируем успех
                    print(f"\n[ОТПРАВЛЕНО] Новая статья: {news['title']}")
                    
                    # Сохраняем в кэш
                    sent_news.add(news_id)
                    save_sent_news(sent_news)
                    
                    # Маленькая пауза, чтобы не получить лимит от Telegram (Flood Wait),
                    # если новостей за один раз пришло много
                    await asyncio.sleep(0.5)
                    
                except Exception as e:
                    print(f"\n[ОШИБКА TELEGRAM] Не удалось отправить сообщение: {e}")
        
        # Выжидаем ровно 1 секунду до следующего запроса страницы
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

if __name__ == "__main__":
    try:
        # Для корректной работы python-telegram-bot в Windows (начиная с python 3.8)
        if os.name == "nt":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[СТОП] Программа остановлена вручную.")
