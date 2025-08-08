import argparse
import asyncio

import aiohttp
from bs4 import BeautifulSoup

import sqlite3
import csv

from settings import BASE_URL, MARKET_URL, BASE_OUTPUT, TENDERS_LIMIT, USER_AGENT

headers = {
    'user-agent': USER_AGENT
}

tenders = []


async def get_page_data(session, page, items_count = None):
    async with session.get(url=f'{MARKET_URL}?page={page}', headers=headers) as response:
        response_text = await response.text()
        soup = BeautifulSoup(response_text, 'lxml')
        items = soup.find_all('article', class_='tender-row row')
        if not items_count:
            items_count = len(items)
        for i in range(items_count):
            tender_id = items[i].get('id')
            tender_name = items[i].find('a', class_='description tender-info__description tender-info__link')
            title = tender_name.get_text(strip=True)
            link = f'{BASE_URL}/{tender_name.get('href')}'
            
            start_date = items[i].find('span', class_='tender__date-start').get_text(strip=True).split('\xa0')[-1]
            end = items[i].find('span', class_='tender__countdown-text')
            
            end_date = end.find('span', class_='black').get_text(strip=True)
            time_end = end.find('span', class_='tender__countdown-container')
            
            if time_end:
                time_end = time_end.get_text(strip=True)
            
            location = items[i].find('div', class_='delivery-address-column')
            region = location.find('a', class_='tender__region-link')
            loc = location.find('div', class_='tender-address').get_text(strip=True)
            if region:
                locality = f'{region.get_text(strip=True)}, {loc}'
            else:
                locality = loc
            
            start_price = items[i].find('div', class_='starting-price__price').get_text(strip=True)
            if start_price != '-':
                start_price = start_price[:len(start_price)-2]
            
            branches_links = items[i].find_all('a', class_='list-branches__link')
            branches = ''
            for branch in branches_links:
                branches =branches + branch.get_text(strip=True) + '; '
            branches = branches[:len(branches)-2]
            
            tenders.append(
                {
                    'tender_id': tender_id,
                    'title': title,
                    'link': link,
                    'start_date': start_date,
                    'end_date': end_date,
                    'time_end': time_end,
                    'locality': locality,
                    'start_price': start_price,
                    'branches': branches
                }
            )


async def get_gathered_data(limit):
    async with aiohttp.ClientSession() as session:
        response = await session.get(url=MARKET_URL, headers=headers)
        soup = BeautifulSoup(await response.text(), 'lxml')
        
        items_count = len(soup.find_all('article', class_='tender-row row'))
        page_count = int(soup.find('ul', class_='pagination').find_all('li')[-1].find('a').get_text())
        total_items_count = min(page_count*items_count, limit)
        page_count = (total_items_count + items_count - 1) // items_count
        last_page_items_count = total_items_count % items_count if total_items_count % items_count else None
        
        tasks = []
        for page in range(1, page_count+1):
            if page == page_count:
                tasks.append(asyncio.create_task(get_page_data(session, page, last_page_items_count)))
            else:
                tasks.append(asyncio.create_task(get_page_data(session, page)))
                
        await asyncio.gather(*tasks)


def save_as_db(output):
    conn = sqlite3.connect(output)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tenders (
            tender_id TEXT,
            title TEXT,
            link TEXT,
            start_date TEXT,
            end_date TEXT,
            end_time_msk TEXT,
            locality TEXT,
            start_price REAL,
            branches TEXT
        )
    ''')
    
    cursor.execute("DELETE FROM tenders")

    for tender in tenders:
        cursor.execute('''
            INSERT INTO tenders (
                tender_id,
                title,
                link,
                start_date,
                end_date,
                end_time_msk,
                locality,
                start_price,
                branches
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            tender['tender_id'],
            tender['title'],
            tender['link'],
            tender['start_date'],
            tender['end_date'],
            tender['time_end'],
            tender['locality'],
            tender['start_price'],
            tender['branches']
        ))

    conn.commit()
    conn.close()
  

def save_as_csv(output):
    with open(output, 'w', newline='') as file:
        writer = csv.writer(file, delimiter=';')
        writer.writerow(
            [
                'Номер тендера',
                'Название тендера',
                'Ссылка',
                'Дата старта',
                'Дата завершения',
                'Время завершения (МСК)',
                'Место поставки',
                'Стартовая цена (руб.)',
                'Отрасли'
            ]
        )
        for tender in tenders:
            writer.writerow(tender.values())


def main(limit, output):
    try:
        limit = abs(int(limit))
    except:
        limit = TENDERS_LIMIT
    
    if not output:
        output = BASE_OUTPUT
    
    asyncio.run(get_gathered_data(limit))
    
    try:
        if output.endswith('.csv'):
            save_as_csv(output)
        elif output.endswith('.db'):
            save_as_db(output)
        else:
            raise Exception()
    except:
        print(f'Указанный путь для выходного файла некорректен (такого пути не существует или указано неверное расширение): {output}')
        print(f'Информация о тендерах будет сохранена в файле по умолчанию: {BASE_OUTPUT}')
        output = BASE_OUTPUT
        save_as_csv(output)
    
    print(f'Обработано {len(tenders)} тендеров')
    print(f'Информация сохранена в {output}')


parser = argparse.ArgumentParser()
parser.add_argument('-m', '--max')
parser.add_argument('-o', '--output')


if __name__ == '__main__':
    args = parser.parse_args()
    main(args.max, args.output)