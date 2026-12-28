"""Показує chat id тих, хто написав боту.

    1. Напишіть своєму боту /start у Telegram.
    2. python -m app.telegram_chat_id
"""

import sys

from app.services.telegram import TelegramError, call


def find_chats(updates: list) -> dict[int, str]:
    """chat id -> ім'я; лише особисті та групові чати з повідомленнями."""
    chats = {}
    for update in updates:
        chat = (update.get("message") or {}).get("chat")
        if chat:
            name = chat.get("username") or chat.get("first_name") or chat.get("title")
            chats[chat["id"]] = name or ""
    return chats


def main() -> None:
    try:
        chats = find_chats(call("getUpdates"))
    except TelegramError as error:
        sys.exit(str(error))
    if not chats:
        sys.exit("Повідомлень немає. Напишіть боту /start і запустіть команду ще раз.")
    for chat_id, name in chats.items():
        print(f"TELEGRAM_CHAT_ID={chat_id}    ({name})")


if __name__ == "__main__":
    main()
