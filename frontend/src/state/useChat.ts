import { useCallback, useState } from "react";
import { ApiError, api } from "../lib/api";
import type { AskResponse } from "../lib/types";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  failed?: boolean;
  response?: AskResponse;
}

export interface Chat {
  messages: ChatMessage[];
  pending: boolean;
  send: (question: string) => Promise<void>;
}

export function useChat(): Chat {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);

  const send = useCallback(async (question: string) => {
    const text = question.trim();
    if (!text) return;
    const stamp = Date.now();
    setMessages((current) => [...current, { id: stamp, role: "user", text }]);
    setPending(true);
    try {
      const response = await api.ask(text);
      setMessages((current) => [...current, { id: stamp + 1, role: "assistant", text: response.answer, response }]);
    } catch (error) {
      const message =
        error instanceof ApiError && error.status === 429
          ? "Too many questions in a short time. Wait a minute and ask again."
          : error instanceof ApiError
            ? error.message
            : "The analyst could not answer. Try again.";
      setMessages((current) => [...current, { id: stamp + 1, role: "assistant", text: message, failed: true }]);
    } finally {
      setPending(false);
    }
  }, []);

  return { messages, pending, send };
}
