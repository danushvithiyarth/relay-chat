"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, socketUrl } from "../../lib/api";

const STATUS_TEXT = { connecting: "Connecting…", online: "Connected", reconnecting: "Reconnecting…" };

// Each person gets a stable name colour, picked from their username.
function nameColor(name) {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) % 360;
  return `hsl(${hash} 55% 32%)`;
}

function formatTime(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function ChatPage() {
  const router = useRouter();
  const [me, setMe] = useState(null);
  const [messages, setMessages] = useState([]);
  const [online, setOnline] = useState([]);
  const [status, setStatus] = useState("connecting");
  const [notice, setNotice] = useState("");
  const [text, setText] = useState("");
  const socket = useRef(null);
  const lastId = useRef(0);
  const listEnd = useRef(null);
  const list = useRef(null);
  const stickToBottom = useRef(true);

  // Add messages we have not seen yet, in order.
  const addMessages = useCallback((incoming) => {
    if (!incoming.length) return;
    lastId.current = Math.max(lastId.current, ...incoming.map((m) => m.id));
    setMessages((prev) => {
      const seen = new Set(prev.map((m) => m.id));
      const fresh = incoming.filter((m) => !seen.has(m.id));
      return fresh.length ? [...prev, ...fresh].sort((a, b) => a.id - b.id) : prev;
    });
  }, []);

  // Load history, or only what we missed while disconnected.
  const loadMissed = useCallback(async () => {
    try {
      const query = lastId.current ? `?after=${lastId.current}` : "";
      addMessages(await api(`/messages${query}`));
    } catch (err) {
      if (err.status === 401) router.replace("/login");
    }
  }, [addMessages, router]);

  useEffect(() => {
    api("/me").then((user) => setMe(user.username)).catch(() => router.replace("/login"));
  }, [router]);

  // Live connection. If it drops, reconnect and fetch what we missed.
  useEffect(() => {
    if (!me) return;
    let closed = false;
    let timer;
    let attempt = 0;

    const connect = () => {
      setStatus(attempt ? "reconnecting" : "connecting");
      const ws = new WebSocket(socketUrl());
      socket.current = ws;
      ws.onopen = () => {
        attempt = 0;
        setStatus("online");
        setNotice("");
        loadMissed();
      };
      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === "message") addMessages([data]);
        else if (data.type === "presence") setOnline(data.users);
        else if (data.type === "resync") loadMissed();
        else if (data.type === "error") setNotice(data.detail);
      };
      ws.onclose = () => {
        if (closed) return;
        setStatus("reconnecting");
        attempt += 1;
        // If our login has expired, go back to the login page instead of retrying forever.
        api("/me").catch((err) => err.status === 401 && router.replace("/login"));
        timer = setTimeout(connect, Math.min(1000 * 2 ** attempt, 15000));
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      socket.current?.close();
    };
  }, [me, addMessages, loadMissed, router]);

  // Keep the newest message in view, unless the reader scrolled up.
  useEffect(() => {
    if (stickToBottom.current) listEnd.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  function onScroll() {
    const el = list.current;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  function send(event) {
    event.preventDefault();
    const content = text.trim();
    if (!content) return;
    if (socket.current?.readyState !== WebSocket.OPEN) {
      setNotice("Not connected yet. Your message was not sent.");
      return;
    }
    setNotice("");
    stickToBottom.current = true;
    socket.current.send(JSON.stringify({ content }));
    setText("");
  }

  function onKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) send(event);
  }

  async function logout() {
    await api("/logout", { method: "POST" }).catch(() => {});
    router.push("/login");
  }

  if (!me) return <p className="loading">Loading…</p>;

  return (
    <div className="chat">
      <header className="chat-header">
        <div>
          <h1>General</h1>
          <span className={`status status-${status}`}>{STATUS_TEXT[status]}</span>
        </div>
        <div className="who">
          <span>Signed in as <strong>{me}</strong></span>
          <button className="secondary" onClick={logout}>Log out</button>
        </div>
      </header>

      <aside className="people" aria-label="People online">
        <h2>Online now ({online.length})</h2>
        <ul>
          {online.map((name) => (
            <li key={name}><span className="dot" aria-hidden="true" />{name}{name === me ? " (you)" : ""}</li>
          ))}
        </ul>
      </aside>

      <main className="thread" ref={list} onScroll={onScroll} aria-live="polite">
        {messages.length === 0 && <p className="empty">No messages yet. Say hello to the team.</p>}
        {messages.map((m, i) => {
          const mine = m.username === me;
          const showName = !mine && messages[i - 1]?.username !== m.username;
          return (
            <div key={m.id} className={`row ${mine ? "mine" : ""}`}>
              <div className="bubble">
                {showName && <div className="author" style={{ color: nameColor(m.username) }}>{m.username}</div>}
                <div className="content">{m.content}</div>
                <time dateTime={m.created_at}>{formatTime(m.created_at)}</time>
              </div>
            </div>
          );
        })}
        <div ref={listEnd} />
      </main>

      <form className="composer" onSubmit={send}>
        {notice && <p className="error" role="alert">{notice}</p>}
        <div className="composer-row">
          <textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown}
                    placeholder="Write a message. Enter sends, Shift+Enter adds a new line."
                    aria-label="Message" rows={1} maxLength={2000} />
          <button type="submit" disabled={status !== "online" || !text.trim()}>Send</button>
        </div>
      </form>
    </div>
  );
}
