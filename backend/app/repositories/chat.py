"""Conversation and message repository, always scoped by ownership where relevant."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.enums import ConversationMode, MessageRole
from app.db.models.chat import Conversation, Message
from app.repositories.base import BaseRepository


class ConversationRepository(BaseRepository[Conversation]):
    model = Conversation

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        mode: ConversationMode,
        selected_agent: str | None,
    ) -> Conversation:
        conversation = Conversation(
            user_id=user_id,
            title=title.strip()[:200] or "New conversation",
            mode=mode,
            selected_agent=selected_agent,
        )
        return await self.add(conversation)

    async def get_for_user(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_for_user_with_executions(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation)
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .options(selectinload(Conversation.executions))
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, *, user_id: uuid.UUID, limit: int = 50, offset: int = 0, include_archived: bool = False
    ) -> tuple[list[Conversation], int]:
        filters = [Conversation.user_id == user_id]
        if not include_archived:
            filters.append(Conversation.is_archived.is_(False))
        stmt = (
            select(Conversation)
            .where(*filters)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Conversation.id)).where(*filters))).scalar_one())
        return items, total

    async def count_for_user(self, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count(Conversation.id)).where(Conversation.user_id == user_id)
        )
        return int(result.scalar_one())

    async def update(
        self,
        conversation: Conversation,
        *,
        title: str | None = None,
        mode: ConversationMode | None = None,
        selected_agent: str | None = None,
        is_archived: bool | None = None,
    ) -> Conversation:
        if title is not None:
            conversation.title = title.strip()[:200] or conversation.title
        if mode is not None:
            conversation.mode = mode
        if selected_agent is not None:
            conversation.selected_agent = selected_agent
        if is_archived is not None:
            conversation.is_archived = is_archived
        conversation.updated_at = datetime.now(UTC)
        await self.session.flush()
        return conversation

    async def touch(self, conversation: Conversation) -> None:
        conversation.updated_at = datetime.now(UTC)
        await self.session.flush()

    async def add_message(
        self,
        *,
        conversation_id: uuid.UUID,
        role: MessageRole,
        content: str,
        agent_name: str | None = None,
        execution_id: uuid.UUID | None = None,
        meta: dict[str, Any] | None = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            agent_name=agent_name,
            execution_id=execution_id,
            meta=meta,
        )
        return await self.add(message)

    async def list_messages(
        self, *, conversation_id: uuid.UUID, limit: int = 100, offset: int = 0
    ) -> tuple[list[Message], int]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int(
            (await self.session.execute(select(func.count(Message.id)).where(Message.conversation_id == conversation_id))).scalar_one()
        )
        return items, total

    async def recent_messages(self, *, conversation_id: uuid.UUID, limit: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        messages = list((await self.session.execute(stmt)).scalars().all())
        return list(reversed(messages))

    async def get_message(self, message_id: uuid.UUID) -> Message | None:
        return await self.session.get(Message, message_id)
