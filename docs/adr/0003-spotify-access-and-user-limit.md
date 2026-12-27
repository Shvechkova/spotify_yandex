# Доступ к Spotify для личного проекта

Пульс читает лайки через Spotify Web API. Владелец приложения с Premium может добавить ещё пять аккаунтов в User Management. Если пользователя нет в списке, вход может пройти успешно, а запрос библиотеки вернёт 403.

Актуальные условия описаны в [User Management](https://developer.spotify.com/personal/documentation/web-api/concepts/user-management) и [Access tiers](https://developer.spotify.com/personal/documentation/web-api/concepts/access-tiers). Для публичного продукта предусмотрена отдельная проверка Spotify.

## Что это значит для Пульса

- Оператор управляет доступом к приложению через Spotify Dashboard.
- Для чтения библиотеки пользователь отдельно разрешает доступ к лайкам.
- [Главная страница](https://music.shvechkova.ru/) доступна всем. Для переноса нужно приглашение.
- Используем одно приложение Spotify для сайта. Сбор отдельных Client ID для расширения квоты противоречит [условиям Spotify, раздел VI](https://developer.spotify.com/terms).

[Исходное исследование квот](../research/spotify-api-quota.md) описывает условия на момент исследования.
