# Soundiiz: разбор чужого продукта

> Контекст: проектируем сервис односторонней синхронизации библиотеки Spotify → Яндекс.Музыка (лайки, подписки на артистов, плейлисты; удаления не зеркалим). Бэкенд на Python.
> Объект изучения: [Soundiiz](https://soundiiz.com) — действующий коммерческий сервис переноса музыки, поддерживает и Spotify, и Яндекс.Музыку.
> Смежные документы: [`yandex-music-access.md`](./yandex-music-access.md) (легальность доступа к Яндекс.Музыке), [`spotify-api-quota.md`](./spotify-api-quota.md).

---

## Краткий ответ

Soundiiz решил близкую к нашей задачу и решил её разумно, но его центральная продуктовая ставка — **разовый перенос, а не синхронизация**: синхронизация у них существует только для плейлистов, работает по расписанию (день/неделя/месяц) и принципиально не умеет лайки, альбомы и подписки на артистов — то есть ровно того, что мы считаем приоритетом, у них нет. По матчингу они подтверждают наш худший сценарий: сопоставление идёт по метаданным (название, артист, альбом, длительность), **ISRC используется только «когда доступен»** — как ускоритель, а не как ключ; настроек строгости для пользователя нет вообще, зато есть отличный механизм **matching rules** — пользователь один раз вручную привязывает трек на сервисе A к треку на сервисе B, и правило переиспользуется во всех будущих операциях, бесплатно на всех тарифах. Их модель денег показывает, где дорого: бесплатно — сколько угодно переносов плейлистов, но **не больше 200 треков за раз**, а избранное целиком и батчи — только платно; платят не за объём данных, а за массовость операций, потому что дефицитный ресурс — исходящие запросы к чужим API в единицу времени (у них есть даже отдельный код ошибки на исчерпание общей квоты к приёмнику). По Яндексу: официального партнёрства у них нет, справка описывает вход по короткому коду (OAuth device flow) и прямо объявляет старую форму логина и пароля несуществующей, а в публичном ответе на отзыв компания признаёт, что «Yandex Music does not provide an official public API» и что вход идёт **через их серверы в США** — из-за чего Яндекс шлёт пользователю письмо о подозрительном входе. Два вывода, которые больнее всего бьют по нашему замыслу: на нашем направлении (**в** Яндекс) у нас конкурент — штатный импорт самой Яндекс.Музыки, а единственный найденный случай того, чем заканчивается наш сценарий, — это account-level блокировка `403 API access restricted` у человека, написавшего свой синхронизатор на неофициальной библиотеке.

---

## Как собирались данные

Страницы `support.soundiiz.com` отдают 403 при прямом обращении (проверено и через WebFetch, и через curl с браузерным User-Agent). Обход: **Zendesk Help Center API того же справочного центра открыт** —

```
https://support.soundiiz.com/api/v2/help_center/en-us/articles.json?per_page=100&page=N
```

Так 15.09.2026 выгружены **все 172 статьи справки целиком**, с полными телами, датами создания и датами последней правки. Это первоисточник того же уровня доверия, что и сами страницы, поэтому цитаты из справки ниже **не** помечены как пониженное доверие. Ссылки в тексте ведут на человекочитаемые URL тех же статей.

**Важная оговорка про даты.** Распределение `edited_at` по всем 172 статьям показывает, что **весь справочный центр переписан одним заходом 22–23 августа 2026**: 81 статья правлена 22.08, ещё 63 — 23.08, то есть 144 из 172 за два дня; ни одной правки раньше 17.08.2026 в базе нет. Поэтому **дата правки статьи не датирует изменение продукта** — она датирует переписывание текста. Даты `created_at` при этом настоящие и содержательные (по ним видно, когда проблема впервые возникла).

Отдельно: **Wayback Machine из этого окружения недоступен** — и `web.archive.org`, и `archive.ph` не отвечают (таймауты и сбросы соединения, при том что прочие домены доступны). Поэтому сравнить исторические версии страниц не удалось, и все выводы об «как было раньше» опираются на косвенные признаки, что отмечено по месту.

Отдельно помечено пониженное доверие там, где источник — сторонний обзор, форум или отзыв.

**Попутная поправка к постановке задачи:** Soundiiz существует не с ~2015, а **с 2013 года**. Их собственная формулировка — «Soundiiz has operated since 2013, is run by BRICKOFT SAS in France» ([Is Soundiiz Safe and Legit](https://support.soundiiz.com/hc/en-us/articles/360009868074-Is-Soundiiz-Safe-and-Legit-Security-and-Privacy-Explained)); [Википедия](https://en.wikipedia.org/wiki/Soundiiz) даёт дату основания 09.01.2013 и основателей Thomas Magnano и Benoit Herbreteau. 2015 год — это год партнёрства с TIDAL, вероятный источник путаницы. Разница существенна: это 13 лет накопленной работы над матчингом, а не 11.

---

## 1. Функциональная карта

### Что переносится вообще

| Тип контента | Перенос | Синхронизация |
|---|---|---|
| Плейлисты | да | **да** |
| Избранные треки (лайки) | да, **платно** | нет |
| Избранные альбомы | да, **платно** | нет |
| Избранные артисты (подписки) | да, **платно** | нет |
| Подкасты | **нет** | нет |
| История прослушиваний | **нет** (см. ниже) | нет |
| Папки плейлистов / иерархия | **нет** | нет |

Источники: [«How to Use Soundiiz to Transfer Playlists and Favorites»](https://support.soundiiz.com/hc/en-us/articles/360010097413-How-to-Use-Soundiiz-to-Transfer-Playlists-and-Favorites) (ред. 01.09.2026), [страница тарифов](https://soundiiz.com/pricing).

**Подкасты не поддерживаются**, и объяснение ровно техническое: «many podcasts are only available on one platform. While Soundiiz is doing a matching process, we will not be able to match them if they are only existing in one place» ([Can Soundiiz convert/transfer podcasts](https://support.soundiiz.com/hc/en-us/articles/360018547179-Can-Soundiiz-convert-transfer-podcasts-to-a-music-service)).

**История прослушиваний не переносится.** Есть только скробблинг в Last.fm/ListenBrainz — пользователь сам выбирает треки и проставляет время. Причём: «Spotify only makes a limited recently played list available to Soundiiz, not your complete listening history», записи старше 14 дней отбрасываются, на бесплатном тарифе не более 200 треков за операцию ([How to Scrobble to Last.fm or ListenBrainz](https://support.soundiiz.com/hc/en-us/articles/35699146765202-How-to-Scrobble-to-Last-fm-or-ListenBrainz-with-Soundiiz), ред. 12.09.2026).

**Папки плейлистов не переносятся**, причина общая для отрасли: «Music-service APIs expose playlists as separate objects, but folder information is often unavailable, read-only, or represented differently from one service to another» ([Can Soundiiz Transfer Playlist Folders](https://support.soundiiz.com/hc/en-us/articles/24481596645266-Can-Soundiiz-Transfer-Playlist-Folders-and-Folder-Structure)).

### Отдельно: у избранного нельзя сохранить порядок

Это прямо касается нашего переноса лайков, и объяснение у них лучшее, что я видел:

> «A playlist is a list, so its order is part of it and travels with it. Your favorites are not a list, they are a collection sorted by the date you added each item, and that date is set by the service at the moment it receives the song. **We can hand over your music, we cannot hand over a past date with it.** So a favorites transfer arrives as a block, all stamped with today, and each service then sorts that block its own way.»
> — [Favorites are not kept in order after a transfer](https://support.soundiiz.com/hc/en-us/articles/360018381120-Favorites-are-not-kept-in-order-after-a-transfer)

Порядок сохраняется внутри плейлиста и **не сохраняется** у лайков — ни на одном сервисе.

### Что из этого доступно для Яндекс.Музыки

Всё, кроме подкастов и истории. Страница импорта заявляет: «Import your playlists, albums, artists, and favorite tracks to Yandex Music» ([soundiiz.com/yandex-music/import-playlist](https://soundiiz.com/yandex-music/import-playlist)). Туториал Spotify → Яндекс.Музыка перечисляет те же четыре категории ([soundiiz.com/tutorial/spotify-to-yandex-music](https://soundiiz.com/tutorial/spotify-to-yandex-music)).

Синхронизация плейлистов с Яндексом как приёмником заявлена — существуют [sync-spotify-with-yandex-music](https://soundiiz.com/tutorial/sync-spotify-with-yandex-music) и [yandex-music/sync-playlist](https://soundiiz.com/yandex-music/sync-playlist).

Яндекс.Музыка есть в списке из 48 платформ на [странице статуса](https://soundiiz.com/platform-status) со статусом Operational (проверено 15.09.2026). Из русскоязычных сервисов там же — Zvuk.

**Лимиты приёмника, документированные для Яндекса:**

- **800 плейлистов на аккаунт** — «A Yandex Music account can contain up to 800 playlists, including playlists created through Soundiiz transfers» ([Yandex Music Playlist Limit](https://support.soundiiz.com/hc/en-us/articles/7554709273234-Yandex-Music-Playlist-Limit-800-Playlists-per-Account), создана 09.09.2022). Ссылаются на документацию самого Яндекса.
- **10 000 треков в плейлисте** ([Maximum Playlist Size and Track Limits by Music Service](https://support.soundiiz.com/hc/en-us/articles/24441522391442-Maximum-Playlist-Size-and-Track-Limits-by-Music-Service), «Last reviewed: August 2026»).

### Вывод

Функционально Яндекс.Музыка у них — полноценная платформа, а не урезанный коннектор: все четыре интересующих нас типа контента поддержаны в обе стороны. Ограничения, которые они документируют по Яндексу, — это ограничения самого Яндекса, а не их интеграции.

---

## 2. Разовый перенос против постоянной синхронизации

Самое проработанное место у них и самое поучительное для нас.

### Синхронизация существует, но только для плейлистов

> «A Sync is for playlists only. It does not synchronize Liked Songs, favorite tracks, albums, artists or an entire music library.»
> — [How Soundiiz Playlist Sync Works: Direction, Add vs Replace, and Frequency](https://support.soundiiz.com/hc/en-us/articles/360010006193-How-Soundiiz-Playlist-Sync-Works-Direction-Add-vs-Replace-and-Frequency) (создана 01.10.2018, ред. 27.08.2026)

Обходной путь, который они предлагают сами: лайки показываются в интерфейсе как **виртуальный «Generated» плейлист** («Loved Tracks», «Liked Songs (Loved Tracks)» и т.п.), и вот его уже можно поставить источником синхронизации. Но: «This synchronizes the playlist content. **It does not add the tracks as Likes or Favorites on the destination**» ([Transfer Liked Songs and Favorites](https://support.soundiiz.com/hc/en-us/articles/10296626837394-Transfer-Liked-Songs-and-Favorites-with-Soundiiz)).

**То есть непрерывной синхронизации лайков как лайков у Soundiiz нет.** Это ровно то, что мы собираемся делать.

### Направление: строго одностороннее

> «Each Soundiiz Sync runs in one direction: from one source playlist to one destination playlist. It is not a bidirectional mirror. <…> Changes made in the destination are not sent back to the source by that Sync. **Soundiiz does not merge changes made independently on both sides.**»

Направление выбирает пользователь при создании. Двусторонней синхронизации нет; чтобы разослать один источник в несколько приёмников, создаётся несколько синхронизаций — «One Sync slot connects one source playlist to one destination playlist».

### Что происходит при удалении трека в источнике — есть настройка

Два режима обновления, и это прямой ответ на наш вопрос:

| Режим | Что делает | Удаление зеркалится? |
|---|---|---|
| **Add** | «keeps the current destination playlist and appends matched source tracks that are not already present» | **Нет.** «Tracks removed from the source are not removed from the destination. Tracks added directly to the destination remain there.» |
| **Replace** | «rewrites the destination tracklist using the tracks currently found in the source playlist» | **Да.** «Destination tracks that are not in the source are removed.» |

Оба — из [той же статьи](https://support.soundiiz.com/hc/en-us/articles/360010006193-How-Soundiiz-Playlist-Sync-Works-Direction-Add-vs-Replace-and-Frequency). На витрине это же подано как «Add only: keep existing tracks and append new ones» и «Replace all: fully mirror the source playlist», с выбором режима на каждый плейлист отдельно ([soundiiz.com/auto-sync-playlist](https://soundiiz.com/auto-sync-playlist)).

**Режим Add — это буквально наша модель.** Она у них есть, вынесена в UI как явный выбор и описана честно, включая неприятную деталь: «Soundiiz checks the destination before adding tracks, but different releases or versions of the same song can still appear separately» — то есть дедупликация на приёмнике неидеальна, и они это признают.

Есть и защита от вырожденного случая: «Review advanced options before allowing an empty source to affect the destination» — отдельно обрабатывается ситуация «источник вдруг стал пустым», чтобы Replace не вычистил приёмник.

Неприкосновенность источника гарантируется отдельно: «Replace affects the destination only. <…> It still does not remove or modify anything in the source playlist» ([Does Soundiiz Delete My Playlists or Favorites During a Transfer?](https://support.soundiiz.com/hc/en-us/articles/360013626919-Does-Soundiiz-Delete-My-Playlists-or-Favorites-During-a-Transfer)).

### Частота и что запускает синхронизацию

Только расписание: **daily / weekly / monthly**. Вебхуков нет ни на входе, ни на выходе.

**Точное время выбрать нельзя, и это осознанное инженерное решение:**

> «Every Sync depends on the source and destination services. Those services limit how many API requests can be made within a given period. **Soundiiz therefore places each execution in an available time slot instead of letting every account choose the same busy hour.**»
> — [Why Can't I Choose an Exact Time for a Soundiiz Sync?](https://support.soundiiz.com/hc/en-us/articles/360019147680-Why-Can-t-I-Choose-an-Exact-Time-for-a-Soundiiz-Sync)

Там же прямое предупреждение: «Do not use a Sync as a deadline-sensitive scheduler». Часовой пояс на отдельную синхронизацию тоже не настраивается.

Ручной запуск — кнопка **«Run now»**, платная:

> «due to the APIs Quota/Rate limit of requests per second and many other parameters, we have to limit the usage of this feature to our paid offers only and for some synchronizations at a time. <…> **Three of your Syncs can run at the same time.**»
> — [About "Run now" button](https://support.soundiiz.com/hc/en-us/articles/4406331379602-About-Run-now-button-and-running-a-Sync-immediately)

Плюс отдельная блокировка: нельзя запустить вручную, если к тому же сервису-приёмнику уже идёт другая синхронизация. YouTube и YouTube Music считаются одним сервисом.

### Дифференциальная синхронизация, а не полный передоклад

Ключевая архитектурная деталь: они хранят состояние **обоих** плейлистов с прошлого прогона и сравнивают.

> «A Sync compares both playlists with the state they had at the previous run. When neither the source nor the destination changed since then, **there is nothing to do and the run ends without touching anything.**»
> — [About "Run now" button](https://support.soundiiz.com/hc/en-us/articles/4406331379602-About-Run-now-button-and-running-a-Sync-immediately)

Механика с 2019 года: в релизной заметке про Quick Matching сказано, что синхронизации «now run only if there's a change in your source/destination tracklist» ([блог, 29.05.2019](https://soundiiz.com/blog/quick-matching-and-more-improvements/)).

### Нестандартный источник: URL или собственный JSON

Источником синхронизации может быть не только плейлист:

- share-ссылка на плейлист сервиса (сервис должен быть подключён — «Soundiiz reads the playlist through the service itself»);
- любая публичная веб-страница, с которой они выцепляют узнаваемые треки;
- **публичный URL, отдающий JSON**, который пользователь хостит и обновляет сам.

Минимальный JSON: название плейлиста и треклист, где «A track needs a title, an ISRC, or a platform and id pair» ([Auto Sync from Share Link URL or JSON File](https://support.soundiiz.com/hc/en-us/articles/360010906319-Auto-Sync-from-Share-Link-URL-or-JSON-File)). Применение — радиостанции зеркалят эфир, бренды — музыку в магазинах.

### Лимиты на число синхронизаций

| Тариф | Слотов |
|---|---|
| Free | **1** |
| Premium | **20** |
| Creator | **50**, расширяется до **2 000** |

Источники: [страница тарифов](https://soundiiz.com/pricing), [How to Get More Sync Slots](https://support.soundiiz.com/hc/en-us/articles/360013220240-How-to-Get-More-Sync-Slots-in-Soundiiz) — сверх 300 слотов докупается пачками по 100, «Additional 100-slot bundles are available only with Creator».

**Бесплатный слот протухает по бездействию:**

| Частота | Автопауза после |
|---|---|
| Daily | 30 дней |
| Weekly | 12 недель |
| Monthly | 6 календарных месяцев |

([Soundiiz Free Plan Limits](https://support.soundiiz.com/hc/en-us/articles/360017513680-Soundiiz-Free-Plan-Limits-What-You-Can-Do-Without-Premium), ред. 07.09.2026). «Premium and Creator syncs are never retired this way».

### Почему синхронизация ломается

Три причины, и первая — наша будущая головная боль ([Why my sync stopped running](https://support.soundiiz.com/hc/en-us/articles/32514982133650-Why-my-sync-stopped-running-and-how-to-turn-it-back-on), создана 13.01.2026):

1. **«A music service dropped your authorization.»** «Services end the permission they granted us whenever they choose, so nothing you did caused it, and **every sync touching that service stops on the same day.**»
2. Плейлист на одном из концов удалён, отписан или стал приватным.
3. Бесплатный слот протух по бездействию.

Важное продуктовое решение: **синхронизация выключается, а не падает молча**, и пользователю уходит письмо. При этом «Nothing was lost while it was off. Both playlists stayed exactly as the last successful run left them. Switching the sync back on picks up from there, it does not start over.»

### Вывод

Их модель — «одно направление, один плейлист, одно расписание, дифференциальный прогон по сохранённому состоянию, авто-выключение при потере токена». Режим Add == наша модель. Но синхронизация принципиально не покрывает лайки и подписки — ровно тот кусок, который мы считаем приоритетным. Значит, либо мы делаем то, чего на рынке нет, либо есть причина, по которой этого не делают: у избранного нет порядка и нет даты (раздел 1), а токены протухают (раздел 5).

---

## 3. Сопоставление треков

### На чём они матчат

> «It uses metadata such as the track title, artist, album, duration and, **when available**, the ISRC recording identifier to find the equivalent release in the destination catalog.»
> — [How to Use Soundiiz to Transfer Playlists and Favorites](https://support.soundiiz.com/hc/en-us/articles/360010097413-How-to-Use-Soundiiz-to-Transfer-Playlists-and-Favorites)

То же другими словами в статье про безопасность: «It uses metadata such as titles, artists, albums, durations, and identifiers to find corresponding catalog items» ([Is Soundiiz Safe and Legit](https://support.soundiiz.com/hc/en-us/articles/360009868074-Is-Soundiiz-Safe-and-Legit-Security-and-Privacy-Explained)).

**ISRC упоминается явно и неоднократно, но всегда как опциональный ускоритель:**

- Колонка `isrc` в формате CSV-импорта: «Optional recording code. **A valid ISRC can identify a track without a title.**» И там же формат: «An ISRC contains two letters, three letters or digits, then two and five digits, for example FR-AB5-07-12345» ([What is the CSV format](https://support.soundiiz.com/hc/en-us/articles/360010006793-What-is-the-CSV-format-to-import-playlists-and-favorites), ред. 07.09.2026).
- В экспорте ISRC и UPC — штатные поля. Заголовок экспорта плейлиста: `title,artist,album,isrc,platform,trackId,duration,addedDate,addedBy,url`. Пояснение: «A cell is left empty when the music service does not give us the value. **An ISRC or a UPC is the industry code of a recording or of a release, and it is what identifies a track most reliably when you move it elsewhere.**» ([How to Export Your Playlists and Favorites to a File](https://support.soundiiz.com/hc/en-us/articles/38063068900754-How-to-Export-Your-Playlists-and-Favorites-to-a-File))
- В ручном добавлении трека: «Search by title and artist, paste a track URL, or enter an ISRC. <…> A URL or ISRC identifies a specific recording and can reduce ambiguity» ([How to Add a Track to a Playlist](https://support.soundiiz.com/hc/en-us/articles/360012968280-How-to-Add-a-Track-to-a-Playlist-or-Import-Favorites-in-Soundiiz)).

Косвенное подтверждение, что ISRC есть не везде: объясняя, почему перенос из YouTube даёт ноль, они пишут — «A video carries a title and nothing else, no artist, no album, **no industry code**, so the search has very little to go on» ([Conversion Fail / Not found / low score](https://support.soundiiz.com/hc/en-us/articles/360009994213-Keep-getting-an-error-message-Conversion-Fail-Not-found-low-score)).

В блоге список шире: «Soundiiz works with many music metadata, including ISRC, UPC, featured artists, mixes, and duration» ([блог, 25.05.2023, Nicolas Rogès](https://soundiiz.com/blog/transfer-music-data-from-one-service-to-another/)).

### Показывают ли ненайденные треки — да, и подробно

Три уровня отчётности.

**Score.** Результат переноса — процент: «A score, such as 78 percent → 78 tracks out of 100». Что считается нормой: «Mainstream releases usually cross ninety percent, while **local labels, classical, DJ edits and self-released tracks come out much lower on any service**» ([Conversion Fail](https://support.soundiiz.com/hc/en-us/articles/360009994213-Keep-getting-an-error-message-Conversion-Fail-Not-found-low-score)).

**Экран «Show skipped».** «On the result of the transfer, choose Show skipped. Every track we could not match is listed there, with a quick search field above it when the list is long.»

**CSV-экспорт ненайденного.** Для батчей — «Export errors»: «Soundiiz generates a CSV containing only the tracks not found for that playlist» ([Exporting "Not Found" Items from Batch Transfers](https://support.soundiiz.com/hc/en-us/articles/30869252204306-Exporting-Not-Found-Items-from-Batch-Transfers)).

**Сроки хранения отчётов — короткие** ([Can I Recover Old Transfer, Batch, or Sync Results?](https://support.soundiiz.com/hc/en-us/articles/38130467755794-Can-I-Recover-Old-Transfer-Batch-or-Sync-Results), создана 17.08.2026):

| Операция | Сколько живёт детальный результат |
|---|---|
| Разовый перенос | только на финальном экране этого переноса |
| Батч | **7 дней** |
| Синхронизация | **5 последних прогонов** |

«Old detailed results cannot be recovered after their availability period has passed.» История синхронизации показывает число прогонов, средний score и потрековую детализацию ([Synchronization History](https://support.soundiiz.com/hc/en-us/articles/360012921100-Synchronization-History)). Откатить прогон нельзя: «Not from the history, which records what happened and does not roll it back» — но можно выгрузить CSV и восстановить руками.

### Ручное сопоставление — да, это отдельная подсистема

**Matching Rules** — самая интересная их идея ([How to Create and Manage Matching Rules](https://support.soundiiz.com/hc/en-us/articles/360012449999-How-to-Create-and-Manage-Matching-Rules-in-Soundiiz), создана 06.03.2020, ред. 07.09.2026; анонс — [блог, 15.04.2020](https://soundiiz.com/blog/improve-your-syncs-set-your-own-matching-rules/)):

> «A matching rule tells Soundiiz exactly which track, album, or artist on one music service corresponds to an item on another service. Soundiiz then uses that rule **instead of its automatic matching result** in future transfers and playlist synchronizations.»

Свойства, каждое из которых стоит забрать:

- **Правило двунаправленное.** «The same rule is used in both directions. For example, a Spotify track matched with an Apple Music track is also recognized when transferring from Apple Music to Spotify.»
- **Правило действует вперёд, не назад.** «Rules apply to future transfers and Sync runs. Creating a rule does not replay or modify a completed transfer.»
- **Правило на альбом порождает правила на треки.** «When both albums contain the same number of tracks, Soundiiz pairs them in album order and creates a rule for each pair.» Если число треков различается — остаётся только правило на альбом.
- **Правила привязаны к региону каталога.** «Rules are associated with the catalog region detected for each connected service because music availability can differ by country.»
- **Есть отрицательное правило.** «If a track, album, or artist does not exist on a destination service, select the crossed-out *This track/album/artist is not existing on [service]* result. Soundiiz will then treat that item as unavailable on that service **instead of selecting another result through automatic matching**.»
- **Правило требует идентификатора с обеих сторон.** «A rule needs both items to be identified on their own service <…> When one of the two items carries no identifier, Soundiiz declines the rule rather than saving one that would never be applied.»
- **Бесплатно на всех тарифах.** «Matching rules are available with every Soundiiz plan, free accounts included.»

Как задаётся соответствие: поиск по названию и артисту, **вставка ссылки на трек**, либо **ввод ISRC** (для альбомов — UPC, для артистов — только имя или URL).

Создать правило можно прямо из результата — кнопка **Fix**. И есть честное ограничение: **у неверно сматченного трека кнопки Fix нет**, потому что формально трек найден:

> «A track matched with the wrong version has no Fix button: change it on the destination platform, or add the rule yourself.»
> — [Wrong Track Matches](https://support.soundiiz.com/hc/en-us/articles/32567703886098-Wrong-Track-Matches-Causes-How-to-Fix-Them)

Ещё тонкость, которая ждёт и нас: правило не применится, пока синхронизации нечего делать. «If neither the source nor the destination playlist changed since the last run, the Sync has nothing to do and **your new rule waits for the run after that.** Add or remove a track on either side to give it work.»

Более грубый ручной путь — на экране скипнутых: «A search opens on the destination service, already filled in with the title and the artist. **You can also paste the link of the track from that service, which is the surest way when several versions exist.**»

Отдельно: на шаге скробблинга платным пользователям разрешают **редактировать название, артиста и альбом** перед отправкой ([How to Scrobble](https://support.soundiiz.com/hc/en-us/articles/35699146765202-How-to-Scrobble-to-Last-fm-or-ListenBrainz-with-Soundiiz)).

### Настройки строгости матчинга — НЕТ

Проверено сплошным поиском по всем 172 статьям справки: **ни одной настройки строгости, порога или «точно/приблизительно» для пользователя не существует**. Все вхождения слова «strict» оказались словом «restricted». Настройка ровно одна, и она не про это — Add/Replace.

Поведение зашито в алгоритм, и в двух статьях описано **противоречиво**:

- [Conversion Fail](https://support.soundiiz.com/hc/en-us/articles/360009994213-Keep-getting-an-error-message-Conversion-Fail-Not-found-low-score): «Only another version exists there. A live take, a remix, a remaster or a radio edit is a different recording, and **we would rather report nothing than hand you a version you did not ask for**.» — консервативно, лучше пропустить.
- [Wrong Track Matches](https://support.soundiiz.com/hc/en-us/articles/32567703886098-Wrong-Track-Matches-Causes-How-to-Fix-Them): «The original may not be available on the destination platform. **Soundiiz finds the closest available match rather than skipping the track entirely.**» — наоборот, лучше подставить похожее.

Это не придирка к формулировкам: две противоположные политики в одной справке означают, что поведение зависит от чего-то, что наружу не описано — почти наверняка от уверенности матча. Третья формулировка косвенно это подтверждает: трек может пропасть потому, что «The track could not be matched **with enough confidence**» ([Transfer Liked Songs and Favorites](https://support.soundiiz.com/hc/en-us/articles/10296626837394-Transfer-Liked-Songs-and-Favorites-with-Soundiiz)).

**Порог уверенности у них есть, просто он не выведен наружу.**

### Что они пишут про разные версии треков

Каталог причин неверного матча — практически готовый список наших будущих багов ([Wrong Track Matches](https://support.soundiiz.com/hc/en-us/articles/32567703886098-Wrong-Track-Matches-Causes-How-to-Fix-Them), создана 15.01.2026):

| Проблема | Их объяснение |
|---|---|
| Концертная вместо студийной | студийной нет в каталоге, либо у концертной ближе совпадение названия |
| Ремикс вместо оригинала | оригинала нет, либо ремикс выше в выдаче поиска |
| Ремастер вместо оригинала | «Platforms often replace old albums with remastered versions» |
| Кавер вместо оригинала | то же название, другой артист; оригинал может быть недоступен |
| Совсем другая песня | одноимённые артисты или одноимённые песни |
| Трек не найден | нет в каталоге приёмника, региональные ограничения |

Причины второго уровня: разные лицензионные соглашения у каталогов, разница в метаданных («The Beatles» vs «Beatles», «feat.» vs «ft.», диакритика), одноимённые артисты, региональная доступность.

Формулировка, которую стоит скопировать в наш собственный FAQ дословно:

> «No service can guarantee perfect matching because platforms have different catalogs and metadata. We optimize for the best possible match, but some manual correction may be needed.»

И про то, что каталог решает всё: «If a recording is simply absent from the destination, no search, no rule and no plan will make it appear. The catalog of each service decides, and it is theirs, not ours.» Плюс важное для монетизации: «**Would a paid plan find more tracks? No.** A plan changes how much you can move and how often, never what the destination service holds.»

Наконец, разумный совет про транзиентные ошибки: «Is it worth running the transfer again? Yes, **once**, especially if nothing at all came through. Services do go down for a while, and a second run some hours later often completes.»

### Заявленное качество матчинга

Аккуратно: **в актуальных материалах Soundiiz конкретной цифры точности нет**, и это сделано демонстративно. Их же сравнительный обзор от 01.09.2026:

> «There is no single accuracy rate for playlist transfers. Results vary by source and destination service, catalog region, release availability, and the metadata each service provides.»
> — [Best playlist transfer tools in 2026](https://soundiiz.com/blog/best-playlist-transfer-tools/)

Цифра «95%» встречается в поисковых сниппетах по их домену, но **на живых страницах подтвердить её не удалось** — помечаю как неподтверждённое. В блоге 2023 года только качественные заявления: «having one of the best, if not THE best, algorithms on the market, improved daily since our launch in 2013», умение обрабатывать «remixes, karaoke versions of songs, acoustic covers, sped up» ([блог, 25.05.2023](https://soundiiz.com/blog/transfer-music-data-from-one-service-to-another/)).

Независимый замер есть, но с прямым конфликтом интересов — обзор на сайте конкурирующего продукта PlaylistGo (**низкое доверие**): ~93% точности, 1000 треков за 3 минуты, 3.2% неудач, и главная претензия — **~7.5% треков сматчились на другое издание без уведомления пользователя** ([playlistgo.io, 09.06.2026, обновлён 13.07.2026](https://www.playlistgo.io/reviews/soundiiz-review/)). Эта претензия логически согласуется с их собственной справкой (у неверного матча нет кнопки Fix), поэтому направление критики считаю правдоподобным, конкретные цифры — нет.

Их собственная оценка времени переноса ([How Long Does a Music Transfer Take?](https://support.soundiiz.com/hc/en-us/articles/32567678192658-How-Long-Does-a-Music-Transfer-Take)): до 100 треков — секунды, 100–500 — 1–3 минуты, 500+ — 3–10 минут, «full library (thousands of tracks)» — 10–30+ минут. Причина медленности названа прямо: «Music platforms limit how many requests can be made per minute. **Soundiiz respects these limits to protect your account.**»

### MusicBrainz и Discogs: в какой они там роли

**Ответ: это пользовательские платформы-коннекторы (источник/приёмник), а не внутренний справочник метаданных.**

Доказательства:

1. Обе значатся в списке из 48 платформ на [странице статуса](https://soundiiz.com/platform-status) наравне со Spotify, Яндекс.Музыкой, Setlist.fm, Reddit и Hype Machine — то есть в реестре живых интеграций со статусом Operational.
2. У обеих есть отдельные страницы — [soundiiz.com/musicbrainz](https://soundiiz.com/musicbrainz), [soundiiz.com/discogs](https://soundiiz.com/discogs) — с тем же шаблоном «Import playlists to / Export playlists from / Synchronize <платформа> playlists», что и у Яндекс.Музыки, и с туториалами вида «Transfer from Discogs to Spotify», «Sync a MusicBrainz playlist with Apple Music». Это не catch-all роутинг: несуществующие слаги отдают 404 (проверено 15.09.2026: `/musicbrainz` → 200, `/discogs` → 200, `/foobarmusicxyz` → 404).
3. **Ни MusicBrainz, ни Discogs не упоминаются ни разу ни в одной из 172 статей справки** (сплошной поиск, 15.09.2026) — ни как источник метаданных, ни как что-либо ещё.

Про MusicBrainz на карточке написано ровно как про внешнюю базу: «an open, community-maintained music database that provides detailed metadata about artists, albums, and tracks to power music applications worldwide» — но это описание самого сервиса, а не заявление о том, что Soundiiz его использует внутри.

**Вывод:** это пользовательские коннекторы. Свидетельств использования MusicBrainz/Discogs как внутреннего справочника при матчинге **не найдено**; отсутствие упоминаний не доказывает обратного — это просто не документировано.

### Вывод по матчингу

Метаданные плюс ISRC когда повезёт, скрытый порог уверенности, никаких ручек для пользователя, но полноценный слой ручных исправлений, который **накапливается и переиспользуется**. Стратегически это правильный размен: вместо того чтобы объяснять пользователю, что такое строгость матчинга, ему дают исправить конкретный трек один раз навсегда.

---

## 4. Модель тарификации и лимиты

Данные со [страницы тарифов](https://soundiiz.com/pricing) (проверено 15.09.2026) и из [Soundiiz Free Plan Limits](https://support.soundiiz.com/hc/en-us/articles/360017513680-Soundiiz-Free-Plan-Limits-What-You-Can-Do-Without-Premium).

| | Free | Premium | Creator |
|---|---|---|---|
| Цена | €0, бессрочно | **€39/год** (€3.25/мес при годовой оплате) или **€5/мес** | **€75/год** (€6.25/мес при годовой) или **€9.50/мес** |
| Переносов плейлистов | не ограничено, **по одному за раз** | не ограничено | не ограничено |
| Треков за один перенос | **до 200 выбранных** из плейлиста любого размера | без лимита | без лимита |
| Совокупная квота треков | **нет** | нет | нет |
| Избранное (лайки/альбомы/артисты) | **нет** | да | да |
| Батч-переносы | **нет** | да | да |
| Перенос «Generated» плейлистов | **нет** | да | да |
| Слоты синхронизации | 1 (с автопаузой) | 20 | 50 → 2 000 |
| «Run now» | **нет** | да | да |
| Экспорт в файл | **нет** | да | да |
| Matching rules | **да** | да | да |
| API-ключ | нет | нет | **да** (BETA) |

AI-генерация плейлистов на витрине указана как «Up to 20 per 24 hours», в справке для бесплатного тарифа — просто «Limited generations per 24 hours»; к какому именно тарифу относится цифра 20, из разметки страницы однозначно **не удалось определить**.

Формулировка лимита 200 важна: **это не «первые 200», а «любые 200 на выбор»** — «The first 200 tracks are selected by default, and you can change the selection». И лимит не кумулятивный: «It applies separately to each transfer, not across your account».

Разовая покупка: справка описывает «One-time Premium access» — один платёж, все функции Premium на **7 дней**, без подписки и без сохранения платёжных данных ([Can I Pay for Soundiiz Once](https://support.soundiiz.com/hc/en-us/articles/360009510034-Can-I-Pay-for-Soundiiz-Once-or-Subscribe-for-One-Month)). На самой витрине тарифов этот вариант сейчас не показан — там предлагают «подписаться на месяц и отменить». Расхождение между справкой и витриной; что из этого актуально, **не удалось подтвердить**.

Хранение в собственной библиотеке Soundiiz (Soundiiz как приёмник переноса) — 20 000 плейлистов, 20 000 треков в плейлисте, по 20 000 избранных треков/альбомов/артистов, **одинаково на всех тарифах** ([What Are the Soundiiz Library Storage Limits?](https://support.soundiiz.com/hc/en-us/articles/6469679029650-What-Are-the-Soundiiz-Library-Storage-Limits)).

API: «Soundiiz provides **no third-party API, SDK, or white-label credential for transfers across users**». Есть только ключ на свой аккаунт (Creator) и публичный Playlist Import endpoint на 1–200 треков, который возвращает временную ссылку на страницу Soundiiz — «The endpoint does not silently create a playlist in someone's music account from your backend» ([Soundiiz API Access](https://support.soundiiz.com/hc/en-us/articles/37958897763730-Soundiiz-API-Access-Creator-API-Key-and-Public-Playlist-Import)).

### Что это говорит про их себестоимость

Платный барьер стоит не там, где можно было бы ожидать:

- **Переносить плейлисты можно бесконечно и бесплатно.** Один перенос сам по себе дёшев.
- **Платно то, что делается пачками:** батчи, избранное целиком, «Run now», больше одного слота синхронизации.
- **Matching rules бесплатны на всех тарифах.** Каждое правило — дармовая разметка, которая улучшает алгоритм и снижает нагрузку на поддержку. Логично не брать за это денег.
- **Лимит 200 треков на перенос** — защита от «залил библиотеку на 20 000 треков бесплатно», то есть от пиковых всплесков запросов к чужим API.

Дорогая часть у них — **количество исходящих вызовов к API музыкальных сервисов в единицу времени**. Это подтверждается прямым текстом в трёх местах: распределение времени запуска синхронизаций по свободным слотам, ограничение «Run now» («due to the APIs Quota/Rate limit of requests per second», не более трёх одновременных), и «Soundiiz respects these limits to protect your account» в статье про длительность переноса.

---

## 5. Устройство подключения платформ

### Общая модель

> «When OAuth is available, the sign-in and permission page is hosted by Spotify, Apple, Google, or the other provider—not by Soundiiz. <…> **A few services do not offer an OAuth flow and require another connection method.** Those connection details are sent over encrypted HTTPS.»
> — [Is Soundiiz Safe and Legit](https://support.soundiiz.com/hc/en-us/articles/360009868074-Is-Soundiiz-Safe-and-Legit-Security-and-Privacy-Explained)

Список особых случаев есть: «**Fifteen services** ask for something other than a plain sign-in, an authorization code, the address of your own server, or a subscription of their own». Перечислены: **Yandex Music** (первой в списке), Musi, Apple Music, Plex, Jellyfin, Emby, Subsonic/Navidrome, YouTube Music, Spotify, Qobuz, Amazon Music, Deezer, QQ Music, NetEase Cloud Music, Kugou Music ([How to connect your music accounts](https://support.soundiiz.com/hc/en-us/articles/360024694393-How-to-connect-your-music-accounts-to-Soundiiz), ред. **15.09.2026**).

Критерий, по которому платформа вообще появляется в Soundiiz ([Why isn't my music service available on Soundiiz?](https://support.soundiiz.com/hc/en-us/articles/360024694673-Why-isn-t-my-music-service-available-on-Soundiiz)): «It does not provide an API suitable for playlist or library transfers», «Its API does not expose the music data or actions Soundiiz needs», «The platform has not granted the required access to Soundiiz», «A former integration can no longer be maintained reliably». И честное: «Requests help us measure demand, but **they do not guarantee that a reliable integration is technically possible**».

### Яндекс.Музыка: что написано сейчас

Статья [«Can't connect Yandex Music to Soundiiz»](https://support.soundiiz.com/hc/en-us/articles/360021057920-Can-t-connect-Yandex-Music-to-Soundiiz) (создана 14.04.2021, отредактирована 23.08.2026, опубликована 27.08.2026). Подзаголовок буквально: **«A short code replaced the password form»**.

> «Connecting Yandex Music no longer asks you for a login and a password. Soundiiz shows you a short code, you confirm it on Yandex, and the connection completes on its own.»

Механика по шагам: Soundiiz показывает код → пользователь жмёт «Open Yandex», логинится у Яндекса и подтверждает код → вкладка Soundiiz сама замечает подтверждение. Это классический **OAuth 2.0 Device Authorization Grant**.

Технические детали, которые они выдают:

- **Код живёт около 5 минут**: «The code has expired, they last about five minutes».
- Неистёкший код переиспользуется: «A code that has not expired yet stays valid, so coming back to the page hands you the same one rather than a new one».
- Между попытками рекомендуют полминуты; есть отдельное состояние «Authorization is temporarily unavailable, no code was handed out».
- Вкладку Soundiiz закрывать нельзя — polling идёт с неё («Still waiting after you confirmed, the Soundiiz tab was closed too early»).
- 2FA проходит прозрачно: «Two-factor accounts go through the same way, since Yandex handles that step itself».
- Привязка к Google/VK больше не мешает: «It does not. You sign in to Yandex the way you normally do, whatever that way is».
- Токен долгоживущий: «Do you have to do this again later? Only if the connection is dropped, which happens when you disconnect Yandex Music from Soundiiz, **or when Yandex withdraws the permission**. Everyday transfers do not ask for a new code.»

**Прямое признание смены механизма:**

> «**Older advice about this no longer applies.** Guides that tell you to create a Yandex password, to paste a one-time code in a password box, or to turn two-factor authentication off and on again are describing a form that no longer exists. The code is the only way in now.»

И добивка про старую ошибку: «I keep getting Invalid credentials. Is that still a thing? — **Not for Yandex. That message came from the old password form and disappeared with it.**»

### Это действительно официальный device flow Яндекса

Совпадение с документацией Яндекса точное. [«Ввод кода на странице авторизации Яндекс OAuth»](https://yandex.ru/dev/id/doc/ru/codes/screen-code-oauth) описывает: `POST https://oauth.yandex.ru/device/code` → ответ с `device_code`, `user_code`, `verification_url`, `interval` и **`expires_in` = 300 секунд**; пользователь вводит `user_code` на `https://oauth.yandex.ru/device`; обмен через `POST /token` с `grant_type=device_code`.

Сходится всё: «коды живут около пяти минут» = `expires_in: 300`; приложение показывает код и само опрашивает сервер; формулировки ошибок в справке Soundiiz («The code has expired», «The authorization could not be completed», «Authorization is temporarily unavailable» + совет выждать полминуты) ложатся на стандартные `expired_token` / `access_denied` / `slow_down`.

Важно не спутать с соседним сценарием: [«Получение кода подтверждения от пользователя»](https://yandex.ru/dev/id/doc/ru/codes/screen-code) — это не RFC 8628, там `grant_type=authorization_code`, код живёт 10 минут и направление обратное (пользователь копирует код у Яндекса и вставляет в приложение).

**Операционное ограничение, о котором надо знать заранее:** в той же документации — **не более 30 привязанных к устройствам токенов на одного пользователя**. Для нас это потолок, о который можно упереться при перевыпусках токена.

### Когда произошёл переход

Точную дату установить **не удалось** (Wayback недоступен), но есть жёсткая верхняя граница. К статье приложен скриншот экрана подключения `yandex-auth-screen-v2.png`, и его метаданные в [Zendesk API](https://support.soundiiz.com/api/v2/help_center/en-us/articles/360021057920/attachments.json) дают `created_at: 2026-08-15T11:54:50Z`, что подтверждается HTTP-заголовком `Last-Modified` самого файла. На скриншоте — «Connect with a Yandex authorization code», восьмисимвольный код, кнопки Copy code и Open Yandex и статус «Waiting for authorization… This page will stop automatically when the code expires».

**Итого: механизм с кодом работал не позднее 15.08.2026**, документация переписана 23.08.2026. Более ранняя граница не установлена. Суффикс `-v2` в имени файла намекает на существование предыдущей версии скриншота, но что на ней было — не проверить.

Анонса смены нигде нет: в [чейнджлоге Soundiiz](https://soundiiz.com/blog/changelog/) за 2023–2026 Яндекс не упоминается вообще.

### Что было до этого — и почему это меняет картину

Поисковый индекс до сих пор хранит доrewrite-версию той же статьи под старым слагом ([старый заголовок](https://support.soundiiz.com/hc/en-us/articles/360021057920-Invalid-credentials-Yandex-Music-Can-t-sign-in-to-Yandex-Music-to-Soundiiz) — «Invalid credentials Yandex Music/Can't sign in to Yandex Music to Soundiiz»). Фрагменты старого текста (*среднее доверие: это поисковый индекс, а не живая страница, но текст авторства Soundiiz*):

- «Since Yandex is not providing an official Yandex API for "music", Soundiiz has to deal with a workaround, **which doesn't work for all users**.»
- «use the word **"token"** as the value for the **username** field ... and use your copied **access token** as a value for the **password** field»
- «some Yandex Music accounts can't be logged to Soundiiz right now; the issue is still being investigated».

Второй пункт — самый интересный. Он означает, что **старый механизм тоже был токеном**: пользователю предлагали где-то раздобыть OAuth-токен и вставить его в поле пароля. То есть по существу **ничего не изменилось — изменился только способ добычи токена**: вместо «достань токен сам и вставь в форму» стало «мы проведём тебя по device flow». Архитектурно Soundiiz как ходил в неофициальный API Яндекс.Музыки с токеном чужого приложения, так и ходит.

Почему сменили — нигде не объяснено, но правдоподобная причина читается из старого же текста: форма с логином и паролем «doesn't work for all users», ломалась на 2FA и на аккаунтах, привязанных к Google/VK. Device flow снимает все три проблемы разом. *Это вывод, а не документированный факт.*

Версия о приостановке поддержки Яндекса в 2022 году из-за санкций **не подтверждается**: статья про лимит в 800 плейлистов создана 09.09.2022, то есть осенью 2022 интеграция работала и её активно документировали.

### Есть ли у Яндекс.Музыки официальный API — что говорит Soundiiz

**В актуальной версии справки — ничего.** Формулировка «Since Yandex is not providing an official Yandex API for "music", Soundiiz has to deal with a workaround, which doesn't work for all users», процитированная в нашем документе [`yandex-music-access.md`](./yandex-music-access.md), **из текущей редакции статьи исчезла** при рерайте 23.08.2026.

Но позиция никуда не делась — она нашлась в двух других местах:

1. В поисковом индексе сохранилась доrewrite-версия статьи с этой самой фразой (см. выше, *среднее доверие*).
2. **В публичном ответе компании на отзыв от 07.04.2026** — уже после перехода на код: «Yandex Music does not provide an official public API to access user data» (полная цитата и разбор — в разделе 6). Это **высокое доверие**: заявление самой компании, датированное 2026 годом.

То есть тезис «официального API у Яндекс.Музыки нет» подтверждён Soundiiz дважды, в разных формах и в разные годы. Из справки его убрали при переписывании, а не потому, что он перестал быть верным.

Косвенные подтверждения, что официального доступа у них нет и сейчас:

- **Яндекс.Музыки нет среди партнёров.** На [странице партнёров](https://soundiiz.com/partners) значатся TIDAL, Qobuz, YouTube Music, Amazon Music, Audiomack, Beatport, YouSee Musik, Telmore Musik (стриминги) и Groover, Musicto, SubmitHub, Roon, Audirvāna (комьюнити). Яндекса нет. Критерий отбора партнёров они описывают так: «high matching accuracy on their catalog, fast adaptation when their API evolves, and dedicated support for their users».
- Яндекс.Музыка стоит **первой** в списке пятнадцати сервисов, подключающихся не обычным способом.

Под каким приложением Soundiiz регистрируется у Яндекса — **в их собственных материалах не написано нигде**. Это уже выяснено в нашем смежном исследовании прямым наблюдением экрана согласия: Soundiiz ходит под `client_id` официального Android-приложения Яндекс.Музыки, собственной регистрации у него нет (см. [`yandex-music-access.md`](./yandex-music-access.md), раздел «Прямая проверка: экран согласия Яндекса»).

Побочный результат этого исследования: **открытый вопрос №5 документа `yandex-music-access.md` закрыт** — точные формулировки справки Soundiiz получены полностью, через Zendesk Help Center API в обход 403.

### Spotify: токен теперь протухает за 6 месяцев

Отдельное и очень важное для нас открытие.

> «Spotify access granted to apps such as Soundiiz **may now expire after 6 months**. When this happens, Soundiiz can no longer access your Spotify account until you reconnect it. <…> Existing apps have been affected since **July 20, 2026**.»
> — [Why do I need to reconnect Spotify to Soundiiz?](https://support.soundiiz.com/hc/en-us/articles/36511176313234-Why-do-I-need-to-reconnect-Spotify-to-Soundiiz) (создана 18.06.2026)

Подтверждено первоисточником — блогом Spotify для разработчиков [«Introducing refresh token expiration»](https://developer.spotify.com/blog/2026-06-18-refresh-token-expiration): refresh-токены протухают через 6 месяцев после авторизации, отсчёт идёт **от момента первичной авторизации и не продлевается обновлением access-токена**; истёкший токен даёт `400 invalid_grant`, и приложение обязано провести пользователя через authorization code flow заново. Новые приложения — сразу, существующие — с 20.07.2026.

Последствие, которое Soundiiz фиксирует сам: «If a scheduled sync using Spotify can no longer run» — протухший токен **гасит все синхронизации пользователя**, завязанные на Spotify.

Прочие ограничения Spotify, с которыми они живут:

- **Плейлисты, принадлежащие Spotify, переносить нельзя вообще.** Discover Weekly, Release Radar, Daily Mix, On Repeat, Daylist, Wrapped/Your Top Songs — все. «Spotify's Developer Policy permits third-party services to transfer a user's personal data or the metadata of that user's playlists. Playlists owned by Spotify fall outside that permission. **Soundiiz must follow this policy so Spotify can remain available on Soundiiz.**» ([Why can't I transfer playlists made by Spotify?](https://support.soundiiz.com/hc/en-us/articles/38095625987730-Why-can-t-I-transfer-playlists-made-by-Spotify), создана 15.08.2026)
- Read-only подключение невозможно: «Spotify authorization is requested as a group of permissions needed by Soundiiz features» ([Sign in with Spotify](https://support.soundiiz.com/hc/en-us/articles/4407694110994-Sign-in-with-Spotify-Why-Soundiiz-Requests-Permissions)).
- Плейлисты Spotify не разбиваются на части автоматически при превышении 10 000 треков — «Soundiiz does not create playlist parts automatically for that destination».

---

## 6. Что известно про их проблемы

### Что видно по самой справке (первоисточник)

Справка Soundiiz — это сама по себе карта граблей. Из 172 статей **58 (34%) посвящены тому, что что-то не работает, не находится или пропало.** Распределение показательно.

**Проблема №1 — не техническая, а «где моя музыка».** Целое семейство из 18 статей вида «Can't see my transferred music on <сервис>» плюс зонтичная [«Transfer done but I can't see my music»](https://support.soundiiz.com/hc/en-us/articles/32568290900754-Transfer-done-but-I-can-t-see-my-music). Ключевая фраза:

> «**Liked songs are what people lose track of most often**, because every service files them somewhere else and none of them makes a playlist out of them.»

Их решение — таблица «где искать лайки» по каждому сервису и чеклист из четырёх шагов: открыть веб-плеер (это «делит проблему пополам»), проверить, что подключён тот же аккаунт (через создание тестового плейлиста), сбросить кеш приложения, подождать до 24 часов на синхронизацию между устройствами.

**Проблема №2 — обрыв браузерной сессии и дубликаты.** [Error 199](https://support.soundiiz.com/hc/en-us/articles/360015631819-Soundiiz-Error-199-What-It-Means-and-What-to-Check-First):

> «Losing the page does not stop the work. Once a transfer has started, it keeps going on our side <…> **This is the part worth reading twice: starting again straight away is what creates duplicates.** People who relaunch immediately often end up with the same playlist twice, or with two half-filled copies sitting next to each other on the destination service.»

То же с батчами, зависающими на 93–95% ([Why Is My Batch Transfer Stuck at 93% or 95%?](https://support.soundiiz.com/hc/en-us/articles/14755891905554-Why-Is-My-Batch-Transfer-Stuck-at-93-or-95)): «Soundiiz keeps the batch marked as In progress until all destination-side work has finished».

**Проблема №3 — упор в общий лимит запросов к сервису-приёмнику.** Это самое важное для нас. [Error 105](https://support.soundiiz.com/hc/en-us/articles/360015486119-Soundiiz-Error-105-What-It-Means-and-When-to-Retry):

> «Soundiiz is temporarily unable to start a batch transfer to the music service you selected as the destination. This happens when **the available request capacity for that destination is already being used by other transfers.** <…> When demand to the same destination reaches the available capacity, Soundiiz shows error 105 instead of starting a transfer that cannot proceed reliably.»

То есть квота к сервису-приёмнику у них **общая на всех пользователей**, и при её исчерпании они отказываются стартовать новую операцию, а не деградируют. «There is no fixed waiting time.»

**Проблема №4 — их трафик выглядит как бот.** В статье про self-hosted серверы ([Allowlisting Soundiiz IP addresses](https://support.soundiiz.com/hc/en-us/articles/36029848877586-Allowlisting-Soundiiz-IP-addresses-when-using-Cloudflare-or-other-protection-services)) они прямо признают: «Soundiiz may send **multiple requests per second** to your server», и защитные системы «may interpret this activity as suspicious traffic», потому что «The request pattern looks automated».

**Где на самом деле болит бизнес.** В статье о поддержке — цифра, которую редко публикуют:

> «**Half of the messages we receive are about a payment or a subscription**, and most of them already have an answer here.»
> — [Contact Soundiiz Support](https://support.soundiiz.com/hc/en-us/articles/360009669274-Contact-Soundiiz-Support-How-to-Reach-Us-and-When-We-Reply)

Это сильный сигнал: у зрелого сервиса переноса музыки **половина поддержки — это биллинг, а не матчинг.** Косвенно подтверждается числом статей про оплату, возвраты, 3D Secure, «списали, а аккаунт бесплатный», Apple Pay/Google Pay, инвойсы.

Связанное с Яндексом в справке — только две статьи: про подключение по коду и про лимит в 800 плейлистов. **Статей вида «Яндекс отваливается», «Яндекс блокирует», «треки пропали на Яндексе» в справке нет.**

### Ещё одно признание из справки: бэкапов у них нет вообще

Отдельная статья, и формулировки в ней предельно прямые ([Can Soundiiz Recover Deleted or Overwritten Playlists and Favorites?](https://support.soundiiz.com/hc/en-us/articles/360009511174-Can-Soundiiz-Recover-Deleted-or-Overwritten-Playlists-and-Favorites)):

> «Soundiiz **does not create a backup snapshot** before deleting a playlist or favorite, replacing playlist contents, or applying a Sync update. **Transfer and Sync result histories are reports; they are not copies** from which a playlist can be rebuilt.»
> «Can Support restore a playlist deleted through Soundiiz? — **Not from Soundiiz data.**»
> «What if a Sync ran in the wrong direction? — **Disable the Sync immediately.**»

Сложите это с режимом Replace, который удаляет треки на приёмнике, и со сроком жизни истории в 5 прогонов — получится **архитектурный риск потери данных**, а не отдельные жалобы. Наше решение не зеркалить удаления снимает его почти целиком.

### Оценки пользователей: разрыв между площадками

| Площадка | Оценка | Объём |
|---|---|---|
| [Trustpilot](https://www.trustpilot.com/review/soundiiz.com) | **4.4 / 5** (78% пятёрок, 6% единиц) | ~969 отзывов |
| [Google Play](https://play.google.com/store/apps/details?id=fr.brickoft.soundiiz) | **3.0 / 5** | **2 430 отзывов**, 500K+ загрузок |
| [App Store (US)](https://apps.apple.com/us/app/soundiiz/id1508508265) | 4.45 / 5 | 38 оценок (статистически незначимо) |

*Все три — низкое доверие как источник оценок качества.* Но сам разрыв — 3.0 в Google Play при вдвое большем числе отзывов против 4.4 на Trustpilot — это сигнал, и он указывает не на матчинг, а на мобильный биллинг (см. ниже).

### На что жалуются: биллинг, а не матчинг

Это совпадает с их собственным признанием («Half of the messages we receive are about a payment or a subscription»). Корень проблемы виден из ответа самой компании пользователю в Google Play:

> «**We don't use Google Play subscription feature; you have to go on Soundiiz directly at soundiiz.com**»
> — ответ Soundiiz на отзыв Jessica Allier-Lopez, 26.12.2025 ([Google Play](https://play.google.com/store/apps/details?id=fr.brickoft.soundiiz))

То есть подписка оформляется мимо магазина, и отменить её штатными средствами Android/iOS нельзя. Отсюда повторяющийся сценарий «cancelation loop»: в приложении кнопка отмены отправляет на сайт, сайт открывает приложение. Жалобы в этой формулировке встречаются и в 2024, и в 2026 — проблема структурная. *Все отзывы — низкое доверие.*

Претензии к матчингу тоже есть, и они содержательные:

- Hacker News, 12.11.2024: «It failed to find about a hundred tracks from the library of couple of thousand tracks, and they weren't some niche, rare things, too. I had to manually search for them, using the same titles, and found most of them» ([news.ycombinator.com](https://news.ycombinator.com/item?id=42113311)) — *низкое доверие, но техническая аудитория*.
- Повторяющийся мотив в отзывах: расхождение изданий («Deluxe Edition» в одном каталоге не опознан в другом).
- Претензия про **тихую подмену версии** подтверждается с двух сторон: обзор конкурента PlaylistGo (~7.5% треков, «version mismatches happen quietly without any notice», [playlistgo.io](https://www.playlistgo.io/reviews/soundiiz-review/), *конфликт интересов — продвигает свой продукт*) и, независимо, их собственная справка, где у неверно сматченного трека **нет кнопки Fix**.

### Дыра в защите от дурака: самодельная двусторонняя синхронизация

Самый поучительный случай. Пользователь пожаловался, что синхронизация «destroyed my playlists <…> messed up my entire song order and even added random songs». Ответ Soundiiz (06.10.2025):

> «you have created syncs from A to B and B to A; **which is not a native Soundiiz feature, as that could indeed mess up your playlists.**»
> — ([Trustpilot](https://www.trustpilot.com/reviews/68e29567dd26a480a4962782)), *низкое доверие к отзыву, но ответ — от самой компании*

Двусторонней синхронизации у них нет как фичи — но **система позволяет собрать её из двух односторонних и не предупреждает об этом**. Компания признаёт, что такая конфигурация ломает плейлисты, и всё равно её не блокирует. Для нас это готовый пункт в чеклист валидации.

### Яндекс.Музыка: официальное подтверждение обходного пути

Формулировка про отсутствие API, исчезнувшая из справки, **нашлась в публичном ответе Soundiiz на отзыв** (07.04.2026):

> «**Yandex Music does not provide an official public API to access user data.** <…> **the login request is routed through our servers in the United States. This is why Yandex flagged the access as coming from a US-based IP address.**»
> — ответ Soundiiz на отзыв от 06.04.2026, 1★ ([Trustpilot](https://www.trustpilot.com/reviews/69d3d0638433a9642b7d0a1e)); цитата перепроверена независимо 15.09.2026

Это ценно вдвойне. Во-первых, позиция «официального API нет» подтверждена компанией и в 2026 году, уже после перехода на код. Во-вторых, названо следствие, о котором мы обязаны подумать заранее: **вход в аккаунт Яндекса происходит с серверов в США**, и Яндекс присылает пользователю письмо о подозрительном входе (в исходном отзыве — «из Северной Каролины, Windows 10»). Это не взлом и не бан, но выглядит для пользователя как компрометация аккаунта.

Подтверждённых случаев блокировки аккаунта Яндекса **именно из-за Soundiiz не найдено**. Худшее подтверждённое последствие — письмо о подозрительном входе, и найден **один** такой отзыв, а не серия.

### Зато найден случай блокировки за самописный синхронизатор

Прямо наш сценарий, и он тревожный. Обращение от 21.01.2026 ([vc.ru / Приёмная](https://vc.ru/claim/2699962-problemy-s-dostupom-k-yandeks-muzyke)), *низкое доверие как форумный пост, но с номерами тикетов и воспроизводимой диагностикой*:

> «С ноября у меня полностью **заблокирован** доступ к Яндекс.Музыке на уровне аккаунта. Не отдельный девайс, не браузер, не приложение — аккаунт целиком.»
> «я написал небольшой сервис, который синхронизирует мои плейлисты и треки <…> Сервис какое-то время нормально работал, после чего **доступ к Яндекс.Музыке для моего аккаунта внезапно пропал полностью**.»

Ответ API: `403 Forbidden: {"name":"API access restricted"}`. Блокировка воспроизводится в вебе, на iOS, Android и колонках с Алисой; смена токенов не помогает; два тикета висят больше трёх месяцев. Пользователь при этом платит за Plus.

**Важная поправка:** автор называет свой API «официальным», но ссылается на документацию неофициальной библиотеки `MarshalX/yandex-music-api` — то есть это ровно тот класс доступа, который планируем использовать мы. Один задокументированный случай — не статистика, но это **единственный найденный пример того, чем заканчивается наш сценарий**, и заканчивается он плохо.

Смежно: библиотека `MarshalX/yandex-music-api` штатно обрабатывает капчу (исключения `CaptchaRequired`, `CaptchaWrong`, `CaptchaResponse`) — значит, капча при автоматизации считается ожидаемым сценарием.

### Кириллица ломает матчинг

Разбор переноса 7 000 треков Яндекс → Spotify, опубликованный 14.09.2026 ([habr.com](https://habr.com/ru/articles/1082228/)), *среднее доверие — авторский опыт с проверяемой аргументацией*:

> «`search("Земфира Искала")` возвращает десять кандидатов, и первый — не обязательно [нужный]»
> «Артисты матчатся по первому результату — там кроме имени сигналов нет, **и транслитерация делает точное сравнение бесполезным**.»

Это согласуется с наблюдением из обзора PlaylistGo, что хуже всего матчатся «non-English titles and niche releases». **Для нас это главный технический риск**, и он не виден на англоязычных материалах Soundiiz.

*Оговорка: та же статья описывает подключение Soundiiz к Яндексу через логин и пароль — то есть автор опирался на устаревшую версию справки. На 15.09.2026 это уже неверно (см. раздел 5).*

### Асимметрия: в Яндекс есть штатный импорт

У Яндекс.Музыки собственный импорт из других сервисов — [music.yandex.ru/newimport](https://music.yandex.ru/newimport), [документация](https://yandex.ru/support/music/ru/collection/transfer). То есть на **входящем** направлении (а это наше направление) у нас конкурент — сам Яндекс, причём с официальным доступом к собственному каталогу. Наружу из Яндекса выносить больно, внутрь — штатно. Это стоит проверить отдельно и всерьёз: чем именно мы лучше встроенного импорта.

### Про закрытость Яндекса — неразрешённое противоречие

Русскоязычный блог-пост от 06.01.2026 (*низкое доверие*) утверждает, что после редизайна Яндекс.Музыки сервисы переноса «больше не принимают прямые ссылки на плейлисты Яндекса», а браузерные расширения сломались; причина — SPA с виртуальным скроллом, в DOM одновременно 20–30 треков ([vc.ru](https://vc.ru/id152544/2679540-eksport-playlista-iz-yandeks-muzyki)). Это касается сценария «вставить публичную ссылку», а не подключённого аккаунта; на [странице статуса Soundiiz](https://soundiiz.com/platform-status) Яндекс.Музыка на 15.09.2026 значится Operational. Противоречие **не удалось разрешить**.

### Чего проверить не удалось

**Reddit целиком недоступен** — reddit.com, old.reddit.com и Reddit JSON API отдают 403. Сабреддиты r/Soundiiz, r/spotify, r/AppleMusic, r/tidal, r/yandex **не проверены**. Это существенный пробел: именно там обычно живут содержательные сравнения. Также не удалось: жалобы в X/Twitter (поиск по упоминаниям недоступен), otzovik.com и irecommend.ru (отзывов о Soundiiz не найдено — возможно, их просто нет), российские Telegram-каналы, тред 4PDA про Яндекс.Музыку.

---

## Стоит перенять

**1. Matching rules как самостоятельная сущность, а не как «исправить и забыть».**
Пользователь один раз привязывает трек A на сервисе X к треку B на сервисе Y — и правило применяется ко всем будущим переносам и синхронизациям. Почему разумно: это единственный способ закрыть «хвост» каталога, который алгоритм не возьмёт никогда. Забрать целиком стоит и детали: правило **двунаправленное**, привязано к **региону каталога**, правило на альбом **каскадом порождает** правила на треки при совпадении их числа, и есть **отрицательное правило** («этого трека на том сервисе нет») — оно гасит попытки подставить «похожее». Плюс требование идентификатора с обеих сторон, иначе правило не сохраняется.

**2. Сделать matching rules бесплатными.**
У Soundiiz они доступны на всех тарифах, включая free. Это не щедрость, а расчёт: каждое правило — это бесплатная разметка, которая улучшает алгоритм для всех и одновременно снимает нагрузку с поддержки. Ровно та функция, которую нельзя прятать за платным тарифом.

**3. Явный выбор «Add» против «Replace» с человеческими названиями.**
Мы уже решили, что зеркалим только добавления. Но стоит перенять именно то, что у них это **названный, видимый пользователю режим**, а не молчаливое поведение. Пользователь должен понимать контракт: «удалил в Spotify — в Яндексе останется». Плюс их защита от вырожденного случая — отдельная обработка ситуации «источник внезапно опустел».

**4. Дифференциальный прогон по сохранённому состоянию.**
«A Sync compares both playlists with the state they had at the previous run <…> there is nothing to do and the run ends without touching anything.» Мы обязаны хранить снапшот обеих сторон и при отсутствии изменений **не делать ни одного запроса**. При отсутствии официального API у Яндекса каждый сэкономленный запрос — это снижение риска, а не просто экономия.

**5. Время запуска назначает сервер, а не пользователь.**
Их формулировка — готовое объяснение для нашего FAQ: «Soundiiz therefore places each execution in an available time slot instead of letting every account choose the same busy hour». Пользователь выбирает только частоту и дату старта. Это прямо защищает общий бюджет запросов. Туда же — честное «Do not use a Sync as a deadline-sensitive scheduler».

**6. Отказ стартовать, когда общий лимит к приёмнику исчерпан (их Error 105).**
Они не деградируют и не ставят в бесконечную очередь — они показывают внятную ошибку «приёмник сейчас занят, ваши данные не затронуты» и предлагают повторить позже. Для нас это критично: квота к Яндексу будет **общей на всех пользователей**, потому что client_id один. Модель «глобальный семафор на сервис-приёмник + понятный отказ» — это то, что нужно закладывать в архитектуру с первого дня, а не прикручивать после первого бана.

**7. Синхронизация при потере токена выключается, а не падает молча.**
Три причины остановки названы явно, пользователю уходит письмо, состояние сохраняется, и после переподключения прогон **продолжается с последнего успешного, а не начинается заново**. С учётом того, что Spotify теперь протухает за 6 месяцев принудительно (см. ниже), это не опция, а обязательная часть проекта.

**8. Заложить в план, что Spotify-токен умрёт через 6 месяцев.**
Это не гипотеза, а действующее правило с 20.07.2026 ([блог Spotify](https://developer.spotify.com/blog/2026-06-18-refresh-token-expiration)). Нужны: отслеживание даты первичной авторизации, письмо заранее, корректная обработка `400 invalid_grant`, и понимание, что у пользователя **синхронизация встанет минимум раз в полгода**. Для продукта, который продаётся как «настроил и забыл», это определяющее ограничение.

**9. Отчёт о переносе как полноценный артефакт.**
Score в процентах, отдельный экран скипнутых с поиском по приёмнику прямо в нём, **возможность вставить ссылку на трек вручную** («the surest way when several versions exist»), экспорт ненайденного в CSV. И — явно объявленный срок жизни отчёта, чтобы человек знал, что надо успеть забрать.

**10. ISRC — в модель данных, но не как ключ.**
Их расстановка приоритетов правильная: матчим по названию/артисту/альбому/длительности, ISRC используем «когда доступен», и обязательно **протаскиваем его через экспорт и импорт** (`title,artist,album,isrc,...`), а также принимаем как способ ручной привязки. Для Яндекса, где ISRC скорее всего не отдаётся, это означает: код не должен предполагать его наличие ни в одной ветке.

**11. Честный язык про пределы матчинга.**
«No service can guarantee perfect matching because platforms have different catalogs and metadata» и «Would a paid plan find more tracks? No» — это снимает основную массу претензий заранее. Туда же их совет про транзиентные сбои: перезапустить стоит **один раз**, и если score не изменился — треков действительно нет в каталоге.

**12. Предупреждение о дубликатах при повторном запуске.**
Их Error 199 — про то, как пользователи сами себе делают по два полупустых плейлиста. Вывод для нас: операция должна быть **идемпотентной и не привязанной к вкладке браузера** с самого начала (очередь задач + уведомление), а в UI должен быть очевидный путь «посмотреть, что уже выполняется», а не кнопка «повторить».

**13. Карта «где искать перенесённое» по каждому типу контента.**
Их статья №1 по объёму семейства — «музыка перенеслась, но я её не вижу», и главные потеряшки — именно лайки. Для нас, где лайки в приоритете, стоит заранее написать «после синхронизации ищите их в Яндекс.Музыке вот здесь» и показывать это прямо в результате.

**14. Идея нейтрального хаба.**
Soundiiz можно выбрать источником и приёмником переноса — у него есть своя библиотека метаданных (20 000 плейлистов / 20 000 треков). Это даёт бэкап, промежуточное состояние и отвязку от доступности обоих сервисов одновременно. Для нашей односторонней задачи это не обязательно, но как внутренняя каноническая модель библиотеки (а не как пользовательская фича) — полезная форма.

---

### Перенять «от противного» — то, чего им не хватает

Следующие четыре пункта — не копирование, а исправление их ошибок. Каждый подтверждён их собственными словами.

**15. Снапшот перед любой записью в приёмник.**
Их позиция: «Soundiiz does not create a backup snapshot before deleting a playlist or favorite, replacing playlist contents, or applying a Sync update». В связке с режимом Replace и историей на 5 прогонов это порождает их худший класс жалоб — «сервис разрушил мои плейлисты», восстановить нечем. Мы удаления не зеркалим, поэтому риск у нас мал изначально; но сохранять состояние приёмника до записи дёшево, а стоимость его отсутствия у них видна невооружённым глазом.

**16. Запрещать пользователю собирать двустороннюю синхронизацию из двух односторонних.**
Компания сама признала, что связка A→B и B→A «could indeed mess up your playlists», — и всё равно её не блокирует. Это готовая проверка на этапе создания синхронизации: если обратное направление между теми же коллекциями уже существует, отказать с внятным объяснением.

**17. Отмена подписки должна быть тривиальной, а оплата — через магазин.**
Половина их поддержки — про деньги, оценка в Google Play 3.0 против 4.4 на Trustpilot, и корень назван самой компанией: «We don't use Google Play subscription feature; you have to go on Soundiiz directly». Если у нас будет платный тариф, платить и отменять надо там, где пользователь ожидает. Это не продуктовая мелочь: у них это крупнейший источник негатива, крупнее матчинга.

**18. Продумать географию исходящего трафика к Яндексу.**
Soundiiz ходит в Яндекс с серверов в США, и Яндекс шлёт пользователю письмо о подозрительном входе. Для российского пользователя это выглядит как взлом аккаунта, и первая реакция — сменить пароль, то есть оборвать нашу интеграцию. Как минимум об этом надо предупредить в интерфейсе **до** подключения; как максимум — размещать исходящие запросы ближе к пользователю.

---

## Тупик или не для нас

**1. Двусторонняя синхронизация.**
Они её сознательно не делают и прямо пишут почему: «Soundiiz does not merge changes made independently on both sides». Разрешение конфликтов двух независимо изменённых коллекций — это отдельный продукт со своей моделью данных. Мы уже выбрали одностороннюю модель; подтверждение от игрока с 13-летней историей закрывает вопрос.

**2. Режим Replace и вообще зеркалирование удалений.**
Он у них есть, но обвешан предупреждениями («Replace changes the destination playlist. Check the selected source, destination and method before saving»), требует отдельной защиты от пустого источника и порождает самый страшный класс жалоб — «сервис стёр мою музыку». Наше решение не зеркалить удаления убирает целый класс рисков и поддержки. Не возвращаться к этому.

**3. Широта в 48 платформ.**
Это их ров и одновременно их основная статья расходов: 15 сервисов подключаются нестандартно, интеграции ломаются («A former integration can no longer be maintained reliably»), и треть справки — про поломки в конкретных сервисах. У нас одна пара. Любое расширение списка платформ до того, как эта пара заработает надёжно, — прямой путь в их болото.

**4. Соседние продукты: Smartlinks, AI-генератор плейлистов, скробблинг, инструменты работы с плейлистами.**
Перемешать, отсортировать, убрать дубли, склеить, разрезать, сгенерировать обложку, построить Smartlink с аналитикой — всё это у них есть и всё это к синхронизации отношения не имеет. Это монетизация накопленной аудитории, а не решение задачи переноса. Нам туда рано и, скорее всего, не надо вообще.

**5. Подкасты.**
Не поддерживаются у них по фундаментальной причине: подкаст обычно существует на одной платформе, и матчить нечего. У нас та же ситуация. Не браться.

**6. История прослушиваний.**
Spotify её просто не отдаёт — «Spotify only makes a limited recently played list available to Soundiiz, not your complete listening history». Никаким трудом это не обходится. Вычёркивать из скоупа, не тратя время на исследование.

**7. Папки и иерархия плейлистов.**
API не отдают структуру папок ни на одной стороне. Их обходной путь — предложить дописать имя папки в название плейлиста. Это не фича, это извинение. Не обещать.

**8. Сохранение порядка и даты добавления лайков.**
Физически невозможно: «We can hand over your music, we cannot hand over a past date with it». Лайки прилетают блоком с сегодняшней датой. Важно: это надо **сказать пользователю заранее**, потому что для человека с библиотекой, собранной за десять лет, потеря хронологии — это ощутимая потеря, и узнать о ней после переноса хуже, чем до.

**9. Тариф Creator и торговля слотами синхронизации.**
50–2000 слотов, Smartlink-аналитика, API-ключ — это продукт для кураторов плейлистов и лейблов, то есть для другого покупателя. У нашего пользователя одна библиотека и, максимум, десяток плейлистов. Копировать эту ось тарификации бессмысленно.

**10. Публичное API для сторонних разработчиков.**
Они от него явно отказались: «Soundiiz provides no third-party API, SDK, or white-label credential for transfers across users». Логично — отдать наружу право дёргать чужие музыкальные API от своего имени значит потерять контроль над общим бюджетом запросов. При нашем неофициальном доступе к Яндексу это тем более исключено.

**11. Их структура бесплатного тарифа как образец.**
«Неограниченно переносов, до 200 треков за раз» работает у них потому, что у них официальные интеграции и партнёрские отношения с частью сервисов. У нас на стороне Яндекса — неофициальный доступ под чужим client_id и общая на всех квота. Щедрый бесплатный тариф в такой конфигурации — это способ быстро сжечь единственный канал доступа. Экономику лимитов придётся считать с нуля, а не копировать.

**12. Кнопка «выполнить сейчас» как заметная фича.**
У них она платная и ограничена тремя одновременными прогонами именно из-за рейт-лимитов. У нас риск выше: всплеск ручных запусков — это ровно тот паттерн, который выглядит как бот. Если делать, то скрытно и с жёстким троттлингом, а не как продающую функцию.

**13. Привязка длинной операции к вкладке браузера.**
Их Error 199 — это легаси-артефакт: операция идёт на сервере, но пользователь видит ошибку из-за разрыва соединения и жмёт «повторить», получая дубликаты. Целая статья справки существует только чтобы это объяснить. Не воспроизводить: с первого дня — фоновая задача, устойчивый идентификатор операции, уведомление по готовности.

**14. Подписка мимо магазинов приложений.**
См. пункт 17 предыдущего раздела — это их главный источник негатива, а не пример для подражания.

**15. Ставка на то, что мы обгоним встроенный импорт Яндекса.**
У Яндекс.Музыки есть собственный импорт из других сервисов ([music.yandex.ru/newimport](https://music.yandex.ru/newimport)), и он работает с официальным доступом к собственному каталогу. Наше направление — **внутрь** Яндекса, то есть ровно то, что Яндекс уже умеет сам. Разовый перенос как продукт для нас, скорее всего, тупик: там нас бьёт первая сторона. Единственное осмысленное отличие — то, чего у встроенного импорта нет: **продолжающаяся синхронизация**. Это не пункт «не делать», а указание, где именно должен лежать весь наш продуктовый вес.

---

## Открытые вопросы

Что осталось непроверенным:

1. **Точная дата перехода Soundiiz на device flow у Яндекса.** Установлена только верхняя граница — **не позднее 15.08.2026** (метаданные скриншота в справке). Нижнюю границу установить не удалось: Wayback Machine из этого окружения недоступен, а даты правки статей бесполезны из-за массового рерайта документации 22–23.08.2026. Причина смены нигде не объявлена; правдоподобная версия (форма с паролем ломалась на 2FA и на аккаунтах, привязанных к Google/VK) — вывод, а не факт.
2. **Под каким `client_id` Soundiiz ходит в Яндекс.** В материалах самого Soundiiz не раскрыто нигде, и экран согласия Яндекса ни в одном публичном источнике не заскриншочен. Наш смежный документ закрывает это прямым наблюдением, но независимого подтверждения именно со стороны Soundiiz нет.
3. **Используют ли они MusicBrainz/Discogs внутри матчинга.** Установлено, что это пользовательские коннекторы. Свидетельств внутреннего использования нет, но и опровержения нет — в справке эти названия не встречаются ни разу.
4. **Каков реальный порог уверенности матча** и от чего зависит выбор между «пропустить» и «подставить ближайшее». Две статьи справки описывают политику противоположно. Наружу параметр не выведен.
5. **Подтверждённая цифра точности матчинга.** «95%» из поисковых сниппетов на живых страницах не подтверждена; сами они с 01.09.2026 публично отказываются называть единую цифру. Независимый замер есть только у конкурента.
6. **Реальный объём жалоб именно по Яндекс.Музыке** — отваливается ли подключение, блокирует ли Яндекс аккаунты за автоматизацию. В справке Soundiiz таких статей нет, что само по себе слабое свидетельство (у них всего две статьи про Яндекс). Отдельный вопрос — практика санкций со стороны Яндекса — остаётся открытым и в смежном документе [`yandex-music-access.md`](./yandex-music-access.md) (п. 3 его открытых вопросов).
7. **Расхождение про разовую оплату:** справка описывает единовременный платёж за 7 дней Premium, витрина тарифов предлагает только «подписаться на месяц и отменить». Что актуально — не удалось подтвердить.
8. **Противоречие про публичные ссылки на плейлисты Яндекса.** Русскоязычный блог (январь 2026) утверждает, что сервисы переноса перестали их принимать; страница статуса Soundiiz показывает Яндекс.Музыку как Operational. Не проверено эмпирически.
9. **Как именно устроен их глобальный семафор к сервису-приёмнику** (Error 105): это лимит на одновременные операции, на запросы в секунду, или квота приложения. Наружу выдана только формулировка «available request capacity».
10. **Reddit не проверен вообще** — reddit.com и его JSON API отдавали 403 на всём протяжении исследования. r/Soundiiz, r/spotify, r/tidal, r/yandex остались вне выборки, а это основная площадка содержательных сравнений. Пробел стоит закрыть вручную из браузера.
11. **Насколько массовы блокировки Яндекса за автоматизацию.** Найден один детальный случай account-level блокировки (`403 API access restricted`) у человека, написавшего свой синхронизатор на неофициальной библиотеке, — и ноль случаев, связанных с Soundiiz. Один кейс не позволяет отличить «редкое невезение» от «вопрос времени». Это **главный нерешённый риск всего проекта**, и он смыкается с п. 3 открытых вопросов в [`yandex-music-access.md`](./yandex-music-access.md).
12. **Насколько массовы письма Яндекса о подозрительном входе** при подключении через Soundiiz. Найден ровно один отзыв; статья на Habr пересказывает его во множественном числе («есть отзывы»), что подтвердить не удалось.
13. **Чем мы лучше встроенного импорта Яндекс.Музыки.** Не исследовано: что именно умеет [music.yandex.ru/newimport](https://music.yandex.ru/newimport), из каких сервисов, какие типы контента и с каким качеством матчинга. Без этого ответа непонятна ценность разового переноса в нашем исполнении. Требует отдельного исследования — это прямой конкурент на нашем направлении.

---

*Дата исследования: 15 сентября 2026 года.*
*Справка Soundiiz выгружена целиком (172 статьи) через Zendesk Help Center API 15.09.2026; все ссылки проверены на эту дату.*
