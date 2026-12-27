# Карта Пульса

[На главную](../README.md) · [Запуск и настройка](setup.md) · [Открыть Пульс](https://music.shvechkova.ru/)

## От входа до лайка

| Задача | Где искать |
| --- | --- |
| Вход, подключение и хранение доступа | [Spotify](../src/spotify_yandex/source/spotify.py) · [Яндекс Музыка](../src/spotify_yandex/target/yandex.py) · [Шифрование](../src/spotify_yandex/crypto.py) |
| Поиск и сравнение записей | [Запросы к сервисам](../src/spotify_yandex/library.py) · [Правила совпадения](../src/spotify_yandex/matching.py) |
| Обработка переносов | [Очередь](../src/spotify_yandex/sync.py) · [Фоновый процесс](../src/spotify_yandex/worker.py) |
| Интерфейс | [Маршруты](../src/spotify_yandex/web/) · [Шаблоны](../src/spotify_yandex/templates/) |
| Данные | [Модели](../src/spotify_yandex/models.py) · [Миграции](../migrations/versions/) |
| Проверка изменений | [Тесты](../tests/) · [GitHub Actions](../.github/workflows/tests.yml) |

## Почему так устроено

- [Односторонний перенос без удаления лайков](adr/0001-one-way-additive-sync.md)
- [Как работает доступ к Яндекс Музыке](adr/0002-yandex-music-access.md)
- [Ограничения Spotify](adr/0003-spotify-access-and-user-limit.md)
- [Как подключается источник библиотеки](adr/0004-library-source-as-seam.md)
- [Почему PostgreSQL](adr/0005-postgresql-storage.md)

[Глоссарий](../CONTEXT.md) · [Спецификации](../openspec/) · [Процесс разработки](../WORKFLOW.md) · [Прототипы](../prototypes/)

В [исследованиях](research/) собраны наблюдения на дату публикации. Актуальные настройки запуска описаны в [руководстве](setup.md).
