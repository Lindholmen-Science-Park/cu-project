/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

import React, { useEffect, useRef, useState } from 'react';
import './ChatWidget.css';

interface ChatMessage {
	role: 'user' | 'assistant' | 'system';
	text: string;
	id?: string;
	action?: {
		actionId: string;
		tool: string;
		arguments: any;
	};
}

interface ChatWidgetProps {
	isActive: boolean;
}

const ChatWidget: React.FC<ChatWidgetProps> = ({ isActive }) => {
	const [open, setOpen] = useState(false);
	const [messages, setMessages] = useState<ChatMessage[]>([]);
	const [input, setInput] = useState('');
	const sessionIdRef = useRef<string>(`sess_${Math.random().toString(36).slice(2)}`);

	useEffect(() => {
		const onToggle = () => setOpen(prev => !prev);
		const onPlayerInteraction = (e: any) => {
			try {
				const evt = e.detail;
				if (!evt || !evt.event_type) return;
				if (evt.event_type === 'ai.chat.response') {
					const text = evt.payload?.text ?? evt.text ?? '';
					if (!text) return;
					setMessages(prev => [...prev, { role: 'assistant', text }]);
				} else if (evt.event_type === 'ai.action.suggestion') {
					const text = evt.payload?.text ?? evt.text ?? 'The assistant suggests an action.';
					const actionId = evt.payload?.actionId ?? evt.actionId;
					const tool = evt.payload?.tool ?? evt.tool;
					const args = evt.payload?.arguments ?? evt.arguments;
					setMessages(prev => [...prev, { role: 'assistant', text, action: { actionId, tool, arguments: args } }]);
				}
			} catch {}
		};

		window.addEventListener('toggleChat', onToggle as any);
		window.addEventListener('playerInteraction', onPlayerInteraction as any);
		return () => {
			window.removeEventListener('toggleChat', onToggle as any);
			window.removeEventListener('playerInteraction', onPlayerInteraction as any);
		};
	}, []);

	const send = () => {
		const text = input.trim();
		if (!text || !(window as any).sendCustomMessage) return;
		setMessages(prev => [...prev, { role: 'user', text }]);
		setInput('');
		((window as any).sendCustomMessage as any)('ai.chat.request', { text, sessionId: sessionIdRef.current });
	};

	const confirm = (actionId?: string) => {
		if (!actionId || !(window as any).sendCustomMessage) return;
		((window as any).sendCustomMessage as any)('ai.action.confirm', { actionId, sessionId: sessionIdRef.current });
	};

	const cancel = (actionId?: string) => {
		if (!(window as any).sendCustomMessage) return;
		((window as any).sendCustomMessage as any)('ai.action.cancel', { actionId, sessionId: sessionIdRef.current });
	};

	if (!isActive) return null;

	return (
		<div className={`chat-widget ${open ? 'open' : ''}`}>
			{open && (
				<div className="chat-panel">
					<div className="chat-header">Virtual Tour Guide</div>
					<div className="chat-body">
						{messages.map((m, i) => (
							<div key={i} className={`msg ${m.role}`}>
								<div className="bubble">{m.text}</div>
								{m.action && (
									<div className="action">
										<button onClick={() => confirm(m.action?.actionId)}>Confirm</button>
										<button onClick={() => cancel(m.action?.actionId)}>Cancel</button>
									</div>
								)}
							</div>
						))}
					</div>
					<div className="chat-input">
						<input
							value={input}
							onChange={(e) => setInput(e.target.value)}
							placeholder="Ask me to guide you..."
							onKeyDown={(e) => { if (e.key === 'Enter') send(); }}
						/>
						<button onClick={send}>Send</button>
					</div>
				</div>
			)}
		</div>
	);
};

export default ChatWidget;


