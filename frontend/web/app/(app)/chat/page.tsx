"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Textarea,
  cx,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { ROLE_AGENTS } from "@/lib/roles";
import type {
  Conversation,
  ConversationDetail,
  Page,
  StreamEvent,
} from "@/lib/types";

function eventLabel(event: StreamEvent): string | null {
  const payload = event.payload ?? {};
  switch (event.event) {
    case "routing":
      return `Routing: ${String(payload.reasoning ?? "selecting agents")}`;
    case "agent_started":
      return `${event.agent ?? "Agent"} started`;
    case "agent_completed":
      return `${event.agent ?? "Agent"} completed`;
    case "approval_required":
      return "Approval required before execution";
    case "completed":
      return "Completed";
    case "error":
      return `Error: ${String(payload.message ?? "agent failed")}`;
    case "heartbeat":
      return null;
    default:
      return event.event ?? null;
  }
}

export default function ChatPage() {
  const { user, api, stream } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [showNew, setShowNew] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newMode, setNewMode] = useState<"auto" | "direct">("auto");
  const [newAgent, setNewAgent] = useState("retailer");
  const [renaming, setRenaming] = useState(false);
  const [renameTitle, setRenameTitle] = useState("");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const agents = user ? ROLE_AGENTS[user.role] : ["retailer"];

  const loadConversations = useCallback(
    async (preferred?: string) => {
      const page = await api<Page<Conversation>>("/conversations?limit=100");
      setConversations(page.items);
      setSelectedId((current) => {
        const next = preferred ?? current;
        if (next && page.items.some((item) => item.id === next)) {
          return next;
        }
        return page.items[0]?.id ?? null;
      });
    },
    [api],
  );

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        await loadConversations();
      } catch (caught) {
        if (active) {
          setError(errorMessage(caught));
        }
      } finally {
        if (active) {
          setLoadingList(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [loadConversations]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoadingDetail(true);
    const load = async () => {
      try {
        const result = await api<ConversationDetail>(`/conversations/${selectedId}`);
        if (active) {
          setDetail(result);
          setRenameTitle(result.title);
        }
      } catch (caught) {
        if (active) {
          setError(errorMessage(caught));
        }
      } finally {
        if (active) {
          setLoadingDetail(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [selectedId, api]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [detail?.messages.length, events.length, streaming]);

  const createConversation = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      const created = await api<Conversation>("/conversations", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle.trim() || "New conversation",
          mode: newMode,
          selected_agent: newMode === "direct" ? newAgent : null,
        }),
      });
      setShowNew(false);
      setNewTitle("");
      await loadConversations(created.id);
    } catch (caught) {
      setError(errorMessage(caught));
    }
  };

  const deleteConversation = async () => {
    if (!selectedId) {
      return;
    }
    setError(null);
    try {
      await api(`/conversations/${selectedId}`, { method: "DELETE" });
      setDetail(null);
      setSelectedId(null);
      await loadConversations();
    } catch (caught) {
      setError(errorMessage(caught));
    }
  };

  const saveConversation = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail) {
      return;
    }
    setError(null);
    try {
      await api(`/conversations/${detail.id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: renameTitle.trim() || detail.title }),
      });
      setRenaming(false);
      await loadConversations(detail.id);
    } catch (caught) {
      setError(errorMessage(caught));
    }
  };

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const content = prompt.trim();
    if (!content || !selectedId || streaming) {
      return;
    }
    setPrompt("");
    setStreaming(true);
    setEvents([]);
    setError(null);
    const body: Record<string, unknown> = {
      content,
      mode: detail?.mode ?? "auto",
    };
    if (detail?.mode === "direct" && detail.selected_agent) {
      body.agent = detail.selected_agent;
    }
    try {
      await stream(`/conversations/${selectedId}/stream`, body, (streamEvent) => {
        setEvents((current) => [...current.slice(-24), streamEvent]);
      });
    } catch (caught) {
      setError(errorMessage(caught));
      // Fall back to the synchronous endpoint so the user still gets a result.
      try {
        await api(`/conversations/${selectedId}/messages`, {
          method: "POST",
          body: JSON.stringify(body),
        });
      } catch (fallbackError) {
        setError(errorMessage(fallbackError));
      }
    } finally {
      setStreaming(false);
      try {
        const refreshed = await api<ConversationDetail>(`/conversations/${selectedId}`);
        setDetail(refreshed);
        await loadConversations(selectedId);
      } catch {
        // The message list will refresh on the next interaction.
      }
    }
  };

  if (loadingList) {
    return <Spinner label="Loading conversations…" />;
  }

  const visibleEvents = events
    .map((item) => ({ item, label: eventLabel(item) }))
    .filter((entry): entry is { item: StreamEvent; label: string } => Boolean(entry.label))
    .slice(-6);

  return (
    <>
      <PageHeader
        title="Agent chat"
        subtitle="Auto-routing or direct agent conversations. State-changing proposals become approvals."
        action={
          <Button variant="secondary" onClick={() => setShowNew((value) => !value)}>
            {showNew ? "Close" : "＋ New conversation"}
          </Button>
        }
      />

      {error ? (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      ) : null}

      {showNew ? (
        <Card className="mb-6">
          <form className="grid gap-4 sm:grid-cols-4" onSubmit={createConversation}>
            <div className="sm:col-span-2">
              <Field label="Title">
                <Input
                  value={newTitle}
                  onChange={(event) => setNewTitle(event.target.value)}
                  placeholder="Weekly replenishment review"
                />
              </Field>
            </div>
            <Field label="Mode">
              <Select
                value={newMode}
                onChange={(event) => setNewMode(event.target.value as "auto" | "direct")}
              >
                <option value="auto">Auto-route</option>
                <option value="direct">Direct agent</option>
              </Select>
            </Field>
            <Field label="Agent">
              <Select
                value={newAgent}
                disabled={newMode !== "direct"}
                onChange={(event) => setNewAgent(event.target.value)}
              >
                {agents.map((agent) => (
                  <option key={agent} value={agent}>
                    {agent}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="sm:col-span-4">
              <Button type="submit">Create conversation</Button>
            </div>
          </form>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <Card className="h-fit p-3">
          <p className="px-2 pb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Conversations
          </p>
          <div className="max-h-[420px] space-y-1 overflow-y-auto">
            {conversations.length === 0 ? (
              <p className="px-2 py-6 text-center text-sm text-slate-500">
                No conversations yet.
              </p>
            ) : (
              conversations.map((conversation) => {
                const active = conversation.id === selectedId;
                return (
                  <button
                    key={conversation.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(conversation.id);
                      setEvents([]);
                    }}
                    className={cx(
                      "w-full rounded-lg px-3 py-2 text-left transition",
                      active ? "bg-brand-50 ring-1 ring-inset ring-brand-200" : "hover:bg-slate-50",
                    )}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium text-slate-800">
                        {conversation.title}
                      </span>
                      <StatusBadge status={conversation.mode} />
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-400">
                      {conversation.message_count} messages
                      {conversation.selected_agent ? ` · ${conversation.selected_agent}` : ""}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </Card>

        <Card className="flex min-h-[560px] flex-col">
          {!selectedId ? (
            <EmptyState
              title="Select or create a conversation"
              description="Ask about demand, stock, routes, pricing or retailer policies."
            />
          ) : loadingDetail || !detail ? (
            <Spinner label="Loading messages…" />
          ) : (
            <>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <p className="font-semibold text-slate-900">{detail.title}</p>
                  <p className="text-xs text-slate-500">
                    {detail.mode === "direct" ? `Direct · ${detail.selected_agent}` : "Auto-routing"} ·{" "}
                    {detail.messages.length} messages
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setRenaming((value) => !value)}>
                    Rename
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => void deleteConversation()}>
                    Delete
                  </Button>
                </div>
              </div>

              {renaming ? (
                <form className="mb-3 flex gap-2" onSubmit={saveConversation}>
                  <Input value={renameTitle} onChange={(event) => setRenameTitle(event.target.value)} />
                  <Button type="submit" size="sm">
                    Save
                  </Button>
                </form>
              ) : null}

              <div className="flex-1 space-y-4 overflow-y-auto pr-1" style={{ maxHeight: 440 }}>
                {detail.messages.length === 0 ? (
                  <p className="py-10 text-center text-sm text-slate-500">
                    Send the first message to start.
                  </p>
                ) : (
                  detail.messages.map((message) => {
                    const mine = message.role === "user";
                    const approvalId = (message.meta?.approval_id as string | undefined) ?? null;
                    return (
                      <div key={message.id} className={cx("flex", mine ? "justify-end" : "justify-start")}>
                        <div
                          className={cx(
                            "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed",
                            mine
                              ? "bg-brand-600 text-white"
                              : "bg-slate-100 text-slate-800",
                          )}
                        >
                          {message.agent_name ? (
                            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide opacity-70">
                              {message.agent_name} agent
                            </p>
                          ) : null}
                          <p className="whitespace-pre-wrap">{message.content}</p>
                          {approvalId ? (
                            <p className="mt-2 rounded-lg bg-amber-100 px-2 py-1 text-xs text-amber-800">
                              Approval required · open the approvals queue to decide.
                            </p>
                          ) : null}
                          <p className="mt-1 text-[10px] opacity-60">{formatDateTime(message.created_at)}</p>
                        </div>
                      </div>
                    );
                  })
                )}

                {streaming ? (
                  <div className="rounded-xl border border-brand-100 bg-brand-50/60 p-3 text-xs text-slate-600">
                    <p className="mb-1 font-medium text-brand-800">Agents working…</p>
                    {visibleEvents.length === 0 ? (
                      <p className="animate-pulse">Routing your request…</p>
                    ) : (
                      <ul className="space-y-1">
                        {visibleEvents.map((entry, index) => (
                          <li key={`${entry.label}-${index}`}>• {entry.label}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                ) : null}
                <div ref={bottomRef} />
              </div>

              <form className="mt-3 flex items-end gap-2 border-t border-slate-100 pt-3" onSubmit={send}>
                <Textarea
                  value={prompt}
                  onChange={(event) => setPrompt(event.target.value)}
                  placeholder="Ask the agents about sales, stock, routes, pricing or policies…"
                  className="min-h-[52px] flex-1 resize-none"
                  disabled={streaming}
                />
                <Button type="submit" disabled={streaming || !prompt.trim()}>
                  {streaming ? "Working…" : "Send"}
                </Button>
              </form>
            </>
          )}
        </Card>
      </div>
    </>
  );
}
