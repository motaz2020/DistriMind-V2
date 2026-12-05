"""Chat, conversation and execution endpoints with SSE streaming."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Annotated, AsyncIterator

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.chat.schemas import (
    ConversationCreateRequest,
    ConversationDetail,
    ConversationOut,
    ConversationUpdateRequest,
    ExecutionEventOut,
    ExecutionOut,
    MessageOut,
    SendMessageRequest,
    SendMessageResponse,
)
from app.chat.service import ChatService
from app.core.config import get_settings
from app.core.enums import ExecutionStatus
from app.core.schemas import MessageResponse, Page
from app.db.session import SessionLocal, get_db

router = APIRouter(prefix="/conversations", tags=["Chat & Conversations"])


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationOut:
    conversation = await ChatService(db).create_conversation(user, payload)
    return ConversationOut.from_model(conversation)


@router.get("", response_model=Page[ConversationOut])
async def list_conversations(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_archived: bool = Query(default=False),
) -> Page[ConversationOut]:
    items, total = await ChatService(db).list_conversations(
        user, limit=limit, offset=offset, include_archived=include_archived
    )
    output: list[ConversationOut] = []
    for conversation in items:
        message_count = await ChatService(db).message_count(conversation.id)
        output.append(ConversationOut.from_model(conversation, message_count))
    return Page[ConversationOut](items=output, total=total, limit=limit, offset=offset)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> ConversationDetail:
    service = ChatService(db)
    conversation = await service.get_conversation(user, conversation_id)
    messages, total = await service.list_messages(user, conversation_id, limit=limit, offset=offset)
    return ConversationDetail(
        **ConversationOut.from_model(conversation, total).model_dump(),
        messages=[MessageOut.from_model(message) for message in messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdateRequest,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationOut:
    conversation = await ChatService(db).update_conversation(user, conversation_id, payload)
    return ConversationOut.from_model(conversation)


@router.delete("/{conversation_id}", response_model=MessageResponse)
async def delete_conversation(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await ChatService(db).delete_conversation(user, conversation_id)
    return MessageResponse(message="Conversation deleted")


@router.get("/{conversation_id}/messages", response_model=Page[MessageOut])
async def list_messages(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Page[MessageOut]:
    messages, total = await ChatService(db).list_messages(user, conversation_id, limit=limit, offset=offset)
    return Page[MessageOut](
        items=[MessageOut.from_model(message) for message in messages],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SendMessageResponse:
    service = ChatService(db)
    conversation = await service.get_conversation(user, conversation_id)
    execution, history, retailer_ids = await service.prepare_execution(user, conversation, payload)
    return await service.process_execution(
        execution_id=execution.id,
        conversation_id=conversation.id,
        user_id=user.id,
        retailer_ids=retailer_ids,
        history=history,
        payload=payload,
    )


@router.post("/{conversation_id}/stream")
async def stream_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    service = ChatService(db)
    conversation = await service.get_conversation(user, conversation_id)
    execution, history, retailer_ids = await service.prepare_execution(user, conversation, payload)

    async def event_generator() -> AsyncIterator[bytes]:
        async def runner() -> None:
            try:
                await service.process_execution(
                    execution_id=execution.id,
                    conversation_id=conversation.id,
                    user_id=user.id,
                    retailer_ids=retailer_ids,
                    history=history,
                    payload=payload,
                )
            except Exception:  # error is persisted on the execution and surfaced as an event
                pass

        task = asyncio.create_task(runner())
        last_index = 0
        terminal = {
            ExecutionStatus.COMPLETED,
            ExecutionStatus.AWAITING_APPROVAL,
            ExecutionStatus.REJECTED,
            ExecutionStatus.FAILED,
        }
        try:
            for _ in range(2000):
                if await request.is_disconnected():
                    break
                async with SessionLocal() as poll_session:
                    poll_service = ChatService(poll_session)
                    events = await poll_service.execution_events(user, execution.id)
                    for event in events[last_index:]:
                        last_index += 1
                        data = json.dumps(
                            {
                                "event": event.event_type,
                                "agent": event.agent_name,
                                "payload": event.payload,
                                "at": event.created_at.isoformat(),
                            },
                            default=str,
                        )
                        yield f"event: {event.event_type}\ndata: {data}\n\n".encode()
                    current = await poll_service.get_execution(user, execution.id)
                    if current.status in terminal and last_index >= len(events):
                        final_payload = {
                            "event": "done",
                            "status": current.status.value,
                            "execution_id": str(execution.id),
                            "output": current.output_text,
                        }
                        yield f"event: done\ndata: {json.dumps(final_payload, default=str)}\n\n".encode()
                        break
                await asyncio.sleep(get_settings().stream_poll_interval_seconds)
        finally:
            if not task.done():
                try:
                    await asyncio.wait_for(task, timeout=5)
                except Exception:
                    task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


executions_router = APIRouter(prefix="/executions", tags=["Executions"])


@executions_router.get("/{execution_id}", response_model=ExecutionOut)
async def get_execution(
    execution_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ExecutionOut:
    execution = await ChatService(db).get_execution(user, execution_id)
    return ExecutionOut.from_model(execution)


@executions_router.get("/{execution_id}/events", response_model=list[ExecutionEventOut])
async def get_execution_events(
    execution_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ExecutionEventOut]:
    events = await ChatService(db).execution_events(user, execution_id)
    return [ExecutionEventOut.from_model(event) for event in events]


@executions_router.get("/{execution_id}/stream")
async def stream_execution_events(
    execution_id: uuid.UUID,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    service = ChatService(db)
    await service.get_execution(user, execution_id)

    async def generator() -> AsyncIterator[bytes]:
        last_index = 0
        for _ in range(1500):
            if await request.is_disconnected():
                break
            async with SessionLocal() as poll_session:
                poll_service = ChatService(poll_session)
                events = await poll_service.execution_events(user, execution_id)
                for event in events[last_index:]:
                    last_index += 1
                    data = json.dumps(
                        {
                            "event": event.event_type,
                            "agent": event.agent_name,
                            "payload": event.payload,
                            "at": event.created_at.isoformat(),
                        },
                        default=str,
                    )
                    yield f"event: {event.event_type}\ndata: {data}\n\n".encode()
                current = await poll_service.get_execution(user, execution_id)
                if current.status in {
                    ExecutionStatus.COMPLETED,
                    ExecutionStatus.AWAITING_APPROVAL,
                    ExecutionStatus.REJECTED,
                    ExecutionStatus.FAILED,
                } and last_index >= len(events):
                    yield f"event: done\ndata: {json.dumps({'status': current.status.value, 'output': current.output_text}, default=str)}\n\n".encode()
                    break
            await asyncio.sleep(get_settings().stream_poll_interval_seconds)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
