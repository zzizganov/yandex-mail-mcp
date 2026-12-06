# Развёртывание

1. Создайте в Яндекс ID отдельный пароль приложения типа «Почта» и включите IMAP с паролями приложений в настройках почты. [Документация Яндекса](https://yandex.com/support/yandex-360/customers/mail/en/mail-clients/others)
2. Настройте OAuth-провайдер с PKCE S256, доступом для одного пользователя, scope `mail.read` и audience, совпадающей с полным HTTPS-адресом `/mcp`. Для длительного подключения проверьте выдачу refresh token.
3. Создайте каталог по соглашениям домашнего сервера. Скопируйте туда `compose.yaml` и заполните локальный `.env` по образцу. Укажите образ GHCR по digest после его проверки.
4. Сохраните пароль в файле из `MAIL_PASSWORD_FILE`. Для обычного Compose файловый secret монтируется с правами исходного файла. Закройте каталог для посторонних, установите владельца файла UID 10001 и режим 0400. Файл `.env` храните с режимом 0600.
5. После настройки проверьте Compose через `docker compose config --quiet` и запустите `docker compose up -d --wait`.
6. Настройте согласованный HTTPS-адрес или туннель. На прокси пропускайте только `/mcp` и `/.well-known/oauth-protected-resource/mcp`, сохраняйте исходный Host, ограничьте размер запросов и частоту обращений. Приложение слушает только loopback-порт хоста.
7. В ChatGPT на веб-сайте откройте Plugins → Add custom MCP server, укажите HTTPS-адрес и OAuth. На Pro доступны права чтения. Для полной поддержки записи нужен Business или Enterprise/Edu с соответствующей ролью. [Справка OpenAI](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## Автоматические выпуски и обновления

Release Please публикует версию после слияния release PR. Для этого разрешите GitHub Actions создавать pull requests в настройках репозитория. Сборка публикует кандидат в приватном GHCR, проверяет образ, формирует SBOM и provenance BuildKit. Подписанный манифест связывает digest образа, коммит и хэши артефактов. `deploy.json` загружается последним и служит признаком готовности выпуска к установке.

Создайте отдельную пару ключей для выпуска на доверенной машине. Закрытый ключ храните только в GitHub Actions Secret `RELEASE_SIGNING_KEY` и в зашифрованной резервной копии. На сервере закрепите публичный ключ в `release-public.pem`. Подпись проверяется OpenSSL по закреплённому ключу. Подпись связывает digest всего OCI index, включая ссылки на provenance и SBOM BuildKit.

```bash
umask 077
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out release-private.pem
openssl pkey -in release-private.pem -pubout -out release-public.pem
gh secret set RELEASE_SIGNING_KEY --repo zzizganov/yandex-mail-mcp < release-private.pem
```

В каталоге `/opt/homeserver/compose/yandex-mail-mcp` разместите `update`, `release-public.pem`, `.env` и файл `github-token` с доступом только на чтение выпусков. Для GHCR настройте отдельный read-only доступ для пользователя, под которым работает Docker CLI. Ограничьте владельца файлов и права доступа. Для пути к Docker daemon требуются привилегии, сопоставимые с root.

Создайте `deployment.env` для systemd. Пример:

```dotenv
MCP_SMOKE_URL=http://127.0.0.1:18783
MCP_SMOKE_HOST=mail-mcp.example.com
```

После проверки SSH и настройки DNS, TLS, OAuth и секретов установите файлы из `deploy/` и активируйте таймер:

```bash
sudo install -d -m 0700 /opt/homeserver/compose/yandex-mail-mcp/state
sudo install -m 0755 deploy/update /opt/homeserver/compose/yandex-mail-mcp/update
sudo install -m 0644 deploy/yandex-mail-mcp-update.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start yandex-mail-mcp-update.service
sudo systemctl enable --now yandex-mail-mcp-update.timer
```
