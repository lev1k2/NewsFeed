# Описание базы данных

В учебной версии используются четыре таблицы SQLite.

| Таблица | Назначение | Основные поля |
|---|---|---|
| users | Учетные записи | id, username, password_hash, role |
| news | Новости | id, title, summary, content, created_at |
| tags | Справочник тегов | id, name |
| news_tags | Связь новостей и тегов | news_id, tag_id |

Связь `news` и `tags` — многие-ко-многим через таблицу `news_tags`. Поле `password_hash` хранит хеш пароля, а не исходный пароль.
