# Архитектура

```mermaid
flowchart LR
  Client["ChatGPT или MCP-клиент"] -->|HTTPS| Proxy["Reverse proxy"]
  Client -->|OAuth и PKCE| IdP["Провайдер OAuth"]
  Proxy -->|Loopback| MCP["FastMCP и проверка JWT"]
  MCP -->|JWKS| IdP
  MCP -->|IMAP TLS 993| Mail["Яндекс Почта"]
```

FastMCP обрабатывает OAuth Protected Resource Metadata, запросы MCP и схемы Pydantic. Модуль почты открывает ограниченное число IMAP-соединений и читает папки в режиме EXAMINE. Ссылки включают идентификатор аккаунта, имя папки, UIDVALIDITY и UID. Поиск ограничен окном в 2 000 UID и страницей до 50 сообщений. Тело загружается только для сообщений до 2 МБ, вывод ограничен 16 000 символов. Ящик и содержимое писем локально не сохраняются.
