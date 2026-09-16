# Ограничения Spotify Web API для публичного мультипользовательского сервиса

Исследование проведено 15 сентября 2026 года. Все ключевые утверждения — из первоисточников на `developer.spotify.com`. Цитаты из документов даны дословно и помечены как цитаты; мои выводы отделены и помечены как выводы.

**Методологическая оговорка.** Страницы документации Spotify не публикуют даты последнего обновления — ни на одной просмотренной странице её нет, в футере только «© 2026 Spotify AB». Датировка возможна только по блог-постам и чейнджлогам, где даты есть. Правила Spotify менялись трижды за последние полтора года (май 2025, февраль 2026, июнь–июль 2026), поэтому всё ниже проверялось заново, а не по памяти.

---

## Краткий ответ

Тип продукта не запрещён: Developer Policy (ред. от 15 мая 2025) прямо разрешает перенос пользователем своих персональных данных и метаданных плейлистов в другой сервис — это явное исключение из общего запрета на передачу данных наружу. Блокирующее препятствие лежит не в юридической, а в квотной плоскости: с 11 февраля 2026 приложение в development mode ограничено пятью вручную добавленными пользователями, а для снятия лимита (extended quota mode) Spotify требует юрлицо, уже запущенный сервис и **минимум 250 тыс. MAU** — то есть, чтобы получить доступ, нужно уже иметь аудиторию, которую без этого доступа набрать невозможно. Вторая, менее очевидная проблема: та же февральская реформа урезала в development mode данные, на которых держится матчинг треков, — поиск ограничен 10 результатами, а содержимое чужих плейлистов больше не читается. *(Исправлено 15.09.2026: в первой редакции здесь также утверждалось, что вырезан `external_ids` (ISRC). Это неверно — поле вернули в марте 2026, см. раздел BYOK, п. 5.)* Практический вывод: легально обслуживать произвольное число посторонних пользователей сейчас можно **только** после одобрения extended quota mode, и шансы на такое одобрение для нового небольшого проекта близки к нулю — препятствие следует считать блокирующим.

---

## 1. Режимы приложения

Источник: [Quota modes](https://developer.spotify.com/documentation/web-api/concepts/quota-modes).

### Development mode

Цитаты:

> «Newly-created apps begin in development mode»

> «Up to 5 authenticated Spotify users can use an app that is in development mode.»

> «Each Spotify user who installs your app will need to be added to your app's allowlist before they can use it.»

> «The app owner must have a Spotify Premium account for apps in development mode to function.»

Дополнительно:

- Пользователи добавляются вручную во вкладке **User Management** дашборда: указываются имя и e-mail аккаунта Spotify.
- Пользователь может пройти логин, не будучи в allowlist, но запросы к API с его access-токеном вернут **403**.
- Если подписка Premium у владельца приложения закончится, приложение перестанет работать.

### Extended quota mode

Цитата:

> «Extended quota mode is for Spotify apps that are ready for a wider audience.»

Неограниченное число установок, allowlist не применяется, rate limit «much higher than apps in development mode».

### Что изменилось в 2026 году

Источник: [Update on Developer Access and Platform Security](https://developer.spotify.com/blog/2026-02-06-update-on-developer-access-and-platform-security), пост от **6 февраля 2026**. Изменения вступили в силу **11 февраля 2026** для новых Client ID:

> «Development Mode use will require a Spotify Premium account»

> «Developers will be limited to one Development Mode Client ID»

> «Each Client ID will be limited to up to five authorized users»

> «API access will be limited to a smaller set of supported endpoints»

Обоснование Spotify:

> «advances in automation and AI have fundamentally altered the usage patterns and risk profile of developer access»

Для существующих интеграций ограничения вступили в силу **9 марта 2026**.

Источник: [Web API quota updates for Development Mode](https://developer.spotify.com/blog/2026-07-23-web-api-quota-updates), пост от **23 июля 2026** — частичное смягчение:

> «You can now create up to 25 Client IDs per developer account to better help you organize your projects the way you want.»

> «The quota is counted per developer account» / «all of your Development Mode Client IDs share a single quota.»

То есть лимит Client ID поднят с 1 до 25, но квота запросов теперь общая на аккаунт разработчика, и создание нового Client ID новой квоты не даёт. Эндпоинты в июле 2026 не добавлялись и не удалялись.

**Вывод (мой):** послабление июля 2026 — про удобство организации проектов, а не про число пользователей. Обойти лимит в 5 пользователей, заведя 25 приложений, не выйдет: пользовательский лимит привязан к Client ID, но общий бюджет запросов один на аккаунт, а само по себе шардирование пользователей по приложениям нарушает Developer Terms VII.2 («Assign separate Security Codes to each application. One Security Code per application maximum») и почти наверняка попадёт под санкции.

### Ответ на подвопрос

Да, каждого пользователя в development mode нужно добавлять вручную в дашборде (имя + e-mail). Потолок — **5 аутентифицированных пользователей** (было 25 до февраля 2026).

---

## 2. Процесс расширения квоты

Источник: [Quota modes](https://developer.spotify.com/documentation/web-api/concepts/quota-modes).

### Требования к заявителю

Дословный перечень критериев:

> «Established Business Entity (legally registered business or organisation)»
>
> «Operating an active, and Launched Service»
>
> «Maintaining a minimum of active users (at least 250k MAUs)»
>
> «Being available in key Spotify markets»
>
> «Commercial Viability»
>
> «Adherence to Terms»

И отдельно:

> «As of May 15th 2025, Spotify only accepts applications from organizations (not individuals).»

Итого: юрлицо обязательно, от физлиц заявки не принимаются; сервис должен быть уже запущен и работать; минимальная аудитория — **250 000 MAU**.

### Что просят в заявке

Организация подаёт заявку **с корпоративного e-mail через форму** (ссылка «this form» на странице Quota modes), затем в Developer Dashboard → приложение → Settings → вкладка **Quota Extension Request** → анкета из **4 шагов**.

Более детальный состав анкеты первоисточником подтвердить не удалось. Пост [Moving Through It: Getting An Application Reviewed](https://developer.spotify.com/blog/2023-05-29-quota-extension) от 29 мая 2023 упоминает, что при ревью учитываются «application information, images, APIs/SDKs used», но полного списка полей, требований к скриншотам и демо-видео на публичных страницах нет. **Не удалось подтвердить.**

### Сроки рассмотрения

> «This review process can take up to six weeks.»

При этом Developer Policy VII.3 снимает с Spotify обязательства и по срокам, и по результату: сроки обработки не гарантируются, одобрение расширенного доступа не гарантируется.

### Основания для отказа

Исчерпывающего официального списка оснований для отказа найти не удалось — **не удалось подтвердить**. Что есть в первоисточниках:

- [Updating the Criteria for Web API Extended Access](https://developer.spotify.com/blog/2025-04-15-updating-the-criteria-for-web-api-extended-access), пост от **15 апреля 2025**, критерии действуют с 15 мая 2025:

  > «extended Web API access will be reserved for apps with established, scalable, and impactful use cases that help drive our platform strategy forward»

  и там же:

  > «over 95% of the applications we receive for extended Web API access fall short of basic security, privacy, and licensing standards»

- Developer Policy VII.3: доступ может быть отозван, если ревью выявило нарушение Terms или Policy; одобренную квоту разрешено использовать **только** под прошедший ревью use case, а при изменении — уведомлять Spotify заранее.

**Вывод (мой):** формального списка «оснований для отказа» нет — есть список критериев соответствия, и несоответствие любому из них служит основанием. Для нас критичны три: юрлицо, 250k MAU и «key Spotify markets».

### ОСОБО ВАЖНО: запрещён ли наш тип продукта

Источник: [Spotify Developer Policy](https://developer.spotify.com/policy), **Effective Date: 15 May 2025**, раздел «III. Some prohibited applications».

Ключевой пункт, дословно:

> «9. Do not build an SDA that enables the transfer of data to another service, except for the purpose of enabling a user to transfer their personal data, or the metadata of the user's playlists to another service.»

**Вывод (мой):** это не запрет, а разрешающее исключение ровно под наш сценарий. Общий запрет на «transfer of data to another service» существует, но из-под него явно выведены два случая: (а) перенос пользователем **своих персональных данных**, (б) перенос **метаданных плейлистов пользователя**. Односторонняя синхронизация библиотеки по инициативе самого владельца аккаунта укладывается в исключение. Формулировок про «competing music services» или прямого запрета на экспорт библиотеки в действующей редакции Policy я не нашёл.

Косвенное подтверждение позиции Spotify по портируемости: собственный инструмент «Download your data» в разделе Account Privacy отдаёт пользователю машиночитаемый архив с названиями плейлистов, треками в них, порядком треков, коллекцией Liked Songs и сохранёнными альбомами — [Data rights and privacy choices](https://support.spotify.com/us/article/data-rights-and-privacy-settings/).

Смежные пункты Policy, которые нужно держать в голове (дословно):

> «5. Do not create any product or service which is integrated with streams or content from another service.»

> «11. Do not build products and services that mimic, or replicate or attempt to replace a core user experience of Spotify or its group companies without our prior written permission. Your product or service must add independent value or functionality that improves users' interactions with Spotify.»

> «13. Do not analyze the Spotify Content or the Spotify Service for any purpose, including without limitation, creating new or derived listenership metrics, benchmarking, functionality, usage statistics, user metrics, or building profiles of users, including for the purpose of targeting them with advertising or marketing.»

> «14. Do not use the Spotify Platform or any Spotify Content to train a machine learning or AI model or otherwise ingest Spotify Content into a machine learning or AI model.»

**Вывод (мой) — зона риска, но не прямой запрет:** пункт III.5 при буквальном чтении («product integrated with streams or content from another service») можно попытаться применить к сервису, который одновременно работает со Spotify и Яндекс.Музыкой. По контексту соседних пунктов (III.6 — синхронизация с видео, III.7 — сведение и микширование потоков) он читается как запрет на смешивание **аудиопотоков**, а не на интеграцию с чужим каталогом метаданных. Но это моя интерпретация, а не позиция Spotify; при этом III.9 прямо предусматривает передачу в «another service», что делает строгое чтение III.5 внутренне противоречивым. Официального разъяснения по этому противоречию найти не удалось — **не удалось подтвердить**.

Отдельно см. раздел 3.4: Design Guidelines содержат фразу «Spotify content should never be seated next to content from similar services», которая бьёт по UI миграции сильнее, чем III.5.

### Историческая оговорка (источники низкого доверия)

В октябре 2020 года Spotify, по сообщениям прессы, потребовала от SongShift, Soundiiz и TuneMyMusic убрать перенос **из** Spotify в конкурирующие сервисы под угрозой отзыва доступа к SDK ([AppleInsider, 12.10.2020](https://appleinsider.com/articles/20/10/12/spotify-reportedly-threatens-developers-over-transferring-playlists-to-other-services), [RouteNote](https://routenote.com/blog/spotify-are-blocking-songshift-from-transferring-libraries-out-of-spotify/)). Это третьи стороны, первоисточника — заявления Spotify — найти не удалось.

**Вывод (мой):** события произошли за пять лет до действующей редакции Policy и, судя по всему, привели к появлению нынешней формулировки III.9 с явным исключением для портируемости. Опираться на них как на действующую позицию Spotify нельзя. Но и списывать риск избирательного правоприменения не стоит: Developer Terms IX.8.2–4 позволяют Spotify прекратить доступ автоматически и без предупреждения — «We may or may not notify you in advance».

---

## 3. Developer Terms и Design Guidelines

Действующие документы: [Spotify Developer Terms](https://developer.spotify.com/terms) — **версия 10, effective as of 15 May 2025**; [Spotify Developer Policy](https://developer.spotify.com/policy) — **Effective Date: 15 May 2025**; [Design Guidelines](https://developer.spotify.com/documentation/design) — дата не указана.

Определения (Terms, раздел II), дословно:

> «SDA» — «any application, website or service that accesses the Spotify Service or Spotify Content through, or which incorporates, the Spotify Platform.»

> «Non-Streaming SDA» — «an SDA that does not provide any Streaming functionality.»

> «Approved Devices» — «only desktop computers, laptops, netbook PCs, tablets, mobile, and such other devices that we approve in writing from time to time.»

**Вывод (мой):** веб-сервис прямо подпадает под определение SDA. Наш сервис — Non-Streaming SDA (воспроизведения нет), что важно для коммерческой части (см. 3.5).

### 3.1. Хранение и кэширование данных

Terms, IV.3.2 (Local caching), дословно:

> «Do not locally cache any Spotify Content, except as strictly necessary to enhance the performance of your SDA and its functionality, and limited to the temporary caching of: (1) metadata and cover art; or (2) Conditional Downloads of sound recordings.»

Terms, IV.3.1 (Storing and displaying content) — разработчик

> «may not store, aggregate or create compilations or databases of Spotify Content, other than as strictly necessary to operate your SDA»

и обязан удалять устаревшие данные, используя «the most up to date data available through the Spotify Platform».

Policy, I.1.b:

> «As a general rule, you may store users' personal data for as long as is necessary to provide your SDA.»

Terms, V.8 и Appendix A.5.c — при отключении пользователем аккаунта разработчик обязан

> «delete and no longer request or process any of that user's Spotify Personal Data»

и конкретно

> «delete the applicable Spotify Personal Data in your possession or control within five (5) days».

[Compliance Tips](https://developer.spotify.com/compliance-tips):

> «Avoid storing data that your app can fetch on the fly through the Spotify API.»

> «when a user requests the deletion of their data from your service, as a developer, you should make this process simple»

**Вывод (мой):** фиксированного срока хранения кэша библиотеки в документах нет — есть стандарт «strictly necessary» плюс жёсткий дедлайн: удалить всё в течение 5 дней после отключения. Практически: кэш библиотеки допустим как рабочий буфер синхронизации, но не как долгоживущая аналитическая база. Нужна видимая кнопка «отключить и удалить данные» и фоновая джоба удаления с дедлайном 5 дней. Формулировка «may not store, aggregate or create compilations or databases of Spotify Content» — прямой запрет копить каталожные метаданные Spotify в собственную БД сверх нужд синхронизации, то есть строить собственный справочник треков для матчинга нельзя.

### 3.2. Передача данных третьим сторонам

Terms, IV.2.5 (Transfer to third parties), дословно:

> «Do not transfer Spotify Content to third parties, including directly or indirectly transferring any data (including aggregate, anonymous or derivative data) received from Spotify to, or use such data in connection with, any ad network, ad exchange, data broker, or other advertising or monetization-related toolset.»

Исключение — передача обработчикам данных («third party data processors, such as server providers») в соответствии с privacy policy и разрешениями пользователя; разработчик отвечает за действия таких третьих лиц.

Policy, III.9 — см. выше, исключение для переноса персональных данных и метаданных плейлистов пользователя.

**Вывод (мой):** запрет IV.2.5 нацелен на рекламно-монетизационную экосистему (ad networks, data brokers), а не на портируемость. Хостинг-провайдер и управляемая БД — разрешённые «data processors». Передача в Яндекс.Музыку по инициативе пользователя покрывается исключением III.9, отдельного разрешения Spotify документы не требуют.

### 3.3. Машинное обучение и построение баз данных

Terms, IV.2.1(a) и Policy, III.14 — идентичная формулировка:

> «Do not use the Spotify Platform or any Spotify Content to train a machine learning or AI model or otherwise ingest Spotify Content into a machine learning or AI model.»

Policy, III.13 — запрет на анализ Spotify Content и Spotify Service, включая «creating new or derived listenership metrics, benchmarking, functionality, usage statistics, user metrics, or building profiles of users».

Terms, IV.3.1 — запрет «store, aggregate or create compilations or databases of Spotify Content» сверх необходимого для работы SDA.

**Вывод (мой):** это прямо касается алгоритма матчинга Spotify↔Яндекс. Обучать ML-модель сопоставления треков на выгруженных из Spotify данных — нарушение IV.2.1(a) и III.14. Детерминированный матчинг (нормализация строк, сравнение по длительности, fuzzy-сравнение без обучения на Spotify Content) под запрет не подпадает. Накапливать агрегированную статистику по библиотекам пользователей тоже нельзя — это III.13.

### 3.4. Атрибуция Spotify

Policy, II.4 (Attribution), дословно:

> «clearly attribute the content as being supplied and made available by Spotify, by using the Spotify Marks»

Там же: метаданные, обложки и Audio Preview Clips должны сопровождаться ссылками на соответствующий альбом, контент или плейлист в Spotify; нельзя предлагать метаданные, обложки и/или Audio Preview Clips как самостоятельный продукт.

[Design Guidelines](https://developer.spotify.com/documentation/design), дословно:

> «To comply with our licensing agreements, you must always attribute content from Spotify with the logo.»

> «Content available through Spotify is owned by many different rights holders. If you use any Spotify metadata (including artist, album and track names, album artwork, and audio playback) it must always be accompanied by the Spotify brand.»

> «If you use any Spotify metadata (including artist, album and track names, album artwork and audio playback) it must always link back to the Spotify Service.»

> «Track, artist, playlist, and album titles must always be presented with the metadata provided by Spotify.»

> «You may truncate metadata if space is limited. The user should always be able to view the entire metadata.»

> «Artwork must be kept in its original form. Don't animate or distort it in any way.»

> «Don't crop the artwork in any way.»

> «Don't overlay images or text on top of the artwork. Don't cover the artwork with playback controls.»

> **«Spotify content should never be seated next to content from similar services.»**

Тексты ссылок:

> «If the Spotify app is not installed then the link should say, GET SPOTIFY FREE»

> «If the Spotify app is installed then use any of the following text strings: OPEN SPOTIFY, PLAY ON SPOTIFY or LISTEN ON SPOTIFY»

Размеры: полный логотип (иконка + словесный знак) — минимум 70px в цифре / 20mm в печати; иконка — 21px / 6mm, допустима только как иконка приложения. Обложки — скругление 4px на малых и средних экранах, 8px на больших.

Требования «Powered by Spotify» в Design Guidelines **нет** — целенаправленный поиск этой фразы результата не дал. Атрибуция формулируется через логотип, а не через слоган.

Policy, VI (Naming and Branding): имя приложения не должно начинаться с «Spot» и не должно фонетически или визуально путаться со Spotify; нельзя подразумевать одобрение или партнёрство со Spotify без разрешения.

**Вывод (мой) — серьёзная проблема для UI:** фраза «Spotify content should never be seated next to content from similar services» прямо бьёт по типичному интерфейсу миграции, где слева показывают трек из Spotify, справа — найденное соответствие в Яндекс.Музыке. Это более конкретное препятствие, чем неоднозначный Policy III.5. Обойти его можно, показывая контент сервисов на разных экранах или последовательно, а не рядом, но это ограничивает продуктовые решения. Плюс обязательны: логотип Spotify рядом с любыми метаданными, ссылка на объект в Spotify с каждого трека/артиста/плейлиста, отображение названий ровно как отдаёт API (нормализация допустима только внутри алгоритма матчинга, не в UI).

### 3.5. Коммерческое использование

Policy, IV.2: коммерческое использование в общем случае запрещено (продажа Streaming SDA, доступа к Платформе/контенту, e-commerce внутри Streaming SDA, продажа рекламы и спонсорства в Streaming SDA).

Policy, IV.3 (Limited commercial use permitted for Non-Streaming SDAs) — разрешено только:

> продажа рекламы, спонсорства или промо внутри non-streaming приложения;
>
> продажа самого non-streaming приложения или доступа к нему (включая e-commerce, инициированный через него).

**Вывод (мой):** платная подписка на наш сервис допустима, потому что он Non-Streaming SDA. Вопрос монетизации это снимает, вопрос квоты — нет.

---

## 4. Технические лимиты

### 4.1. Rate limiting

Источник: [Rate Limits](https://developer.spotify.com/documentation/web-api/concepts/rate-limits).

Дословно:

> «Spotify's API rate limit is calculated based on the number of calls that your app makes to Spotify in a rolling 30 second window.»

> «Note that development mode apps also have quota restrictions which have a different enforcement mechanism than rate limits.»

> «The header of the 429 response will normally include a `Retry-After` header with a value in seconds.»

> «Consider waiting for the number of seconds specified in `Retry-After` before your app calls the Web API again.»

> «Spotify does sometimes implement other limits outside of the API-wide rate limit»

Про extended quota mode — только сравнительно: «Apps in this mode have a rate limit that is much higher than apps in development mode, the default mode for new apps.»

Со страницы Quota modes про группировку квот:

> «The specific groupings and limits are subject to change»

**Конкретных числовых значений rate limit Spotify не публикует — не удалось подтвердить ни на одной официальной странице.** Проверены: Rate Limits, Quota modes, API calls, блог-посты 6 февраля и 23 июля 2026, чейнджлоги февраля и июля 2026. Числа, гуляющие по интернету (вроде «180 запросов в минуту»), встречаются только в пользовательских, не-staff постах на community и как факт здесь не приводятся. Официальный staff-пост по квотам на community.spotify.com отдаёт HTTP 403 и недоступен для проверки.

Что задокументировано численно — структура ответа 429. Со страницы [API calls](https://developer.spotify.com/documentation/web-api/concepts/api-calls), поле Regular Error Object:

> **reason** (string, optional): «An optional enumeration of the error, present in certain error responses such as quota exceeded errors. Possible values: `QUOTA_EXCEEDED`»

> **429 Too Many Requests**: «Rate limiting or quota restrictions have been applied.»

Тело ответа из [чейнджлога за июль 2026](https://developer.spotify.com/documentation/web-api/references/changes/july-2026):

```json
{
  "error": {
    "status": 429,
    "message": "Too many requests",
    "reason": "QUOTA_EXCEEDED"
  }
}
```

Оговорка: JSON-блок взят из july-2026 changelog; блог-пост от 23 июля 2026 описывает то же словами, без кода. На самой странице Rate Limits ни этого JSON, ни слова `QUOTA_EXCEEDED` нет — документация рассогласована.

**Вывод (мой):** без опубликованных чисел планировать пропускную способность нужно адаптивно. Требуется: единая очередь запросов на весь сервис (квота теперь общая на аккаунт разработчика, а не на приложение), экспоненциальный backoff по `Retry-After`, и раздельная обработка двух причин 429 — `QUOTA_EXCEEDED` означает, что ждать бессмысленно и синхронизации надо останавливать, обычный rate limit лечится ретраем.

### 4.2. Нужные нам эндпоинты и пагинация

Все читающие эндпоинты живы по состоянию на 15 сентября 2026. Февральская миграция убрала **пишущие** операции (`PUT/DELETE /me/tracks`, `PUT/DELETE /me/following` и другие), консолидировав их в `PUT/DELETE /me/library`, а проверки наличия — в `GET /me/library/contains`. Чтение не тронуто, и нам это безразлично: в Spotify мы не пишем. Гипотеза, что чтение библиотеки переехало на `/me/library/items`, **не подтвердилась** — такого read-эндпоинта в документации нет.

| Данные | Эндпоинт | Scope | Пагинация | Максимум `limit` |
|---|---|---|---|---|
| Сохранённые треки (лайки) | `GET /me/tracks` | `user-library-read` | offset/limit, есть `total` | «Default: 20. Minimum: 1. Maximum: 50.» |
| Подписки на артистов | `GET /me/following?type=artist` | `user-follow-read` | **только курсор `after`, параметра `offset` нет** | «Default: 20. Minimum: 1. Maximum: 50.» |
| Плейлисты пользователя | `GET /me/playlists` | `playlist-read-private` | offset/limit | limit max 50; «Maximum offset: 100.000» |
| Треки внутри плейлиста | `GET /playlists/{id}/items` | `playlist-read-private` | offset/limit | «Default: 20. Minimum: 1. Maximum: 50.» |

Источники: [Get User's Saved Tracks](https://developer.spotify.com/documentation/web-api/reference/get-users-saved-tracks), [Get Followed Artists](https://developer.spotify.com/documentation/web-api/reference/get-followed), [Get Current User's Playlists](https://developer.spotify.com/documentation/web-api/reference/get-a-list-of-current-users-playlists), [Get Playlist Items](https://developer.spotify.com/documentation/web-api/reference/get-playlists-tracks).

Курсорная пагинация followed artists подтверждена: параметров ровно три — `type` (обязательный, «currently only `artist` is supported»), `after` («The last artist ID retrieved from the previous request») и `limit`. В ответе есть объект `cursors` с `after`/`before`, а также `total` и `next`.

Переименование для чтения: `GET /playlists/{id}/tracks` помечен «Deprecated: Use Get Playlist Items instead», использовать нужно `/items`. В объекте playlist поле `tracks` переименовано в `items` (`tracks -> items`, `tracks.tracks -> items.items`). Источник: [Web API Changelog — February 2026](https://developer.spotify.com/documentation/web-api/references/changes/february-2026).

### 4.3. Что февраль 2026 сломал именно для нашей задачи

Всё в этом подразделе относится к **development mode**. Про extended quota mode [migration guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide) говорит дословно:

> «Apps in extended quota mode are not affected by any of the changes described in this guide — all existing endpoints, fields, and behaviors remain unchanged.»

Три потери, которые бьют по функциональности сервиса миграции:

**1. Содержимое чужих плейлистов больше не читается.** Дословно из migration guide:

> «Playlist contents (`items`) are only returned for playlists the user owns or collaborates on.»

> «For other playlists, only metadata is returned and the `items` field will be absent.»

Пример из гайда:

```js
const trackCount = playlist.items?.total ?? 0;
const firstTrack = playlist.items?.items?.[0]?.item;
// items may be undefined for playlists you don't own
```

**2. Удалён ряд полей.** Из Track — `available_markets`, `linked_from`, `popularity`; из Artist — `followers`, `popularity`; из Album — `album_group`, `available_markets`, `label`, `popularity`; из `GET /me` — `country`, `email`, `explicit_content`, `followers`, `product`.

> ⚠️ **Исправлено 15.09.2026.** В первой редакции этого пункта утверждалось, что удалено поле `external_ids` (а с ним **ISRC**) у Track и Album. Это было верно по февральскому чейнджлогу, но **в марте 2026 Spotify откатила это удаление**: «This field was previously marked as removed in the February 2026 changelog but will continue to be available» ([Web API Changelog — March 2026](https://developer.spotify.com/documentation/web-api/references/changes/march-2026)). Проверка справочника [Get Track](https://developer.spotify.com/documentation/web-api/reference/get-track) на 15.09.2026: `external_ids.isrc` («International Standard Recording Code») присутствует. **ISRC доступен, в том числе в development mode.** Подробнее — в разделе BYOK, п. 5.

**3. Удалены батчевые эндпоинты** `GET /tracks`, `GET /albums`, `GET /artists`, `GET /episodes`, `GET /shows`, `GET /audiobooks`, `GET /chapters`. Также удалены `GET /browse/*`, `GET /artists/{id}/top-tracks`, `GET /users/{id}`, `GET /users/{id}/playlists`, `POST /users/{user_id}/playlists`, `GET /markets`.

Плюс у поиска: «The `limit` parameter maximum value has been reduced from 50 to 10, and the default value has been changed from 20 to 5.»

**Вывод (мой) — это вторая, недооценённая половина проблемы.** *(Оценка смягчена 15.09.2026 после возврата ISRC.)* Надёжный ключ сопоставления треков — ISRC — в development mode доступен, так что база для матчинга есть. Но ограничение поиска до 10 результатов на запрос сужает пространство кандидатов там, где ISRC не совпал или у Яндекса другая запись трека, — а это как раз ремастеры, сборники и локализованные названия. Недоступность содержимого чужих плейлистов означает, что переносить можно только собственные и коллаборативные плейлисты — подписки на редакционные плейлисты Spotify не мигрируют в принципе. Отдельная ирония: страница Rate Limits до сих пор советует «Use batch APIs (like Get Multiple Albums)», хотя эти эндпоинты в dev mode уже удалены.

### 4.4. Сколько запросов на библиотеку в 20 000 лайков

При `limit=50`:

- **20 000 лайков → 400 запросов** к `GET /me/tracks` (20000 / 50).
- Подписки на артистов: 50 за запрос, курсорная пагинация. 500 артистов — 10 запросов, 2 000 — 40.
- Плейлисты: 50 за запрос на список. 200 плейлистов — 4 запроса, плюс чтение содержимого: плейлист на 500 треков — ещё 10 запросов. Для 200 собственных плейлистов по 100 треков в среднем — порядка 400–450 запросов.

Итого полная первичная вычитка «тяжёлого» аккаунта — **порядка 800–900 запросов**. Батчинга у `/me/*` эндпоинтов нет, сократить число обращений нечем, кроме инкрементальной синхронизации после первого прохода.

К этому добавляются запросы на матчинг: если для каждого трека нужен поиск в каталоге Spotify для уточнения — это ещё по запросу на трек, но в нашей архитектуре поиск идёт на стороне Яндекса, так что квоту Spotify он не тратит.

**Вывод (мой):** 400 запросов на один аккаунт при неизвестном лимите в скользящем 30-секундном окне — это минуты работы на пользователя при консервативном темпе. Для пяти пользователей development mode это безразлично. Для публичного сервиса без extended quota это неисполнимо в принципе, поскольку квота считается на весь аккаунт разработчика и делится между всеми пользователями.

---

## 5. Аутентификация

### Рекомендованный флоу

Источник: [Authorization](https://developer.spotify.com/documentation/web-api/concepts/authorization).

Для приложения с бэкендом, способным безопасно хранить client secret, документация указывает прямо:

> «If you are developing a long-running application (e.g. web app running on the server) that can refresh access tokens and request user authorization again when needed, and the client secret can be safely stored, then the authorization code flow is the recommended choice.»

> «In scenarios where storing the client secret is not safe (e.g. desktop, mobile apps or JavaScript web apps running in the browser), you can use the authorization code with PKCE, as it provides protection against attacks where the authorization code may be intercepted.»

Таблица со страницы:

| Flow | Access User Resources | Requires Secret Key (Server-Side) | Access Token Refresh |
|---|---|---|---|
| Authorization code | Yes | Yes | Yes |
| Authorization code with PKCE | Yes | No | Yes |
| Client credentials | No | Yes | No |

**Вывод (мой):** для нашего кейса — обычный Authorization Code flow. PKCE **не стал обязательным** для конфиденциальных клиентов; его можно добавить как defense-in-depth, но документация этого не требует. Client Credentials не подходит — он не даёт доступа к данным пользователя.

### Время жизни access-токена

Источник: [Access token](https://developer.spotify.com/documentation/web-api/concepts/access-token).

> «the access token is valid for 1 hour (3600 seconds). After that time, the token expires and you need to request a new one.»

### Refresh-токены: больше не бессрочные

Источники: [Introducing refresh token expiration](https://developer.spotify.com/blog/2026-06-18-refresh-token-expiration), пост от **18 июня 2026**, и [Refreshing tokens](https://developer.spotify.com/documentation/web-api/tutorials/refreshing-tokens). Это критичное изменение: раньше refresh-токены Spotify жили бессрочно.

Дословно:

> «Refresh tokens issued to apps registered on Spotify for Developers will now require reauthentication after 6 months.»

> «After 6 months, the refresh token can no longer be used.»

> «Refreshing an access token does not reset or extend the refresh token's 6-month lifetime.»

> «Once a refresh token expires, your app must send the user through the sign-in flow to obtain a new one.»

Отсчёт идёт от первичной авторизации пользователя, а не от последнего обновления токена.

**Даты выката:** новые приложения — с 18 июня 2026; существующие — с **20 июля 2026**. Касается только пользовательских флоу (Authorization Code и PKCE), Client Credentials не затронут. Различий между development и extended quota mode в посте не указано.

**Ротация refresh-токена не гарантирована.** Дословно из tutorial:

> «Depending on the grant used to get the initial refresh token, a refresh token might not be included in each response. When a refresh token is not returned, continue using the existing token.»

То есть правильная реализация: если в ответе пришёл `refresh_token` — сохранить новый, если не пришёл — продолжать использовать старый. Утверждения, что каждое обновление обязательно возвращает новый refresh-токен, в документации нет.

Пример ответа из документации:

```json
{
  "access_token": "BQBLuPRYBQ...BP8stIv5xr-Iwaf4l8eg",
  "token_type": "Bearer",
  "expires_in": 3600,
  "refresh_token": "AQAQfyEFmJJuCvAFh...cG_m-2KTgNDaDMQqjrOa3",
  "scope": "user-read-email user-read-private"
}
```

Обработка истечения:

> «The token endpoint returns a `400 Bad Request` response with `{"error": "invalid_grant"}`.»

> «Handle `invalid_grant` on token refresh. Do not retry the refresh — discard the stored token and redirect the user to sign in again.»

Пользователь при повторном входе не теряет ранее выданные разрешения — просто логинится снова.

**Отзыв при отключении приложения пользователем:** прямого утверждения, что refresh-токен отзывается, когда пользователь отключает приложение в Account → Apps, на официальных страницах найти не удалось — **не удалось подтвердить**. Слово «revoked» фигурирует в перечне причин ошибки («expired, revoked, or otherwise invalid»), но механизм отзыва официально не расписан. Со стороны обязательств: Policy I.1.b требует дать пользователю доступный механизм отключения, после которого разработчик обязан прекратить запрашивать и обрабатывать его данные; Terms V.8 / Appendix A.5.c — удалить данные в течение 5 дней.

**Вывод (мой):** шестимесячный срок ломает модель «подключился один раз — синхронизируется вечно». Нужно хранить дату первичной авторизации, за 2–4 недели до дедлайна уведомлять пользователя, обрабатывать `invalid_grant` как «требуется повторный вход», а не как сбой, и не ретраить с протухшим токеном. Плюс на каждом обновлении проверять, пришёл ли новый `refresh_token`, и сохранять его, если пришёл.

### Scopes для чтения (записи в Spotify нет)

Источник: [Scopes](https://developer.spotify.com/documentation/web-api/concepts/scopes).

| Scope | Описание (дословно) | Зачем нам |
|---|---|---|
| `user-library-read` | «Read access to a user's library.» | сохранённые треки и альбомы |
| `user-follow-read` | «Read access to the list of artists and other users that the user follows.» | подписки на артистов |
| `playlist-read-private` | «Read access to user's private playlists.» | приватные плейлисты и их содержимое |
| `playlist-read-collaborative` | «Include collaborative playlists when requesting a user's playlists.» | совместные плейлисты |
| `user-read-private` | «Read access to user's subscription details (type of user account).» | опционально, нужен для ряда profile-эндпоинтов |
| `user-read-email` | «Read access to user's email address.» | опционально, только если нужен e-mail |

Публичные плейлисты пользователя возвращаются `GET /me/playlists` без дополнительного скоупа — отдельного scope для них нет. Ни один из перечисленных scope не требует extended quota mode или отдельного одобрения.

Переименований scope-строк в феврале 2026 **не подтверждено** — ни баннера, ни заметки о депрекейтах на странице scopes нет, в февральском чейнджлоге переименования скоупов не значатся. По-видимому, их не было.

**Вывод (мой):** минимальный набор — `user-library-read user-follow-read playlist-read-private playlist-read-collaborative`. `user-read-email` лучше не запрашивать: Policy I.1.a требует запрашивать только необходимые данные, а лишний scope — типичная придирка на ревью. Учтите также, что `GET /me` в development mode больше не отдаёт `email`, `country` и `product`.

---

## 6. Прямой ответ на главный вопрос

**Может ли сервис переноса библиотеки из Spotify в другой музыкальный сервис легально работать с произвольным числом пользователей?**

Юридически — да. Прямого запрета на категорию продукта нет. Developer Policy III.9 (ред. 15 мая 2025) содержит явное исключение, разрешающее строить приложение, которое даёт пользователю перенести свои персональные данные и метаданные его плейлистов в другой сервис. Формулировок про «competing music services» в действующей редакции нет. Монетизация подпиской разрешена как для Non-Streaming SDA (Policy IV.3).

Практически — **нет, не при нынешних правилах**, и препятствие следует считать блокирующим.

### Блокирующее препятствие — квотное, а не юридическое

1. Development mode — потолок **5 пользователей**, каждый добавляется вручную по имени и e-mail. Это не «мало», это принципиально не публичный режим.
2. Снять потолок можно только через extended quota mode.
3. Критерии extended quota mode включают «**at least 250k MAUs**» и «Operating an active, and Launched Service».
4. Набрать 250 тыс. MAU, обслуживая пятерых, невозможно. Замкнутый круг, на который массово жалуются разработчики в официальном форуме Spotify.

### Второе препятствие — функциональное

Даже в пределах разрешённых пяти пользователей development mode после февраля 2026 подходит для задачи хуже: поиск ограничен 10 результатами, содержимое чужих плейлистов недоступно. В extended quota mode эти ограничения снимаются — но он недостижим по пункту выше. *(Исправлено 15.09.2026: здесь также значилось «нет ISRC» — неверно, поле вернули в марте 2026, см. раздел 4.3.)*

### Усугубляющие факторы для конкретно нашего проекта

- **География.** Россия отсутствует в списке стран, где доступен Spotify ([Where Spotify is available](https://support.spotify.com/us/article/where-spotify-is-available/); Беларусь в списке есть). Критерий «Being available in key Spotify markets» для сервиса, чья целевая аудитория — пользователи Яндекс.Музыки, выполнить трудно. А обоснование «impactful use case that helps drive our platform strategy forward» (формулировка из блога от 15 апреля 2025) для продукта, уводящего пользователей из Spotify, выглядит слабо.
- **Требование юрлица.** С 15 мая 2025 заявки от физлиц не принимаются вообще.
- **UI-ограничение.** Design Guidelines: «Spotify content should never be seated next to content from similar services» — привычный двухколоночный интерфейс сопоставления треков ему противоречит.
- **Односторонность отношений.** Terms IX.8.2–4 позволяют Spotify отозвать доступ автоматически и без предупреждения; Policy VII.3 не гарантирует ни сроков, ни результата рассмотрения.
- **Прецедент 2020 года** (SongShift, Soundiiz, TuneMyMusic) показывает, что Spotify уже применяла силовые меры именно к исходящим переносам — пусть и до появления нынешней формулировки III.9.

### Что нужно, чтобы препятствие снять

Зарегистрированное юрлицо; запущенный работающий сервис; 250 тыс. MAU; присутствие в ключевых рынках Spotify; подача заявки с корпоративной почты через форму и анкету из 4 шагов в Developer Dashboard; до 6 недель на рассмотрение; полное соответствие Terms, Policy и Design Guidelines на момент ревью. Обходных путей в рамках правил нет: дробление пользователей по 25 Client ID нарушает Terms VII.2 и упирается в общую квоту на аккаунт разработчика (изменение от 23 июля 2026).

### Что остаётся реалистичным

- **Приватный инструмент на ≤5 пользователей** — полностью в рамках правил; ISRC для матчинга доступен.
- **Импорт из пользовательского архива «Download your data»**, который Spotify выдаёт владельцу аккаунта по запросу, вместо чтения через Web API. Этот путь не использует Developer Platform и потому не связан ни квотами, ни лимитом пользователей, ни требованием 250k MAU, ни ограничениями development mode на поля и эндпоинты. Цена — UX (пользователь ждёт готовности архива, инкрементальной синхронизации нет). Правовой режим этого варианта в рамках пользовательского соглашения Spotify (не Developer Terms) в настоящем исследовании **не проверялся** и требует отдельной проработки.

---

## Уточнение: как живут небольшие сервисы (проверка от 15.09.2026)

Повод для проверки: Soundiiz обслуживает тысячи пользователей, значит вывод «замкнутый круг, выхода нет» из раздела 6 требует уточнения.

### Сразу: что в прежнем выводе было неполным

**Формулировка «замкнутый круг» была неточной в одном существенном месте.** Я писал: «Набрать 250 тыс. MAU, обслуживая пятерых, невозможно». Это верно только при допущении, что вся аудитория сервиса должна прийти через Spotify. Но критерий, судя по формулировке, относится к **сервису в целом**, а не к его Spotify-интеграции (подробнее ниже, п. 4). Круг замкнут изнутри, но размыкается снаружи: сервис, набравший аудиторию на других источниках, может подавать заявку.

**Второе упущение: я вообще не упомянул grandfathering.** Между тем это и есть прямой ответ на вопрос «как живёт Soundiiz» — см. п. 2 и 3.

Вывод раздела 6 о том, что препятствие блокирующее **для нового проекта, начинающего с нуля**, остаётся в силе — но теперь с понятным обходным маршрутом.

### 1. Промежуточной ступени не существует

Проверены [Quota modes](https://developer.spotify.com/documentation/web-api/concepts/quota-modes), [migration guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide), блог-посты 6 февраля и 23 июля 2026, чейнджлоги февраля и июля 2026.

Режима ровно два: **development mode** и **extended quota mode**. Никаких других названий, тиров или программ ни на одной официальной странице нет. После февраля 2026 ничего в этой части не изменилось: июльское послабление (25 Client ID вместо 1) третьего режима не создало.

Лимит в 5 пользователей **нельзя снять отдельно** от extended quota mode — отдельного механизма не предусмотрено. Подтверждения из документации на это нет (отсутствие механизма не документируют), но есть задокументированный отказ — см. п. 5.

### 2. Grandfathering: да, и в двух местах

**Для extended quota mode** — [Updating the Criteria for Web API Extended Access](https://developer.spotify.com/blog/2025-04-15-updating-the-criteria-for-web-api-extended-access), 15 апреля 2025, дословно:

> «Developers previously granted extended access and actively using the Web API in compliance with our Developer Terms will remain unaffected by this change.»

То есть требования юрлица и 250k MAU применяются **только к новым заявкам**. Кто получил расширенный доступ раньше и продолжает соблюдать Developer Terms — работает как работал.

Там же:

> «development mode will remain accessible for experimentation and personal use»

и оценка масштаба: затронуто «less than 1%» разработчиков.

**Для development mode** — [February 2026 Migration Guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide), раздел **«App Limits»**, дословно:

> «**Existing apps are grandfathered:** If you already have multiple Client IDs or more than 5 users, you will retain them. These limits only restrict what you can create or add going forward.»

**Расхождение в документации, которое стоит отметить.** Блог-пост от 6 февраля 2026 говорит обратное:

> «From **March 9**, these same requirements will also apply to **all existing Development Mode integrations**.»

и тут же:

> «After some review and feedback from the community, we have decided to postpone endpoint access changes for existing integrations.»

**Вывод (мой):** формулировки блога (февраль) и migration guide (поддерживаемый документ, обновлённый как минимум в июле 2026 — в нём есть врезка про 25 Client ID) противоречат друг другу. Более поздним и актуальным следует считать migration guide: скорее всего, после обратной связи сообщества Spotify смягчила позицию и оставила существующим dev-приложениям их пользователей и Client ID. Но однозначного подтверждения, что блог отозван или исправлен, нет — **не удалось подтвердить**. Для нас это в любом случае непринципиально: мы новый проект и под grandfathering не подпадаем ни по одному из двух пунктов.

### 3. Когда Soundiiz мог получить квоту

Soundiiz основан **9 января 2013 года**, французская компания ([Wikipedia](https://en.wikipedia.org/wiki/Soundiiz) — источник среднего доверия). Поддерживает 40+ музыкальных сервисов. В апреле 2015 года заключил партнёрство с Tidal.

Сопоставление с датами ужесточения:

| Событие | Дата |
|---|---|
| Основание Soundiiz | январь 2013 |
| Развитие продукта, партнёрства (Tidal и др.) | 2015+ |
| Введение development mode с лимитом 25 пользователей | май 2021 |
| Новые критерии extended access (юрлицо, 250k MAU) | **15 мая 2025** |
| Development mode урезан до 5 пользователей | **11 февраля 2026** |

**Вывод (мой):** гипотеза «они вошли до того, как планку подняли» **подтверждается косвенно и выглядит убедительно**: Soundiiz работает со Spotify более десяти лет, задолго до появления не только критерия 250k MAU (2025), но и самого механизма quota modes (2021). Под grandfathering из п. 2 он подпадает напрямую. Точную дату получения Soundiiz расширенной квоты первоисточником подтвердить **не удалось** — Spotify не публикует список приложений с extended quota, а Soundiiz об этом не писал.

Отдельная деталь, косвенно подтверждающая, что Soundiiz работает в рамках правил Spotify, а не в обход: на его сайте указано, что Spotify не разрешает переносить плейлисты, созданные самой Spotify (вроде «Spotify's Top 50»). Это ровно то ограничение, которое описано в migration guide как «Playlist contents (`items`) are only returned for playlists the user owns or collaborates on».

### 4. Что такое «250k MAU» — и чего именно

Дословно со страницы Quota modes, список вводится заголовком **«Implementation requirements:»**:

> «Established Business Entity (legally registered business or organisation)»
>
> «Operating an active, and Launched Service»
>
> «Maintaining a minimum of active users (at least 250k MAUs)»
>
> «Being available in key Spotify markets»
>
> «Commercial Viability»
>
> «Adherence to Terms»

**Вывод (мой) — и это ключ ко всему разделу:** критерии сформулированы относительно **организации и её сервиса**, а не относительно Spotify-приложения. «Operating an active, and Launched Service» и «Maintaining a minimum of active users» читаются как требования к уже работающему продукту заявителя. Нигде не сказано, что 250 тыс. MAU должны быть пользователями именно Spotify-интеграции — что было бы логически невозможным условием при потолке в 5 пользователей. Это моя интерпретация текста, а не разъяснение Spotify.

Косвенное подтверждение (**источник низкого доверия**: пересказ обсуждений на community.spotify.com через поисковую выдачу; сам форум отдаёт HTTP 403 и прямую проверку цитат провести не удалось): в ответах на вопрос о снятии лимита в 5 пользователей фигурирует формулировка в духе «если у вашего приложения уже есть нужное число активных пользователей без Spotify-интеграции, можно подать заявку со скриншотом статистики пользователей». Если это верно, механизм именно такой, как я описал выше.

Чего в документации **нет** и что подтвердить не удалось:
- как Spotify измеряет и верифицирует MAU, какие доказательства принимает;
- оговорки, что критерий применяется не ко всем типам приложений;
- возможности подать заявку с обоснованием, не выполнив все критерии. Наоборот, встречается формулировка, что заявитель должен соответствовать **всем** критериям, «as determined by Spotify» — но дословную цитату из первоисточника на эту фразу я закрепить не смог, **не удалось подтвердить**.

### 5. Задокументированные случаи после февраля 2026

**Случаев одобрения небольшого сервиса после февраля 2026 найти не удалось.**

Зато нашёлся задокументированный **отказ**, и он прямо по нашему вопросу. Тред на форуме Spotify «Extended Quota Mode Request — Independent Developer (TrackLine)», помечен как Solved (**источник низкого доверия**: прямой доступ к community.spotify.com заблокирован — HTTP 403, содержание известно только по поисковой выдаче).

Суть: независимый разработчик музыкальной викторины TrackLine (Android, бесплатная, без рекламы, по его словам полностью соответствует Developer Terms) попросил **скромное** повышение лимита — «даже 50–500 пользователей» — чтобы провести публичный soft launch, показать реальное использование и уже потом претендовать на полноценный extended quota mode.

Ответ Spotify: приложение не подходит под расширение квоты; повышенные лимиты не выдаются приложениям, не соответствующим политике, даже если разработка уже завершена. Обходного пути или исключения предложено не было.

**Вывод (мой):** это самое прямое из найденных свидетельств, что промежуточного варианта не существует не только в документации, но и в практике поддержки. Просьба «дайте 50 пользователей на пилот» отклоняется.

Ради полноты: в выдаче встречается и старый (до мая 2025) случай успешного одобрения, где разработчик отмечал, что помогли узкий набор используемых API и отсутствие стриминга. К нынешним критериям это отношения не имеет.

### 6. Программ для инди, некоммерческих и open-source проектов нет

Проверены Quota modes, Developer Policy, Developer Terms, Compliance Tips, блог-посты 2025–2026 годов. **Ни одной программы, исключения или льготного трека для инди-разработчиков, некоммерческих проектов или открытого исходного кода не найдено.**

Позиция Spotify, наоборот, состоит в том, что для таких проектов и предназначен development mode — с его пятью пользователями. Из блога от 15 апреля 2025:

> «development mode will remain accessible for experimentation and personal use»

В документации встречается формулировка, что Development Mode продолжит поддерживать обучение, эксперименты и личные некоммерческие проекты отдельных разработчиков (точную страницу-первоисточник этой фразы закрепить не удалось — **не удалось подтвердить**).

[TechCrunch, 6 февраля 2026](https://techcrunch.com/2026/02/06/spotify-changes-developer-mode-api-to-require-premium-accounts-limits-test-users/) (**источник среднего доверия**, но профильное издание) описывает позицию так: Spotify подаёт Development Mode как «intentionally limited» режим для обучения, а не как основу для построения бизнеса; промежуточных тиров и путей для небольших независимых разработчиков в статье не упоминается.

### Ответ на главный вопрос уточнения

**Может ли новый небольшой проект сегодня легально обслуживать больше 5 пользователей через Spotify Web API?**

**Прямо сейчас, начиная с нуля — нет.** Единственный легальный способ выйти за 5 пользователей — extended quota mode. Промежуточной ступени не существует, отдельно лимит пользователей не снимают, программ для инди и open-source нет, а просьбы о скромном пилотном повышении отклоняются (случай TrackLine).

**Но путь есть, и он объясняет Soundiiz.** Их два:

1. **Grandfathering.** Приложения, получившие extended quota до 15 мая 2025, под новые критерии не подпадают: «Developers previously granted extended access ... will remain unaffected by this change». Soundiiz работает со Spotify с начала 2010-х и подпадает под это напрямую. Для нас этот путь закрыт — поезд ушёл.

2. **Набрать 250k MAU вне Spotify, потом подавать заявку.** Критерии сформулированы относительно сервиса организации, а не Spotify-интеграции. Практически для нашего проекта это означает следующую последовательность: зарегистрировать юрлицо → запустить сервис, работающий **без** Spotify Web API (источники: пользовательский архив «Download your data», Apple Music, Deezer, YouTube Music, VK, локальные файлы → Яндекс.Музыка) → вырасти до 250 тыс. MAU → подать заявку на extended quota и добавить Spotify как ещё один источник.

**Оценка (моя):** второй путь формально открыт, но для пет-проекта нереалистичен — 250 тыс. MAU это масштаб состоявшегося бизнеса, а не побочного проекта. Плюс остаются нерешёнными критерий «key Spotify markets» (Россия не входит в список стран Spotify) и вопрос, как Spotify отнесётся к заявке от сервиса, уводящего пользователей из Spotify, при оценке «impactful use case that helps drive our platform strategy forward».

**Практический вывод для нашего проекта не меняется, но становится точнее:** проектировать надо так, чтобы Spotify Web API был **одним из источников, а не фундаментом**. Архитектура, где ядро работает на импорте из архива «Download your data» и других сервисов, а Spotify-интеграция подключается опционально, — единственная, которая масштабируется без extended quota и при этом оставляет дверь в extended quota открытой на будущее.

---

## BYOK: пользовательские client_id (проверка от 15.09.2026)

Проверяемая схема: каждый пользователь сам регистрирует приложение в дашборде Spotify, принимает Developer Terms от своего имени и передаёт нашему хостируемому сервису свои `client_id` и `client_secret`. Redirect URI всех этих приложений ведёт на наш домен. У каждого пользователя в его приложении он единственный, поэтому потолок в 5 не мешает.

### Короткий ответ: нет, схема прямо запрещена

Это не вывод «по духу» — есть три пункта Developer Terms, каждый из которых схема нарушает сам по себе.

**Terms VI.1.3 — нарушает ПОЛЬЗОВАТЕЛЬ, передавая нам секрет:**

> «You may not sell, transfer, sublicense or otherwise disclose your account or Security Codes to any other party or use it for any other purpose except in connection with your SDA.»

«Security Code» определён в VI.1.1 как «one or more unique I.D.s, client I.Ds, keys, passwords, security codes, or tokens» — то есть `client_id` и `client_secret` подпадают прямо. Передача их нашему сервису — это «otherwise disclose ... to any other party». Вторая половина пункта добивает: использовать их можно только «in connection with your SDA», а наш сервис — не его SDA.

**Terms VI.1.2 — нарушаем МЫ, собирая сотни секретов под один продукт:**

> «You must use a separate Security Code for each SDA. You may not use more than one Security Code for each SDA.»

Та же норма продублирована в Developer Policy, раздел VII.2, слово в слово. Наш сервис — это один SDA: по определению из Terms II, SDA это «any application, website or service that accesses the Spotify Service or Spotify Content through, or which incorporates, the Spotify Platform». Один сервис, работающий на N клиентских секретах, — ровно то, что запрещено формулировкой «may not use more than one Security Code for each SDA».

Там же, в VI.1.2, требование к хранению:

> «the appropriate Security Code ... in a secure manner not accessible by third parties»

Передача секрета нам делает его доступным третьей стороне по определению.

**Terms IX.5 — нарушает ПОЛЬЗОВАТЕЛЬ, перекладывая на нас свои обязанности:**

> «You may not assign any of your rights or delegate any of your duties under these Developer Terms, in whole or in part, to any person or entity.»

Приняв Developer Terms, пользователь берёт на себя обязанности разработчика: обеспечивать безопасность данных, удалять их по запросу, соблюдать Policy, отвечать на запросы Spotify. В BYOK-схеме всё это фактически исполняем мы. Это и есть «delegate any of your duties ... to any person or entity».

**И отдельно — Terms VI.1.4, который делает схему токсичной для самого пользователя:**

> «You are fully responsible for all activities that occur using your account and Security Codes, regardless of whether such activities are undertaken by you or a third party.»

Пользователь несёт полную ответственность за всё, что мы делаем его ключами. Не мы — он. Просить об этом посторонних людей некорректно даже если бы остальные пункты позволяли.

### 1. Общего запрета на «обход» в Terms нет — и он не нужен

Отдельно отвечаю на вопрос про circumvention: **явной общей формулировки «не обходите лимиты и квоты» в Developer Terms и Policy я не нашёл**. Есть только узкие: Terms IV.2.1(a) про вмешательство в работу Платформы («interfering, or attempting to interfere, with the proper functioning or performance of the Spotify Platform or Spotify Service») и Terms IV.2.2(b) про обход географических ограничений («attempting to circumvent or render ineffective any geographical restrictions, including IP address-based restrictions»). Ни один из них к BYOK напрямую не применяется.

**Вывод (мой):** это не смягчающее обстоятельство. Общая анти-обходная норма Spotify не нужна, потому что VI.1.2 и VI.1.3 запрещают не результат, а сам механизм — передачу секретов и использование нескольких Security Code одним SDA. Это жёстче, чем оценочный запрет на обход: не требуется доказывать намерение обойти лимит, достаточно констатировать факт передачи ключа и факт нескольких ключей у одного сервиса.

### 2. Про VII.2 и разных владельцев — уточнение к моему прежнему тексту

В разделе 1 этого документа я писал, что шардирование пользователей по нескольким Client ID нарушает «Developer Terms VII.2». **Ссылку следует уточнить:** норма живёт в Developer Terms как **VI.1.2**, а в Developer Policy как **VII.2** (текст идентичен). Формулировка, которую я приводил ранее по памяти о Policy («Assign separate Security Codes to each application. One Security Code per application maximum»), — пересказ; дословный текст обоих документов приведён выше.

Теперь по существу вопроса — применим ли VI.1.2, когда приложения принадлежат **разным физлицам**, а не одному разработчику. Формально норма адресована каждому отдельному разработчику («**You** must use a separate Security Code for each SDA»), и каждый отдельный пользователь её не нарушает: у него одно приложение и один Security Code.

**Но нарушение возникает на нашей стороне, и от числа владельцев не зависит.** Ключ — в определении SDA как «website or service». Публичный сервис на нашем домене — один SDA независимо от того, чьи ключи он использует. Он использует больше одного Security Code. Значит, вторая половина VI.1.2 («You may not use more than one Security Code for each SDA») нарушена нами. Разные владельцы приложений меняют только то, **кто** нарушает VI.1.3 (каждый пользователь по отдельности), но не снимают нарушение VI.1.2 с нас.

**Оговорка о точности:** это моя юридическая интерпретация текста, а не позиция Spotify. Разъяснения Spotify конкретно по BYOK-схеме найти не удалось — **не удалось подтвердить**.

### 3. Redirect URI на чужой домен

Проверены [Redirect URIs](https://developer.spotify.com/documentation/web-api/concepts/redirect_uri), [Apps](https://developer.spotify.com/documentation/web-api/concepts/apps) и блог [Increasing the security requirements](https://developer.spotify.com/blog/2025-02-12-increasing-the-security-requirements-for-integrating-with-spotify) от 12 февраля 2025.

Задокументированные требования:

> «Use HTTPS for your redirect URI, unless you are using a loopback address, when HTTP is permitted.»

> «The definition of the redirect URI must exactly match the redirect URI you provide when you create your app.»

> «`localhost` is not allowed as redirect URI.»

С 9 апреля 2025 новые приложения проходят ужесточённую валидацию, с 27 ноября 2025 убраны HTTP-редиректы (кроме loopback-литералов `http://127.0.0.1` и `http://[::1]`) и implicit grant.

**Требования владеть доменом, на который указывает redirect URI, в документации НЕТ — не удалось подтвердить.** Ни на странице Redirect URIs, ни в Apps, ни в Design Guidelines проверки принадлежности домена не описано. Технически схема реализуема: HTTPS-адрес на нашем домене валидацию пройдёт.

**Вывод (мой):** отсутствие запрета здесь — техническая деталь, а не разрешение. Зато это самый заметный признак схемы: сотни приложений, принадлежащих разным физлицам, с одним и тем же callback-доменом — однозначный отпечаток, который тривиально обнаруживается на стороне Spotify простым запросом к собственной базе. Схема не просто запрещена, она ещё и не скрываема.

### 4. Механика development mode для владельца

**Premium — подтверждаю ваше понимание, обязателен.** Дословно со страницы [Quota modes](https://developer.spotify.com/documentation/web-api/concepts/quota-modes):

> «The app owner must have a Spotify Premium account for apps in development mode to function.»

Требование адресовано **владельцу приложения**. Про необходимость Premium у прочих пользователей в документации ничего не сказано.

**В BYOK-схеме это означает: Premium обязателен для каждого пользователя сервиса**, потому что каждый из них — владелец собственного приложения. Бесплатный аккаунт Spotify под схему не подходит вообще. Плюс: если у пользователя Premium закончится, его приложение перестанет работать, и синхронизация молча сломается.

**Считается ли владелец одним из пяти и нужно ли добавлять его в allowlist — в документации не указано, не удалось подтвердить.** Для BYOK это и не важно: даже если владелец занимает один слот из пяти, одному пользователю этого хватает.

### 5. Февральские урезания в BYOK сохраняются — но ISRC вернули

Приложение, созданное сегодня, — это приложение в development mode со всеми его ограничениями. Дословно из [migration guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide):

> «New Development Mode apps are created with new restrictions»

Так что BYOK снимает лимит пользователей, но **не возвращает урезанный функционал**: поиск по-прежнему отдаёт максимум 10 результатов, содержимое чужих плейлистов по-прежнему недоступно, батчевые эндпоинты по-прежнему удалены.

**Главное по вашему вопросу про ISRC — и это исправление к разделу 4.3 этого документа.** `external_ids` **вернули**. [Web API Changelog — March 2026](https://developer.spotify.com/documentation/web-api/references/changes/march-2026), дословно:

> Track: «external_ids — Known external IDs for the track. This field was previously marked as removed in the February 2026 changelog but will continue to be available.»
>
> Album: «external_ids — Known external IDs for the album. This field was previously marked as removed in the February 2026 changelog but will continue to be available.»

Проверка справочника [Get Track](https://developer.spotify.com/documentation/web-api/reference/get-track) на 15.09.2026: поле `external_ids.isrc` присутствует, описание — «International Standard Recording Code». Поля `popularity`, `available_markets` и `linked_from` в схеме остались, но помечены Deprecated.

**Вывод (мой):** ISRC доступен, включая development mode. Моё прежнее утверждение, что матчинг сломан отсутствием ISRC, было основано на февральском чейнджлоге и не учитывало мартовский откат — это исправлено по всему документу. Практически это означает, что вопрос «схема снимает лимит, но не чинит матчинг» снимается: чинить было нечего, матчинг по ISRC работает и без BYOK.

Полезная находка попутно — [Web API Changelog — May 2026](https://developer.spotify.com/documentation/web-api/references/changes/may-2026) добавил в объект User поле `account_id`:

> «A public, immutable, pseudoanonymous identifier for the user's account. This field is returned by the Get Current User's Profile endpoint. Use `account_id` rather than `id` when linking user accounts to your service, as it is stable and will not change over the lifetime of the account.»

Это рекомендованный Spotify стабильный ключ для связывания аккаунтов — пригодится нам в модели пользователя, тем более что `email` из `GET /me` в dev mode убрали.

### 6. Rate limit: да, отдельный бакет — и это единственное реальное преимущество схемы

Дословно со страницы Quota modes:

> «Spotify's Web API has a quota system that limits the number of requests made through development mode apps that belong to a **single developer account**. Endpoints are grouped into quota buckets and requests to endpoints in the same bucket count toward a shared limit.»

И из блога [Web API quota updates](https://developer.spotify.com/blog/2026-07-23-web-api-quota-updates) от 23 июля 2026:

> «The quota is counted per developer account» / «all of your Development Mode Client IDs share a single quota.»

**Вывод (мой):** квота привязана к **аккаунту разработчика**. В BYOK у каждого пользователя свой аккаунт разработчика, значит квоты действительно не складываются — каждый пользователь приносит собственный бюджет запросов. Это снимает главное техническое ограничение, описанное в разделе 4.4 (400 запросов на вычитку 20 000 лайков из общего бюджета сервиса).

Зафиксировать это стоит, но с трезвой оценкой: **именно эта особенность и делает схему обходом квотной модели Spotify**. Квота считается на аккаунт разработчика ровно для того, чтобы один продукт не мог размножить бюджет. BYOK размножает бюджет через аккаунты посторонних людей. Технический выигрыш здесь и есть состав нарушения, а не смягчающее обстоятельство.

### 7. Прецеденты

**Есть принципиально разные категории, и их нельзя смешивать.**

**Категория А — self-hosted, распространена и не нарушает VI.1.3.** Проекты, где пользователь разворачивает софт у себя и вписывает свои `client_id`/`client_secret` в собственную конфигурацию: Your Spotify (`yooooomi/your_spotify`), нода Spotify в n8n и другие подобные (**третьи стороны, средний уровень доверия** — README и docs проектов). В [документации n8n](https://docs.n8n.io/integrations/builtin/credentials/spotify) прямо описан порядок: создать приложение в дашборде Spotify, скопировать Client ID и Client Secret в свои креды.

**Ключевое отличие, и оно решает всё:** при self-hosting секрет **не покидает машину пользователя**. Пользователь одновременно и разработчик, и оператор своего собственного SDA — его инсталляция и есть его SDA. Никакой передачи «to any other party» не происходит, VI.1.3 не задевается. Один пользователь — один Security Code — один SDA, VI.1.2 тоже соблюдён.

**Категория Б — хостируемая страница, но целиком браузерная и БЕЗ client_secret.** Пример — Exportify (`watsonbox/exportify`, **третья сторона, средний уровень доверия**): сайт для выгрузки плейлистов, который, по описанию проекта, работает полностью в браузере и ничего не сохраняет на сервере, а пользователю предлагает по желанию подставить **свой собственный client_id** — «If you require more throughput, you can create your own Spotify application which you can use with Exportify directly».

Это отдельная категория, и она устроена принципиально иначе, чем предлагаемая у нас схема:

- передаётся только `client_id`, но **не** `client_secret` — публичному клиенту на PKCE секрет не нужен вовсе;
- `client_id` никуда не уходит с машины пользователя: он живёт в его браузере, а не в чужой базе;
- серверной стороны, которая хранила бы чужие креды, просто нет.

То есть и здесь ключевое свойство сохранено: секрет не покидает пользователя. Нарушения VI.1.3 не возникает, потому что раскрывать нечего.

**Оговорка о строгом чтении.** Terms VI.1.1 определяет Security Code как «one or more unique I.D.s, **client I.Ds**, keys, passwords, security codes, or tokens» — то есть формально даже `client_id` подпадает под запрет на раскрытие из VI.1.3. На практике `client_id` в PKCE-флоу публичен по устройству протокола и виден в адресной строке, так что буквальное применение VI.1.3 к нему абсурдно. Разъяснения Spotify по этому противоречию найти не удалось — **не удалось подтвердить**.

**Категория В — хостируемый сервис с бэкендом, собирающий чужие client_secret. Ровно то, что предлагается у нас. Такие сервисы СУЩЕСТВУЮТ и работают в проде.**

> ⚠️ **Исправление.** В первой редакции этого подраздела я написал, что действующих сервисов категории В подтвердить не удалось, и сделал из этого вывод «схема не встречается, значит нежизнеспособна». **Это было неверно.** Углублённая проверка нашла как минимум два работающих примера, причём один — крупный и коммерческий.

- **6K Labs** (виджеты для стримеров, `6klabs.com`, на главной заявлено «Join over 295.000 streamers using 6K Labs»). Документация раздела Spotify инструктирует пользователя создать собственное приложение в дашборде Spotify, открыть «View client secret» и **вставить Client ID и Client Secret в форму на сайте 6K Labs**; redirect URI при этом указывается на домене сервиса (`https://6klabs.com/redirect/spotify`). Страница документации помечена как обновлённая **13 марта 2026** — то есть уже после февральского ужесточения. Троблшутинг на той же странице оперирует ошибками `INVALID_CLIENT` и `INVALID_SECRET`. **Проверка:** `docs.6klabs.com` отдаёт HTTP 403 на прямой запрос, поэтому дословные шаги я подтвердил не с самой страницы, а через независимые описания и поисковую выдачу (**средний уровень доверия**); существование сервиса, схема с Client ID + Client Secret и наличие redirect URI на домене 6K Labs подтверждаются несколькими независимыми источниками, включая сторонние туториалы.
- **AVerMedia Creator Central** (производитель оборудования для стриминга). PDF-инструкция на `nexus.avermedia.com` описывает тот же порядок: создать приложение, вписать в Redirect URIs `https://www.avermedia.com/oauth/auth_v2.0.php`, принять Developer Terms, скопировать Client ID и Client Secret в приложение вендора. В FAQ там же есть совет держать **запасную пару ключей** и переключаться на неё при упоре в лимит (**третья сторона, средний уровень доверия**).

**Заявленная причина у обоих — rate limits, а не лимит пользователей.** Ни 6K Labs, ни AVerMedia нигде не ссылаются на development mode и потолок в 5 человек. Это важный нюанс: они пришли к BYOK, решая задачу пропускной способности, а не задачу «как обслужить больше 5 пользователей».

**Проекты, которые идут в BYOK именно из-за лимита в 5 пользователей** (GitHub, **третья сторона, средний уровень доверия**):

- **Parachord**, PR #283 от 08.02.2026, за два дня до вступления правил: «Removes the bundled Spotify fallback credentials and implements a "Bring Your Own Key" (BYOK) model… **This change is necessary because Spotify limits developer apps to 5 users in development mode, making a shared fallback key unsustainable.**»
- **WindoM**, issue #76 от 14.04.2026: «Spotify's February 2026 policy change capped all Development Mode apps at **5 users total**. **Extended Quota Mode now requires 250,000 MAU** and organizational registration — **not achievable for WindoM**.» Показательно, что и здесь бэкенд хранит только `providerClientId`, а «Client Secret — **Never stored anywhere**».
- **Grimoire** (хостируемое веб-приложение с BYOK, callback на своём домене), issue #574 от 27.07.2026 — редкий пример честной оценки цены схемы: «Under the post-March-2026 rules each of those apps is capped at **five authorised test users** and requires the developer to hold Premium… That is a **steep onboarding path** for something the marketing page presents as "connect your account and drive your own playlists".»

**Граница, которую стоит запомнить:** **n8n Cloud** BYOK НЕ использует — по документации, облачным пользователям креды вводить не нужно, у сервиса собственный аппрув. BYOK у n8n включается только при self-hosting. То есть тот же вендор в облачном продукте идёт легальным путём, а BYOK оставляет для случая, когда оператором является сам пользователь.

**Отдельно: сервисов переноса плейлистов с BYOK не нашлось вообще.** Soundiiz описывает обычный «Sign in with Spotify». TuneMyMusic с ноября 2025 — официально интегрированный партнёр Spotify, то есть работает с расширенной квотой. Ни одного bagup/transfer-сервиса и ни одного stats-сайта на BYOK подтвердить не удалось. **Вывод (мой):** в нашей продуктовой категории BYOK не практикуется — он встречается у стрим-виджетов и железа, где сценарий «один пользователь = одна машина» и так ближе к self-hosted.

**Высказывалась ли Spotify про BYOK.** Прямых заявлений о схеме «пользователь приносит свои ключи хостируемому сервису» на официальных источниках **нет — не удалось подтвердить**. Форум (community.spotify.com) стабильно отдаёт HTTP 403.

Ближайшее, что есть в официальной документации, — раздел [Open Access](https://developer.spotify.com/documentation/open-access/concepts), дословно:

> «Client IDs should be **created and managed by the partners themselves** through the dashboard.»

> «The client secret is needed to access the API and **should not be shared with users, browsers or client software**.»

**Вывод (мой):** это сказано про обратное направление (вендор не должен раздавать свой секрет пользователям), но принцип читается ясно: Spotify исходит из модели «Client ID заводит и держит тот, кто эксплуатирует интеграцию». BYOK эту модель выворачивает.

**Случаи отзыва именно за BYOK — не найдено, не удалось подтвердить.** Ни в официальных источниках, ни на GitHub, ни в новостях. 6K Labs при этом работает открыто и обновлял документацию уже после ужесточения правил.

**Вывод (мой) — и он важнее самих прецедентов:** существование 6K Labs доказывает, что схема **технически работает и де-факто терпится**, но не доказывает, что она разрешена. Terms IX.8.2–4 позволяют Spotify прекратить доступ автоматически и без предупреждения («We may or may not notify you in advance»), а перечень мер включает «revoking your Security Codes, disabling your SDA, restricting your access». В BYOK-схеме отзыв прилетает по аккаунтам пользователей, а не по нашему, — то есть риск вынесен на людей, которые о нём не подозревают. Работающий прецедент здесь означает «пока не поймали», а не «можно».

### Ответ на главный вопрос

**Построить публичный хостируемый сервис на пользовательских client_id, не нарушая Developer Terms, нельзя.** Схема в том виде, как она сформулирована (с передачей нам `client_secret`), нарушает как минимум три пункта: **VI.1.3** (пользователь раскрывает Security Codes третьей стороне), **VI.1.2** (наш сервис как один SDA использует больше одного Security Code, и секрет становится доступен третьим лицам), **IX.5** (пользователь делегирует нам свои обязанности по Developer Terms). Ни один из них не обходится разными владельцами приложений.

**То, что схема технически работает и даже встречается в проде, ничего не меняет:** 6K Labs и AVerMedia делают ровно это (см. п. 7), но публичного одобрения Spotify у них нет, а Terms IX.8 позволяет отозвать доступ в любой момент без предупреждения. Работающий прецедент означает «пока не поймали», а не «разрешено».

**Смягчённый вариант существует** — без `client_secret`, на одном `client_id` с PKCE и серверным refresh-токеном (вариант Г в «Практическом выводе» ниже). Он снимает два нарушения из трёх, но не снимает VI.1.2.

**Что в схеме самое рискованное — по убыванию:**

1. **Юридическая ответственность переложена на пользователей.** Terms VI.1.4: владелец ключей «fully responsible for all activities», в том числе совершённых третьей стороной. Мы бы предлагали посторонним людям принять на себя ответственность за наши действия, не имея возможности им это внятно объяснить. Это проблема не только с Spotify, но и с потребительским правом.
2. **Мы становимся хранилищем сотен чужих client_secret.** Компрометация нашей базы — это компрометация всех пользовательских приложений разом, с обязанностью каждого из них уведомить Spotify (VI.1.4) и с нашей ответственностью перед ними.
3. **Схема не скрываема.** Сотни dev-приложений разных владельцев с одним callback-доменом — однозначный отпечаток, обнаруживаемый одним запросом по внутренней базе Spotify. Отзыв при этом прилетит по аккаунтам пользователей, а не по нашему.
4. **Premium обязателен каждому пользователю** (владелец приложения обязан иметь Premium). Это отсекает всех, у кого бесплатный аккаунт, и добавляет тихий режим отказа: кончилась подписка — сломалась синхронизация.
5. **Онбординг нереалистичен.** Пользователь должен завести аккаунт разработчика, принять Developer Terms, создать приложение, вписать наш redirect URI, скопировать секрет. Для массового продукта это не воронка.

**Что схема действительно даёт** (фиксирую честно, чтобы не выглядело односторонним): отдельный бюджет запросов на каждого пользователя, поскольку квота считается на аккаунт разработчика. Но это и есть механизм обхода, а не побочная выгода, — и при этом урезания dev mode (поиск на 10 результатов, чужие плейлисты) остаются.

**Практический вывод.**

> ⚠️ **Техническое исправление к первой редакции.** Я утверждал, что фоновая синхронизация невозможна без `client_secret` на сервере, и что поэтому безсекретный BYOK годится только для разового экспорта из браузера. **Это неверно.** Проверка [Refreshing tokens](https://developer.spotify.com/documentation/web-api/tutorials/refreshing-tokens): при PKCE обновление токена идёт **без** заголовка `Authorization` и **без** секрета — в теле передаются `grant_type=refresh_token`, `refresh_token` и `client_id`. Секрет требуется только в классическом Authorization Code flow, где нужен `Basic base64(client_id:client_secret)`. Значит бэкенд **может** хранить PKCE-refresh-токен пользователя и обновлять его в фоне, зная только `client_id`.

Это меняет расклад: вариантов BYOK не два, а три.

- **А. Self-hosted** — пользователь разворачивает софт у себя, секрет не покидает его машину. Фоновая синхронизация работает. Но это не наш продукт: хостинг и поддержка на пользователе.
- **Б. Браузерный клиент на PKCE** (Exportify) — секрета нет, серверной стороны нет. Разовый экспорт, не синхронизация.
- **В. Наш бэкенд + чужой `client_secret`** (6K Labs, AVerMedia) — работает, но нарушает VI.1.3, VI.1.2 и IX.5 разом.
- **Г. Наш бэкенд + только чужой `client_id` + PKCE-refresh на сервере** (близко к WindoM, где «Client Secret — Never stored anywhere») — **фоновая синхронизация возможна, секрета мы не касаемся**.

**Вариант Г — наименее плохой из BYOK, но всё равно не чистый.** Он снимает два нарушения из трёх: нет раскрытия секрета (VI.1.3 в его содержательной части) и нет хранения секрета, доступного третьим лицам (VI.1.2, вторая половина). Остаётся **VI.1.2 в первой половине**: наш сервис — один SDA, работающий на N Security Code. И остаётся формальная зацепка в VI.1.1, где `client I.Ds` перечислены среди Security Code, — при буквальном чтении даже передача одного `client_id` подпадает под VI.1.3, хотя для PKCE-клиента `client_id` публичен по устройству протокола.

Плюс варианта Г не отменяются практические издержки, общие для всего BYOK: **Premium обязателен каждому пользователю**, онбординг требует завести аккаунт разработчика и принять Developer Terms, а по VI.1.4 ответственность за наши действия несёт пользователь.

**Итог.** Полностью чистого способа построить публичный хостируемый сервис на пользовательских ключах нет: любая его форма упирается минимум в VI.1.2. Если решение делать BYOK всё же принимается вопреки этому, то единственная разумная форма — **вариант Г** (только `client_id`, PKCE, никакого `client_secret` в нашей базе): он снимает самые тяжёлые нарушения и самый опасный класс риска — хранение сотен чужих секретов. Для публичного сервиса без нарушений остаются варианты из раздела 6: импорт из архива «Download your data» либо рост вне Spotify до порога extended quota.

---

## Открытые вопросы

1. **Числовые значения rate limit** для development и extended quota mode нигде официально не опубликованы; Spotify прямо пишет, что группировки и лимиты «subject to change». Нужно замерить эмпирически на собственном dev-приложении и заложить адаптивный backoff.
2. **Состав анкеты Quota Extension Request** (4 шага) виден только после подачи заявки от имени юрлица с корпоративной почты. Требования к скриншотам, демо-видео и описанию use case первоисточником не подтверждены.
3. **Противоречие Policy III.5 и III.9**: запрещает ли III.5 («product integrated with streams or content from another service») интеграцию с каталогом Яндекс.Музыки. Официального разъяснения нет. Стоит задать вопрос в Spotify Developer Community и зафиксировать ответ.
4. **Применяется ли критерий 250k MAU буквально** или это описание «идеального» заявителя. В форуме есть жалобы на отказы у проектов меньшего масштаба, но официального подтверждения жёсткости порога нет.
5. **Отзывается ли refresh-токен при отключении приложения пользователем** — механизм в документации не описан. Проверить экспериментально.
6. **Потолок offset** для `GET /me/tracks` и `GET /playlists/{id}/items` в документации не указан (в отличие от `/me/playlists`, где явно 100.000). При библиотеках в десятки тысяч треков это стоит проверить на практике.
7. **Насколько полно ISRC покрывает каталог Яндекс.Музыки.** ISRC на стороне Spotify доступен (возвращён в марте 2026), но неизвестно, по всем ли трекам он есть у Яндекса и насколько совпадает. Нужен эксперимент на реальной библиотеке: доля матчей по ISRC против фолбэка «артист + название + альбом + длительность», особенно на кириллице, сборниках и ремастерах. Отдельно проверить, хватает ли 10 результатов поиска в dev mode для фолбэка.
8. **Как совместить UI миграции с требованием** «Spotify content should never be seated next to content from similar services». Нужно продумать компоновку и, возможно, уточнить трактовку у Spotify.
9. **Путь через «Download your data»**: формат архива, состав полей, сроки подготовки, и главное — не запрещает ли пользовательское соглашение Spotify (не Developer Terms) загружать этот архив в сторонний сервис. Не проверялось.
10. **Сторона Яндекс.Музыки** в этом исследовании не рассматривалась: наличие официального публичного API, условия использования и лимиты — отдельная задача.
11. **Доступность Spotify в России.** Официально Россия не входит в список стран Spotify. Фактическое состояние (работают ли существующие аккаунты, веб-плеер) подтверждается только источниками низкого доверия и требует отдельной проверки, если целевая аудитория — российские пользователи.
12. **Есть ли у 6K Labs особая договорённость со Spotify.** Сервис с заявленными 295 тыс. стримеров открыто практикует BYOK со сбором `client_secret` и обновлял документацию уже после февральского ужесточения. Либо Spotify об этом не знает, либо терпит, либо у них отдельное соглашение. Различить эти варианты по публичным источникам не удалось.
13. **Считает ли Spotify нарушением вариант Г** (наш бэкенд, только чужой `client_id`, PKCE, refresh на сервере). Формально VI.1.2 нарушается, но содержательно схема ближе к self-hosted. Разъяснений нет; это единственный вопрос из BYOK-блока, который имеет смысл задать Spotify напрямую, — он про архитектуру, а не про «можно ли обойти лимит».

---

*Дата исследования: 15 сентября 2026 года.*

*Редакции документов на эту дату: Spotify Developer Terms — версия 10, effective 15 May 2025; Spotify Developer Policy — effective 15 May 2025. Страницы документации Spotify дат обновления не публикуют; датировка изменений дана по блог-постам и чейнджлогам.*
