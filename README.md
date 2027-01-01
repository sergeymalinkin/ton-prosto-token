# PROSTO (`PRST`) — клубный токен сообщества Сергея Малинкина

Экспериментальный и некоммерческий цифровой знак сообщества на блокчейне **TON** (стандарт TEP-74 Jetton + метаданные TEP-64).

> **Правовой дисклеймер:**  
> Токен является клубным и экспериментальным цифровым знаком сообщества. Не является платёжным средством, ценной бумагой или инвестиционной рекомендацией и не гарантирует финансовой доходности.

## Зафиксированные параметры (Этап 0)

| Параметр | Значение |
|---|---|
| Название | **PROSTO** |
| Тикер | **PRST** |
| Роль на старте | Клубный знак сообщества и медиа-эксперимент (без торговли и без обязательных бонусов в продуктах) |
| Блокчейн и стандарт | TON · TEP-74 (Jetton) · метаданные TEP-64 |
| Общая эмиссия | `1 000 000` монет (`decimals = 9`) |
| Допечатка (Mint) | **Запрещена навсегда** (отзыв прав админа сразу после выпуска) |
| Способ выпуска | **TON Minter** (`https://minter.ton.org`) + подпись с телефона через Tonkeeper |

## Адреса в Mainnet (Этап 3)

- **Страница-визитка:** [malinkin.pro/prosto/](https://malinkin.pro/prosto/)
- **Telegram-бот сообщества:** [@malinkin_prosto_bot](https://t.me/malinkin_prosto_bot)
- **Jetton Master (контракт токена):** `EQCyjHzirkd9qycZwOIHYi2GqZ3W5KVVC3BmsK5h62ORgUso` ([Tonviewer](https://tonviewer.com/EQCyjHzirkd9qycZwOIHYi2GqZ3W5KVVC3BmsK5h62ORgUso))
- **Логотип (публичный HTTPS):** `https://malinkin.pro/images/prosto-logo-256.png`
- **Транзакция отзыва прав админа (`Revoke Ownership`, `mintable = false`):** [`6a763fe2...4ea1afa`](https://tonviewer.com/transaction/6a763fe252ee1af5aaa3f2c9e7fd2d5cff5e0084f4409e3e4dfab30874ea1afa)
- **Транзакция выпуска (`jetton_mint`):** [`5ed5464c...0aea377`](https://tonviewer.com/transaction/5ed5464c33d814b03065338f94018aecf6fa1c221c4c476260c56cfff0aea377)
- **Транзакция обновления лого (`jetton_change_metadata`):** [`b93a07d7...7cf6fc2`](https://tonviewer.com/transaction/b93a07d7ba3376747ddafd1a1a34be61fe15eb155dae01cc324ce63767cf6fc2)
- **Сообщество (40% / 400 000 PRST):** `UQC3hyUxhPGTAKdVMXnSC5G9p-LIEIWSepxH1K98ShyJNAbe` ([Tonviewer](https://tonviewer.com/UQC3hyUxhPGTAKdVMXnSC5G9p-LIEIWSepxH1K98ShyJNAbe))
- **Резерв экосистемы (30% / 300 000 PRST):** `UQCcP8aYT3PAf52LayzuGlrr7468HXPv9-ILEnbCm4Ey-Y0V` ([Tonviewer](https://tonviewer.com/UQCcP8aYT3PAf52LayzuGlrr7468HXPv9-ILEnbCm4Ey-Y0V))
- **Резерв развития / ликвидности (20% / 200 000 PRST):** `UQAhzQ2341IrnjWdsK--tVvhpKMN42xNmMsvMS5W9Hjf3K0T` ([Tonviewer](https://tonviewer.com/UQAhzQ2341IrnjWdsK--tVvhpKMN42xNmMsvMS5W9Hjf3K0T))
- **Публичный кошелёк создателя (10% / 100 000 PRST стартово):** `UQAPEvuCFtEAqq6v7nHGvkSoGSLx5zJ6k6S5CpzgslG-TTXE` ([Tonviewer](https://tonviewer.com/UQAPEvuCFtEAqq6v7nHGvkSoGSLx5zJ6k6S5CpzgslG-TTXE))

## Структура проекта

```text
ton-prosto-token/
├── README.md
├── docs/
│   ├── TOKENOMICS.md
│   └── LAUNCH_CHECKLIST.md
├── assets/         # Логотип токена (512×512 PNG) и исходники
├── web/            # Одностраничная визитка токена (Этап 4)
└── bot/            # Telegram-бот сообщества на Python + SQLite (Этап 4)
    └── tests/
```

## Безопасность

- В этом репозитории **никогда** не хранятся seed-фразы (24 слова), приватные ключи и боевые токены ботов.
- Для проекта используется отдельный чистый кошелёк Tonkeeper (отдельно для Testnet и отдельно для Mainnet).
- Все подписи транзакций выполняются лично владельцем с телефона через TON Connect.
