import { useEffect, useMemo, useState } from 'react';
import { v4 as uuid } from 'uuid';

import AppointmentConfirmation from './AppointmentConfirmation.jsx';

const createConversationId = () => {
  if (typeof window === 'undefined') return uuid();
  const stored = window.localStorage.getItem('conversationId');
  if (stored) return stored;
  const fresh = uuid();
  window.localStorage.setItem('conversationId', fresh);
  return fresh;
};

const ChatInterface = () => {
  const [conversationId, setConversationId] = useState(createConversationId);
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      content:
        'Hi! I can help you book a visit, reschedule, or answer clinic questions. Tell me how I can help today.',
    },
  ]);
  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState(null);
  const [agentState, setAgentState] = useState(null);
  const [confirmation, setConfirmation] = useState(null);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    window.localStorage.setItem('conversationId', conversationId);
  }, [conversationId]);

  const sendMessage = async () => {
    const trimmed = input.trim();
    if (!trimmed || isSending) return;

    const userMessage = { id: uuid(), role: 'user', content: trimmed };
    setMessages((prev) => [...prev, userMessage]);
    setInput('');
    setIsSending(true);
    setError(null);

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ conversation_id: conversationId, role: 'user', content: trimmed }),
      });

      if (!response.ok) {
        throw new Error('Unable to reach the scheduling agent.');
      }

      const payload = await response.json();
      const assistantMessages = payload.messages || [];
      setMessages((prev) => [
        ...prev,
        ...assistantMessages.map((message) => ({ id: uuid(), ...message })),
      ]);
      setAgentState(payload.state || null);
      setConfirmation(payload.appointment_confirmation || null);
    } catch (err) {
      console.error(err);
      setError(err.message);
      setMessages((prev) => [
        ...prev,
        {
          id: uuid(),
          role: 'assistant',
          content:
            'I had trouble reaching our scheduling service. Please check your internet connection or try again momentarily.',
        },
      ]);

      // refresh conversation id in case backend lost context
      setConversationId(uuid());
    } finally {
      setIsSending(false);
    }
  };

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  };

  const agentPhase = useMemo(() => {
    if (!agentState?.phase) return 'Awaiting details';
    const mapping = {
      greeting: 'Greeting',
      collecting_needs: 'Understanding needs',
      collect_patient_info: 'Collecting patient info',
      completed: 'Confirmed',
    };
    return mapping[agentState.phase] || agentState.phase;
  }, [agentState]);

  return (
    <div className="grid gap-6 lg:grid-cols-3 xl:grid-cols-5">
      <div className="lg:col-span-2 xl:col-span-3">
        <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="h-[520px] space-y-4 overflow-y-auto px-6 py-6">
            {messages.map((message) => (
              <div key={message.id} className="flex flex-col">
                <span
                  className={`text-xs font-semibold uppercase tracking-wide ${
                    message.role === 'assistant' ? 'text-sky-500' : 'text-slate-400'
                  }`}
                >
                  {message.role === 'assistant' ? 'Care Team' : 'You'}
                </span>
                <p
                  className={`mt-1 max-w-xl rounded-2xl px-4 py-3 text-sm shadow-sm transition-all ${
                    message.role === 'assistant'
                      ? 'rounded-tl-none bg-gradient-to-br from-slate-50 to-slate-100 text-slate-800 border border-slate-200'
                      : 'rounded-tr-none bg-gradient-to-br from-sky-600 to-sky-700 text-white shadow-md'
                  }`}
                >
                  {message.content}
                </p>
              </div>
            ))}
          </div>
          {error && (
            <div className="border-t border-red-100 bg-red-50 px-6 py-3 text-sm text-red-700">
              {error}
            </div>
          )}
          <div className="border-t border-slate-200 p-4">
            <div className="flex items-end gap-3">
              <textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={handleKeyDown}
                rows={2}
                placeholder="Ask about availability or share your reason for visiting"
                className="flex-1 rounded-2xl border border-slate-200 px-4 py-3 text-sm shadow-inner focus:border-sky-500 focus:outline-none"
              />
              <button
                onClick={sendMessage}
                disabled={isSending}
                className="rounded-2xl bg-gradient-to-r from-sky-600 to-sky-700 px-6 py-3 text-sm font-semibold text-white shadow-md hover:shadow-lg transition-all disabled:cursor-not-allowed disabled:opacity-70 disabled:hover:shadow-md"
              >
                {isSending ? (
                  <span className="flex items-center gap-2">
                    <svg className="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                    Sending...
                  </span>
                ) : (
                  'Send'
                )}
              </button>
            </div>
          </div>
        </div>
      </div>
      <div className="lg:col-span-1 xl:col-span-2 space-y-6">
        <AppointmentConfirmation confirmation={confirmation} />
        <div className="rounded-2xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></div>
            <p className="text-xs uppercase tracking-wide text-slate-500 font-semibold">Conversation Status</p>
          </div>
          <h3 className="text-xl font-bold text-slate-900 mb-4">{agentPhase}</h3>
          <div className="space-y-3">
            {agentState?.preferred_date && (
              <div className="flex items-center gap-2 text-sm">
                <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
                <span className="text-slate-600">Date:</span>
                <span className="font-semibold text-slate-900">{agentState.preferred_date}</span>
              </div>
            )}
            {agentState?.time_preference && (
              <div className="flex items-center gap-2 text-sm">
                <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                <span className="text-slate-600">Time:</span>
                <span className="font-semibold text-slate-900 capitalize">{agentState.time_preference}</span>
              </div>
            )}
            {agentState?.appointment_type && (
              <div className="flex items-center gap-2 text-sm">
                <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
                </svg>
                <span className="text-slate-600">Type:</span>
                <span className="font-semibold text-slate-900 capitalize">{agentState.appointment_type}</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default ChatInterface;
