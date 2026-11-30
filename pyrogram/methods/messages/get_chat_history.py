#  Kurigram - Telegram MTProto API Client Library for Python
#
#  Copyright (C) 2017-present Dan <https://github.com/delivrance>
#  Copyright (C) 2024-present KurimuzonAkuma <https://github.com/KurimuzonAkuma>
#
#  This file is part of Kurigram.
#
#  Kurigram is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Lesser General Public License as published
#  by the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Kurigram is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#  GNU Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public License
#  along with Kurigram. If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations as _annotations

import logging
from typing import TYPE_CHECKING

import pyrogram
from pyrogram import raw, types, utils

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from datetime import datetime, timedelta

log = logging.getLogger(__name__)


async def get_chunk(
    client: pyrogram.Client,
    chat_id: int | str,
    *,
    limit: int = 0,
    offset: int = 0,
    offset_id: int = 0,
    from_date: datetime | timedelta | None = None,
    min_id: int = 0,  # Inclusive
    max_id: int = 0,  # Inclusive
    reverse: bool = False,
) -> list[types.Message]:
    from_date = from_date or utils.zero_datetime()

    # Telegram API requires `offset_id` as starting point, boundaries alone don't work
    if (min_id or max_id) and not offset_id:
        if max_id:
            offset_id = max_id + 1
        elif min_id:
            offset_id = 0

    if min_id and max_id and not offset_id:
        offset_id = max_id + 1

    history: raw.base.messages.Messages = await client.invoke(
        raw.functions.messages.GetHistory(
            peer=await client.resolve_peer(chat_id),
            offset_id=offset_id,
            offset_date=utils.datetime_to_timestamp(from_date),
            add_offset=offset,
            limit=limit,
            max_id=max_id,
            min_id=min_id,
            hash=0,
        ),
        sleep_threshold=60,
    )

    messages = await utils.parse_messages(client, history, replies=0)

    if reverse:
        messages.reverse()

    return messages


class GetChatHistory:
    async def get_chat_messages(
        self: pyrogram.Client,
        chat_id: int | str,
        start_id: int = 0,
        end_id: int = 0,
        reverse: bool = True,
    ) -> AsyncGenerator[types.Message, None]:
        """Get the messages of a chat by id, one :meth:`~pyrogram.Client.get_messages` call per id.

        .. include:: /_includes/usable-by/users-bots.rst

        Bots cannot use :meth:`~pyrogram.Client.get_chat_history`, but they can read a message
        by its id, so this walks the ids from *start_id* to *end_id*, both included, instead.
        Each id costs one request; prefer :meth:`~pyrogram.Client.get_chat_history` on a user
        account.

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).

            start_id (``int``, *optional*):
                Identifier of the first message to read.

            end_id (``int``, *optional*):
                Identifier of the last message to read, included.

            reverse (``bool``, *optional*):
                Pass False to read from *end_id* down to *start_id*.
                Defaults to True, from oldest to newest.

        Returns:
            ``Generator``: A generator yielding :obj:`~pyrogram.types.Message` objects. An id
            with no message (deleted, or never sent) yields an ``empty`` one, so the caller sees
            every id of the range.

        Example:
            .. code-block:: python

                async for message in app.get_chat_messages(chat_id, start_id=1, end_id=100):
                    print(message.id, message.empty)
        """
        ids = range(start_id, end_id + 1)

        for message_id in ids if reverse else reversed(ids):
            message = await self.get_messages(chat_id, message_id)

            # `get_messages` answers `None` only when the server returned nothing at all for
            #  the id; a deleted message comes back as an `empty` one and is yielded.
            if message is not None:
                yield message

    async def get_chat_history(
        self: pyrogram.Client,
        chat_id: int | str,
        limit: int = 0,
        offset: int = 0,
        offset_id: int | None = None,
        offset_date: datetime | timedelta | None = None,
        min_id: int = 0,
        max_id: int = 0,
        reverse: bool = False,
    ) -> AsyncGenerator[types.Message, None]:
        """Get messages from a chat history.

        The messages are returned in reverse chronological order.

        .. include:: /_includes/usable-by/users.rst

        Parameters:
            chat_id (``int`` | ``str``):
                Unique identifier (int) or username (str) of the target chat.
                For your personal cloud (Saved Messages) you can simply use "me" or "self".
                For a contact that exists in your Telegram address book you can use his phone number (str).

            limit (``int``, *optional*):
                Limits the number of messages to be retrieved.
                By default, no limit is applied and all messages are returned.

            offset (``int``, *optional*):
                Sequential number of the first message to be returned.
                Negative values are also accepted and become useful in case you set offset_id or offset_date.

            offset_id (``int``, *optional*):
                Identifier of the first message to be returned.
                This parameter is deprecated and should not be used.
                Use `min_id` / `max_id` instead for proper filtering.

            offset_date (:py:obj:`~datetime.datetime` | :py:obj:`~datetime.timedelta`, *optional*):
                Pass a date as offset to retrieve only older messages starting from that date.
                A :py:obj:`~datetime.timedelta` is counted from now.

            min_id (``int``, *optional*):
                If a positive value was provided, the method will return only messages
                with IDs more than or equal to min_id (inclusive).

            max_id (``int``, *optional*):
                If a positive value was provided, the method will return only messages
                with IDs less than or equal to max_id (inclusive).

            reverse (``bool``, *optional*):
                Pass True to retrieve the messages from oldest to newest.

        Returns:
            ``Generator``: A generator yielding :obj:`~pyrogram.types.Message` objects.

        Example:
            .. code-block:: python

                async for message in app.get_chat_history(chat_id):
                    print(message.text)
        """
        if offset_id is not None:
            log.warning(
                "`offset_id` is deprecated and will be removed in future updates. "
                "Use `min_id` or `max_id` instead."
            )

        current: int = 0
        total: int = limit or (1 << 31) - 1
        limit: int = min(100, total)  # We can only retrieve up to 100 messages at a time

        min_id = (min_id - 1) if min_id else 0  # Make `min_id` inclusive
        max_id = (max_id + 1) if max_id else 0  # Make `max_id` inclusive

        if reverse:
            offset_id = min_id if min_id else 1
            offset = offset - limit
        else:
            offset_id = max_id if max_id else 0

        while True:
            messages = await get_chunk(
                client=self,
                chat_id=chat_id,
                limit=limit,
                offset=offset,
                offset_id=offset_id,
                from_date=offset_date,
                max_id=max_id,
                min_id=min_id,
                reverse=reverse,
            )

            if not messages:
                return

            offset_id = messages[-1].id + (1 if reverse else 0)
            for message in messages:
                yield message

                current += 1

                if current >= total:
                    return
