# Инструкция деплоя `ton-club-bot` на сервер Москва (`systemd`)

> Без автодеплоя: команды ниже выполняются вручную после создания бота в `@BotFather` и готовности боевого адреса контракта `PROSTO` в Mainnet.

## 1. Скопировать папку `bot/` на сервер

```bash
mkdir -p /opt/ton-prosto-bot
# скопировать bot/*.py и bot/.env.example в /opt/ton-prosto-bot
```

## 2. Создать локальный `.env` (не коммитить в Git!)

```bash
cp /opt/ton-prosto-bot/.env.example /opt/ton-prosto-bot/.env
chmod 600 /opt/ton-prosto-bot/.env
nano /opt/ton-prosto-bot/.env
```

Заполнить:
- `BOT_TOKEN` — токен от `@BotFather`
- `OWNER_ID` — числовой Telegram ID Сергея (для команды `/stats`)
- `JETTON_MASTER` — боевой адрес контракта `PROSTO` (Mainnet)
- `TON_API_BASE` — `https://tonapi.io` (для Testnet: `https://testnet.tonapi.io`)
- `CLUB_CHAT_ID` — ID закрытого чата клуба (если уже создан; бот должен быть админом с правом приглашать пользователей)
- `MIN_CLUB_BALANCE` — `100`

*(Внешние запросы при необходимости идут через существующий контур Амстердам — добавить `HTTPS_PROXY` в `Environment=` или `.env`.)*

## 3. Юнит `systemd`

Файл `/etc/systemd/system/ton-prosto-bot.service`:

```ini
[Unit]
Description=PROSTO (PRST) TON Club Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/ton-prosto-bot
EnvironmentFile=/opt/ton-prosto-bot/.env
ExecStart=/usr/bin/python3 /opt/ton-prosto-bot/bot.py
Restart=always
RestartSec=5
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

## 4. Запуск и проверка

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ton-prosto-bot
sudo systemctl status ton-prosto-bot
sudo journalctl -u ton-prosto-bot -n 30 --no-pager
```
