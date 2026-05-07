import telebot
import requests
from bs4 import BeautifulSoup
import re

# ========== НАСТРОЙКИ ==========
TELEGRAM_TOKEN = '8618251091:AAEQ0LU4FXJpoGB9tB7e9wXdxGV8nYPm7UY'  # Токен от BotFather
bot = telebot.TeleBot(TELEGRAM_TOKEN)

# ========== СЛОВАРЬ ДЛЯ РЕКОМЕНДАЦИЙ ПО СТРАХОВАНИЮ ==========
OKVED_INSURANCE_MAP = {
    '01': {'products': ['Сельхозстрахование', 'Спецтехника', 'Имущество'], 'reason': 'сельское хозяйство'},
    '10': {'products': ['Имущество', 'Товарные запасы', 'ОПО'], 'reason': 'пищевое производство'},
    '20': {'products': ['Экологическое страхование', 'ОПО', 'Имущество'], 'reason': 'химическое производство'},
    '41': {'products': ['СМР', 'ОПО', 'ГО строителя'], 'reason': 'строительные риски'},
    '45': {'products': ['ОСАГО', 'КАСКО', 'ГО автосервиса'], 'reason': 'автоторговля и ремонт'},
    '46': {'products': ['Товарные запасы', 'Имущество', 'Кредитные риски'], 'reason': 'оптовая торговля'},
    '47': {'products': ['Имущество', 'Товарные запасы'], 'reason': 'розничная торговля'},
    '49': {'products': ['КАСКО', 'ОСАГО', 'ГО перевозчика', 'Карго'], 'reason': 'грузоперевозки'},
    '55': {'products': ['Имущество', 'ГО отеля', 'ОПО'], 'reason': 'гостиничный бизнес'},
    '56': {'products': ['Имущество', 'ГО', 'ОПО'], 'reason': 'общественное питание'},
    '62': {'products': ['Киберстрахование', 'Имущество', 'Д&О'], 'reason': 'IT-компания'},
    '64': {'products': ['Д&О', 'Киберстрахование', 'Имущество'], 'reason': 'финансовый сектор'},
    '68': {'products': ['Имущество', 'ГО арендодателя'], 'reason': 'недвижимость'},
    '86': {'products': ['Профответственность', 'ДМС', 'Имущество'], 'reason': 'медицина'},
}
DEFAULT_PRODUCTS = ['Имущество', 'ГО', 'ОПО']
DEFAULT_REASON = 'стандартные корпоративные риски'

# ========== ФУНКЦИИ ПОИСКА И ПАРСИНГА ==========

def search_company_inn_by_name(name):
    """Ищет ИНН компании по названию через DaData"""
    try:
        url = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/party"
        headers = {"Content-Type": "application/json"}
        data = {"query": name, "count": 1}
        response = requests.post(url, headers=headers, json=data, timeout=10)
        if response.status_code == 200:
            result = response.json()
            if result.get('suggestions'):
                return result['suggestions'][0]['data']['inn']
    except Exception as e:
        print(f"DaData ошибка: {e}")
    return None

def get_company_info_rusprofile(inn):
    """Парсит Rusprofile.ru: название, адрес, руководитель, ОКВЭД, сайт"""
    try:
        url = f"https://rusprofile.ru/search?query={inn}"
        response = requests.get(url, timeout=15)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            link = soup.find('a', class_='company-link')
            if link:
                company_url = 'https://rusprofile.ru' + link.get('href')
                resp = requests.get(company_url, timeout=15)
                if resp.status_code == 200:
                    s = BeautifulSoup(resp.text, 'html.parser')
                    
                    # Название
                    name_tag = s.find('h1', {'itemprop': 'name'})
                    name = name_tag.text.strip() if name_tag else 'Не найдено'
                    
                    # Адрес
                    addr_tag = s.find('dd', {'itemprop': 'address'})
                    address = addr_tag.text.strip() if addr_tag else 'Не указан'
                    
                    # Руководитель
                    director_tag = s.find('a', {'itemprop': 'employee'})
                    director = director_tag.text.strip() if director_tag else 'Не указан'
                    
                    # ОКВЭД
                    okved_tag = s.find('dd', {'itemprop': 'activity'})
                    okved = okved_tag.text.strip() if okved_tag else 'Не указан'
                    
                    # Сайт
                    site_tag = s.find('a', {'itemprop': 'url'})
                    website = site_tag.text.strip() if site_tag else ''
                    
                    return {
                        'name': name,
                        'inn': inn,
                        'address': address,
                        'director': director,
                        'okved': okved,
                        'website': website
                    }
    except Exception as e:
        print(f'Rusprofile ошибка: {e}')
    return None

def get_contacts_from_website(website_url):
    """Парсит сайт компании: телефон, email"""
    contacts = {'phone': 'Не найден', 'email': 'Не найден'}
    if not website_url:
        return contacts
    
    if not website_url.startswith('http'):
        website_url = 'http://' + website_url
    
    try:
        response = requests.get(website_url, timeout=10, headers={'User-Agent': 'Mozilla/5.0'})
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            text = soup.get_text()
            
            # Поиск телефона
            phone_pattern = r'[\+\(]?\d[\d\s\-\(\)\+]{7,20}\d'
            phones = re.findall(phone_pattern, text)
            if phones:
                contacts['phone'] = phones[0].strip()
            
            # Поиск email
            email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
            emails = re.findall(email_pattern, text)
            if emails:
                contacts['email'] = emails[0].strip()
    except Exception as e:
        print(f"Ошибка парсинга сайта: {e}")
    
    return contacts

def get_revenue_simple(inn):
    """Пытается получить выручку через bo.nalog.gov.ru"""
    try:
        url = f"https://bo.nalog.gov.ru/search?query={inn}"
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        response = requests.get(url, headers=headers, timeout=15)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            company_link = soup.find('a', href=re.compile(r'/organization/\d+'))
            
            if company_link:
                company_url = 'https://bo.nalog.gov.ru' + company_link['href']
                resp = requests.get(company_url, headers=headers, timeout=15)
                
                if resp.status_code == 200:
                    rev_match = re.search(
                        r'Выручка\s*</dt>\s*<dd[^>]*>([\d\s]+)',
                        resp.text,
                        re.IGNORECASE | re.DOTALL
                    )
                    if rev_match:
                        revenue = rev_match.group(1).strip()
                        return revenue, '2023'
    except Exception as e:
        print(f"Ошибка получения выручки: {e}")
    
    return None, "Информация временно недоступна"

def recommend_insurance(okved_code):
    """Рекомендует страховые продукты на основе кода ОКВЭД"""
    if not okved_code or okved_code == 'Не указан':
        return DEFAULT_PRODUCTS, DEFAULT_REASON
    
    code_prefix = str(okved_code)[:2]
    if code_prefix in OKVED_INSURANCE_MAP:
        data = OKVED_INSURANCE_MAP[code_prefix]
        return data['products'], data['reason']
    
    return DEFAULT_PRODUCTS, DEFAULT_REASON

def analyze_company(query):
    """Главная функция: ищет компанию, парсит данные, собирает отчёт"""
    
    # 1. Определяем ИНН
    if query.isdigit() and len(query) in [10, 12]:
        inn = query
    else:
        inn = search_company_inn_by_name(query)
        if not inn:
            return None, "❌ Не удалось определить ИНН. Попробуйте ввести ИНН напрямую (10 или 12 цифр)."
    
    # 2. Получаем данные с Rusprofile
    company = get_company_info_rusprofile(inn)
    if not company:
        return None, f"❌ Не удалось найти компанию с ИНН {inn} в открытых реестрах."
    
    # 3. Парсим контакты с сайта
    contacts = get_contacts_from_website(company['website'])
    
    # 4. Получаем выручку
    revenue, year = get_revenue_simple(inn)
    revenue_text = f"{revenue} руб." if revenue else "Информация временно недоступна"
    
    # 5. Рекомендации по страхованию
    products, reason = recommend_insurance(company['okved'])
    
    # 6. Формируем отчёт
    report = f"""
🏢 **{company['name']}**

📌 **ИНН:** `{company['inn']}`
📍 **Адрес:** {company['address']}
👤 **Руководитель:** {company['director']}

🌐 **Сайт:** {company['website'] if company['website'] else 'Не найден'}
📞 **Телефон:** {contacts['phone']}
📧 **Email:** {contacts['email']}

💰 **Выручка ({year}):** {revenue_text}

📋 **ОКВЭД:** {company['okved']}

---
🏷️ **Рекомендации по страхованию:**

{chr(10).join(f'• {p}' for p in products)}

💡 **Почему:** {reason}

📞 *Для точного расчёта КП свяжитесь с андеррайтером*
"""
    return company, report

# ========== TELEGRAM ОБРАБОТЧИКИ ==========

@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id,
        "🤖 **Страховой помощник**\n\n"
        "Я ищу компании по ИНН или названию и собираю:\n"
        "• Реквизиты и руководителя\n"
        "• Контакты (с сайта)\n"
        "• Выручку из открытых источников\n"
        "• Рекомендации по страхованию на основе ОКВЭД\n\n"
        "📝 **Примеры:**\n"
        "`7707083893` — по ИНН Сбербанка\n"
        "`Сбербанк` — по названию\n\n"
        "Просто введите ИНН или название компании.",
        parse_mode='Markdown')

@bot.message_handler(func=lambda message: True)
def handle_query(message):
    query = message.text.strip()
    if not query:
        bot.reply_to(message, "❌ Введите ИНН или название компании.")
        return
    
    status = bot.send_message(message.chat.id, "🔍 Ищу компанию и анализирую данные...")
    
    company, report = analyze_company(query)
    
    if company:
        bot.edit_message_text(report, chat_id=status.chat.id, message_id=status.message_id,
                             parse_mode='Markdown')
    else:
        bot.edit_message_text(report, chat_id=status.chat.id, message_id=status.message_id,
                             parse_mode='Markdown')

print("✅ Бот успешно запущен!")
bot.infinity_polling()