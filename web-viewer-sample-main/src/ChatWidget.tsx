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
	const inputRef = useRef<HTMLInputElement>(null);
	const chatPanelRef = useRef<HTMLDivElement>(null);
	const isInputFocusedRef = useRef<boolean>(false);

	useEffect(() => {
		const onToggle = () => setOpen(prev => !prev);
		const onPlayerInteraction = (e: any) => {
			try {
				const evt = e.detail;
				if (!evt || !evt.event_type) return;
				
				console.log('ChatWidget received playerInteraction:', evt.event_type, evt);
				
				if (evt.event_type === 'ai.chat.response') {
					const text = evt.payload?.text ?? evt.text ?? '';
					if (!text) return;
					console.log('Adding assistant message:', text);
					setMessages(prev => [...prev, { role: 'assistant', text }]);
				} else if (evt.event_type === 'ai.action.suggestion') {
					const text = evt.payload?.text ?? evt.text ?? 'The assistant suggests an action.';
					const actionId = evt.payload?.actionId ?? evt.actionId;
					const tool = evt.payload?.tool ?? evt.tool;
					const args = evt.payload?.arguments ?? evt.arguments;
					console.log('Adding action suggestion:', { text, actionId, tool, args });
					setMessages(prev => [...prev, { role: 'assistant', text, action: { actionId, tool, arguments: args } }]);
				}
			} catch (error) {
				console.error('Error handling playerInteraction:', error);
			}
		};

		window.addEventListener('toggleChat', onToggle as any);
		window.addEventListener('playerInteraction', onPlayerInteraction as any);
		return () => {
			window.removeEventListener('toggleChat', onToggle as any);
			window.removeEventListener('playerInteraction', onPlayerInteraction as any);
		};
	}, []);

	// Removed global document capture handlers; we'll handle capture on the input itself to block WebRTC

	// Auto-focus input when chat opens and send pause message
	useEffect(() => {
		if (open && inputRef.current) {
			// Small delay to ensure the input is rendered
			setTimeout(() => {
				inputRef.current?.focus();
				// Send message to pause movement input
				if ((window as any).sendCustomMessage) {
					((window as any).sendCustomMessage as any)('movementInputControl', { enabled: false });
				}
			}, 100);
		} else if (!open && (window as any).sendCustomMessage) {
			// Send message to resume movement input when chat closes
			((window as any).sendCustomMessage as any)('movementInputControl', { enabled: true });
		}
	}, [open]);

	const send = () => {
		console.log('🟢 send() function called!');
		const text = input.trim();
		console.log('🟢 Input value:', input, 'Trimmed:', text);
		if (!text) {
			console.log('⚠️ Send called but text is empty');
			return;
		}
		
		console.log('=== SENDING CHAT MESSAGE ===');
		console.log('Text:', text);
		console.log('SessionId:', sessionIdRef.current);
		
		setMessages(prev => [...prev, { role: 'user', text }]);
		setInput('');
		
		// Send chat request message - use AppStreamer directly like other messages
		try {
			const message = {
				event_type: 'ai.chat.request',
				payload: {
					text: text,
					sessionId: sessionIdRef.current
				}
			};
			
			// Try AppStreamer first (like fogControlRequest, skyControlRequest)
			if ((window as any).AppStreamer) {
				(window as any).AppStreamer.sendMessage(JSON.stringify(message));
				console.log('✓ Message sent via AppStreamer.sendMessage:', message);
			} else if ((window as any).sendCustomMessage) {
				// Fallback to sendCustomMessage wrapper
				((window as any).sendCustomMessage as any)('ai.chat.request', { 
					text, 
					sessionId: sessionIdRef.current 
				});
				console.log('✓ Message sent via sendCustomMessage wrapper:', message);
			} else {
				console.error('✗ Neither AppStreamer nor sendCustomMessage available!');
			}
		} catch (error) {
			console.error('✗ Error sending message:', error);
		}
		
		// Keep focus on input after sending (movement stays paused)
		setTimeout(() => {
			inputRef.current?.focus();
			// Re-pause movement input after refocusing
			if ((window as any).sendCustomMessage) {
				((window as any).sendCustomMessage as any)('movementInputControl', { enabled: false });
			}
		}, 50);
	};

	const handleInputFocus = () => {
		isInputFocusedRef.current = true;
		// Pause movement input when input gets focus
		if ((window as any).sendCustomMessage) {
			((window as any).sendCustomMessage as any)('movementInputControl', { enabled: false });
		}
	};

	const handleInputBlur = () => {
		isInputFocusedRef.current = false;
		// Resume movement input when input loses focus (unless chat is closing)
		if (open && (window as any).sendCustomMessage) {
			((window as any).sendCustomMessage as any)('movementInputControl', { enabled: true });
		}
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
				<div 
					ref={chatPanelRef}
					className="chat-panel"
					onKeyDown={(e) => {
						// Stop propagation to prevent WebRTC from capturing keyboard events
						if (inputRef.current && document.activeElement === inputRef.current) {
							// Allow normal input handling, but prevent WebRTC from getting it
							e.stopPropagation();
						}
					}}
					onKeyUp={(e) => {
						if (inputRef.current && document.activeElement === inputRef.current) {
							e.stopPropagation();
						}
					}}
				>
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
					<form
						className="chat-input"
						onSubmit={(e) => {
							e.preventDefault();
							// Prevent WebRTC from capturing the submit Enter event
							// by stopping native propagation as early as possible
							// @ts-ignore
							e.nativeEvent?.stopImmediatePropagation?.();
							e.stopPropagation();
							send();
						}}
					>
						<input
							ref={inputRef}
							type="text"
							value={input}
							onChange={(e) => {
								console.log('Input onChange:', e.target.value);
								setInput(e.target.value);
							}}
							placeholder="Ask me to guide you... (Press Enter to send)"
							onKeyDownCapture={(e) => {
								// Stop at native level first if available
								// @ts-ignore
								e.nativeEvent?.stopImmediatePropagation?.();
								e.stopPropagation();
							}}
							onClick={(e) => {
								console.log('Input clicked, focusing...');
								inputRef.current?.focus();
							}}
							onKeyUpCapture={(e) => {
								// @ts-ignore
								e.nativeEvent?.stopImmediatePropagation?.();
								e.stopPropagation();
							}}
							onFocus={handleInputFocus}
							onBlur={handleInputBlur}
						/>
						<button 
							type="submit"
							onMouseDown={(e) => {
								// Prevent input from losing focus when clicking Send button
								e.preventDefault();
							}}
						>
							Send
						</button>
					</form>
				</div>
			)}
		</div>
	);
};

export default ChatWidget;


