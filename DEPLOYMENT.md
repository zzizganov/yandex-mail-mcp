# Развёртывание

1. Создайте в Яндекс ID отдельный пароль приложения типа «Почта» и включите IMAP с паролями приложений в настройках почты. [Документация Яндекса](https://yandex.com/support/yandex-360/customers/mail/en/mail-clients/others)
2. Настройте OAuth-провайдер с PKCE S256, доступом для одного пользователя, scope `mail.read` и audience, совпадающей с полным HTTPS-адресом `/mcp`. Для длительного подключения проверьте выдачу refresh token.
3. Создайте каталог по соглашениям домашнего сервера. Скопируйте туда `compose.yaml` и заполните локальный `.env` по образцу. Укажите образ GHCR по digest после его проверки.
4. Сохраните пароль в файле из `MAIL_PASSWORD_FILE`. Для обычного Compose файловый secret монтируется с правами исходного файла. Закройте каталог для посторонних, установите владельца файла UID 10001 и режим 0400. Файл `.env` храните с режимом 0600.
5. После настройки проверьте Compose через `docker compose config --quiet` и запустите `docker compose up -d --wait`.
6. Настройте согласованный HTTPS-адрес или туннель. На прокси пропускайте только `/mcp` и `/.well-known/oauth-protected-resource/mcp`, сохраняйте исходный Host, ограничьте размер запросов и частоту обращений. Приложение слушает только loopback-порт хоста.
7. В ChatGPT на веб-сайте откройте Plugins → Add custom MCP server, укажите HTTPS-адрес и OAuth. На Pro доступны права чтения. Для полной поддержки записи нужен Business или Enterprise/Edu с соответствующей ролью. [Справка OpenAI](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
