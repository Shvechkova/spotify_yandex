"""
================================================================================
  ПРОТОТИП. КОД НА ВЫБРОС.
  Не импортировать, не развивать, не тащить в продакшен, не писать тесты.
  Живёт ровно до тех пор, пока не ответит на свой вопрос.
================================================================================

ВОПРОС: отдаёт ли Яндекс.Музыка ISRC — международный код записи?

ОТВЕТ (15.09.2026): НЕТ. Проверено пять эндпойнтов, поиск по строке ISRC даёт
ноль результатов. Подробности и остальные находки — docs/research/yandex-catalogue-probe.md
Вопрос закрыт, скрипт своё отработал.

ПОПУТНО ВЫЯСНИЛОСЬ: поиск работает БЕЗ ТОКЕНА. Части 1-3 запускаются без всякой
авторизации, device flow ниже нужен только если захочется потрогать личные данные.

Зачем: у Spotify ISRC есть (поле external_ids.isrc, подтверждено). Если он есть
и у Яндекса, сопоставление треков сводится к сверке кодов, и нечёткое сравнение
названий остаётся запасным путём. Если нет — вся тяжесть ложится на нормализацию
строк. Это две разные спеки, поэтому проверяем до того, как писать.

Попутно выясняем:
  - сколько кандидатов отдаёт поиск Яндекса (у Spotify в dev mode всего 10);
  - что лежит в поле version (отделяет ли Яндекс "Remastered" от названия);
  - принимает ли поиск строку ISRC как запрос;
  - как вообще выглядит объект трека целиком.

ЗАПУСК:
    pip install yandex-music
    python prototypes/yandex_isrc_spike.py

Токен: берётся из переменной окружения YANDEX_MUSIC_TOKEN, а если её нет —
скрипт запускает OAuth Device Flow и покажет короткий код.

ВАЖНО ПРО ТОКЕН. Экран согласия Яндекса скажет "Приложение Яндекс.Музыка", а не
имя этого скрипта: официального способа для сторонних приложений не существует,
используется client_id официального клиента. Подробности — docs/adr/0002.
Здесь это допустимо: свой аккаунт, личное некоммерческое использование.
Токен никуда не отправляется, кроме api.music.yandex.net.
Отозвать: id.yandex.ru -> управление аккаунтом -> подключённые приложения.
"""

import json
import os
import re
import sys
from datetime import datetime

import requests
from yandex_music import Client

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

API = 'https://api.music.yandex.net'

# Формат ISRC: 2 буквы страны, 3 знака регистранта, 2 цифры года, 5 цифр номера.
ISRC_RE = re.compile(r'[A-Z]{2}[A-Z0-9]{3}[0-9]{7}')

# Пробы подобраны под конкретные больные места сопоставления.
PROBES = [
    ('Bohemian Rhapsody', 'Queen', 'классика, много переизданий и ремастеров'),
    ('Smells Like Teen Spirit', 'Nirvana', 'западный мейнстрим'),
    ('Группа крови', 'Кино', 'кириллица'),
    ('Всё идёт по плану', 'Гражданская оборона', 'кириллица, длинное название'),
    ('Intro', 'The xx', 'короткое общее название - ловушка ложных совпадений'),
    ('SICKO MODE', 'Travis Scott', 'участники в названии, explicit'),
]

# Не проверено: коды взяты по памяти и могут быть неверными.
# Нужны только чтобы проверить, принимает ли поиск ISRC как запрос.
GUESSED_ISRCS = ['GBUM71029604', 'USGF19942501']


def get_token():
    token = os.environ.get('YANDEX_MUSIC_TOKEN')
    if token:
        print('Токен взят из YANDEX_MUSIC_TOKEN.\n')
        return token

    print('Переменная YANDEX_MUSIC_TOKEN не задана — запускаю Device Flow.\n')

    def on_code(code):
        print('=' * 70)
        print(f'  Открой:  {code.verification_url}')
        print(f'  Введи:   {code.user_code}')
        print('=' * 70)
        print('На экране Яндекса будет написано "Приложение Яндекс.Музыка".')
        print('Это ожидаемо, см. docs/adr/0002-yandex-music-access.md')
        print(f'Код живёт {code.expires_in} секунд. Жду...\n')

    oauth = Client().device_auth(on_code=on_code)
    print('\nТокен получен. Чтобы не повторять это каждый запуск:')
    print(f'  export YANDEX_MUSIC_TOKEN={oauth.access_token}\n')
    return oauth.access_token


def raw_get(token, path, **params):
    """Сырой запрос: нужен именно нетронутый JSON, модели библиотеки
    выбрасывают неизвестные поля, а нас интересует как раз неизвестное."""
    r = requests.get(
        f'{API}{path}',
        params=params,
        headers={'Authorization': f'OAuth {token}'},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def walk(node, path='$'):
    """Обходит JSON целиком, отдаёт пары (путь, значение) для листьев."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f'{path}.{k}')
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f'{path}[{i}]')
    else:
        yield path, node


def find_isrc(payload):
    """Ищет ISRC двумя способами: по имени поля и по формату значения."""
    by_key, by_value = [], []
    for path, value in walk(payload):
        if 'isrc' in path.lower():
            by_key.append((path, value))
        if isinstance(value, str) and ISRC_RE.fullmatch(value.strip()):
            by_value.append((path, value))
    return by_key, by_value


def main():
    token = get_token()
    dump = {}
    found_isrcs = []

    print('=' * 70)
    print('  ЧАСТЬ 1. Поиск: сколько кандидатов и что в них лежит')
    print('=' * 70)

    first_track_id = None
    for title, artist, why in PROBES:
        query = f'{artist} {title}'
        try:
            res = raw_get(token, '/search', text=query, type='track', page=0)
        except Exception as e:
            print(f'\n[{query}] ОШИБКА: {e}')
            continue

        tracks = (res.get('result') or {}).get('tracks') or {}
        items = tracks.get('results') or []
        dump[f'search: {query}'] = res

        print(f'\n[{query}]  ({why})')
        print(f'  всего в каталоге: {tracks.get("total")}, на странице: {len(items)}')

        if not items:
            print('  ничего не найдено')
            continue

        t = items[0]
        if first_track_id is None:
            first_track_id = t.get('id')
        artists = ', '.join(a.get('name', '?') for a in t.get('artists', []))
        albums = t.get('albums') or [{}]
        print(f'  1-й кандидат: {t.get("title")!r} - {artists}')
        print(f'    id={t.get("id")}  длительность={t.get("durationMs")} мс')
        print(f'    version={t.get("version")!r}   (отдельное поле для версии трека)')
        print(f'    альбом={albums[0].get("title")!r} год={albums[0].get("year")}')

        by_key, by_value = find_isrc(t)
        if by_key or by_value:
            print(f'    !!! ISRC: по имени поля {by_key}, по формату {by_value}')
            found_isrcs += [v for _, v in by_key + by_value if isinstance(v, str)]
        else:
            print('    ISRC в объекте поиска: НЕТ')

    print('\n' + '=' * 70)
    print('  ЧАСТЬ 2. Полный объект трека (богаче, чем в выдаче поиска)')
    print('=' * 70)

    if first_track_id:
        try:
            full = raw_get(token, '/tracks', **{'track-ids': first_track_id})
            dump[f'track: {first_track_id}'] = full
            by_key, by_value = find_isrc(full)
            result = full.get('result') or []
            keys = sorted((result[0] or {}).keys()) if result else []
            print(f'\nПоля полного объекта ({len(keys)} штук):')
            print('  ' + ', '.join(keys))
            print(f'\nISRC по имени поля: {by_key or "НЕТ"}')
            print(f'ISRC по формату значения: {by_value or "НЕТ"}')
            found_isrcs += [v for _, v in by_key + by_value if isinstance(v, str)]
        except Exception as e:
            print(f'ОШИБКА: {e}')

    print('\n' + '=' * 70)
    print('  ЧАСТЬ 3. Принимает ли поиск строку ISRC как запрос')
    print('=' * 70)

    for code in list(dict.fromkeys(found_isrcs)) + GUESSED_ISRCS:
        note = '' if code in found_isrcs else '  (код не проверен, взят наугад)'
        try:
            res = raw_get(token, '/search', text=code, type='track', page=0)
            items = ((res.get('result') or {}).get('tracks') or {}).get('results') or []
            dump[f'search-by-isrc: {code}'] = res
            if items:
                t = items[0]
                artists = ', '.join(a.get('name', '?') for a in t.get('artists', []))
                print(f'\n{code}{note}: НАШЁЛ -> {t.get("title")!r} - {artists}')
            else:
                print(f'\n{code}{note}: пусто')
        except Exception as e:
            print(f'\n{code}{note}: ОШИБКА {e}')

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'_dump-{stamp}.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(dump, f, ensure_ascii=False, indent=2)

    print('\n' + '=' * 70)
    print('  ВЕРДИКТ')
    print('=' * 70)
    if found_isrcs:
        print(f'  ISRC ЕСТЬ. Найденные коды: {sorted(set(found_isrcs))}')
        print('  -> сопоставление начинается со сверки кодов')
    else:
        print('  ISRC НЕ НАЙДЕН ни в выдаче поиска, ни в полном объекте трека.')
        print('  -> сопоставление придётся строить на нормализации названий,')
        print('     длительности и поле version')
    print(f'\n  Сырые ответы целиком: {out}')
    print('  (тоже мусор, удалить вместе со скриптом)')


if __name__ == '__main__':
    main()
