/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

import React, { useEffect, useRef, useState } from 'react';
import './ChatWidget.css';
import { beginViewTransition } from '../streaming/viewTransition';

interface ChatMessage {
	role: 'user' | 'assistant' | 'system';
	text: string;
	id?: string;
	poiId?: string;
	spawnpointName?: string;
	suggestedAction?: string;
	action?: {
		actionId: string;
		tool: string;
		arguments: any;
	};
}

interface ChatWidgetProps {
	isActive: boolean;
	onCustomEvent?: (event: any) => void;
}

const DEFAULT_WELCOME = "I'm a tour guide for Gothenburg. I can help you explore locations like Gothia Towers, Skandinavium, or the Art Museum. What would you like to see?";

const ChatWidget: React.FC<ChatWidgetProps> = ({ isActive, onCustomEvent }) => {
	const [open, setOpen] = useState(false);
	const [messages, setMessages] = useState<ChatMessage[]>([]);
	const [input, setInput] = useState('');
	const [typing, setTyping] = useState(false);
	const sessionIdRef = useRef<string>(`sess_${Math.random().toString(36).slice(2)}`);
	const inputRef = useRef<HTMLInputElement>(null);
	const chatPanelRef = useRef<HTMLDivElement>(null);
	const chatBodyRef = useRef<HTMLDivElement>(null);
	const isInputFocusedRef = useRef<boolean>(false);

	// Show default welcome message when user first opens the chat (matches Kit ai_service default)
	useEffect(() => {
		if (open && messages.length === 0) {
			setMessages([{ role: 'assistant', text: DEFAULT_WELCOME }]);
		}
	}, [open, messages.length]);

	useEffect(() => {
		const onToggle = () => setOpen(prev => !prev);
		const handleCustomEvent = (evt: any) => {
			try {
				if (!evt || !evt.event_type) return;

				const chatEventTypes = ['ai.chat.typing', 'ai.chat.done', 'ai.chat.response', 'ai.action.suggestion'];
				if (!chatEventTypes.includes(evt.event_type)) return;

				console.log('ChatWidget received custom event:', evt.event_type, evt);
				
				if (evt.event_type === 'ai.chat.typing') {
					setTyping(true);
				} else if (evt.event_type === 'ai.chat.done') {
					setTyping(false);
				} else if (evt.event_type === 'ai.chat.response') {
					setTyping(false);
					const text = evt.payload?.text ?? evt.text ?? '';
					if (!text) return;
					console.log('Adding assistant message:', text);
					const poiId = evt.payload?.poiId ?? evt.poiId;
					const spawnpointName = evt.payload?.spawnpointName ?? evt.spawnpointName;
					const suggestedAction = evt.payload?.suggestedAction ?? evt.suggestedAction;
					setMessages(prev => [...prev, { role: 'assistant', text, poiId, spawnpointName, suggestedAction }]);
				} else if (evt.event_type === 'ai.action.suggestion') {
					const text = evt.payload?.text ?? evt.text ?? 'The assistant suggests an action.';
					const actionId = evt.payload?.actionId ?? evt.actionId;
					const tool = evt.payload?.tool ?? evt.tool;
					const args = evt.payload?.arguments ?? evt.arguments;
					console.log('Adding action suggestion:', { text, actionId, tool, args });
					setMessages(prev => [...prev, { role: 'assistant', text, action: { actionId, tool, arguments: args } }]);
				}
			} catch (error) {
				console.error('Error handling custom event:', error);
			}
		};

		window.addEventListener('toggleChat', onToggle as any);
		// Register custom event handler if provided (Events 2.0 in Omniverse 109.0.2)
		if (onCustomEvent) {
			onCustomEvent(handleCustomEvent);
		}
		return () => {
			window.removeEventListener('toggleChat', onToggle as any);
		};
	}, [onCustomEvent]);

	// Auto-focus input when chat opens and send pause message
	useEffect(() => {
		if (open && inputRef.current) {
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

	// Auto-scroll chat to bottom when messages or typing indicator change
	useEffect(() => {
		if (!open) return;
		const el = chatBodyRef.current;
		if (!el) return;
		// Defer to next frame to ensure DOM has rendered new nodes
		requestAnimationFrame(() => {
			try {
				el.scrollTop = el.scrollHeight;
			} catch {}
		});
	}, [messages, typing, open]);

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
		// Immediately show typing indicator for better UX
		setTyping(true);
		setInput('');
		
		// Send chat request message via HTTP bridge (window.sendCustomMessage)
		try {
			if ((window as any).sendCustomMessage) {
				// Use sendCustomMessage wrapper
				((window as any).sendCustomMessage as any)('ai.chat.request', { 
					text, 
					sessionId: sessionIdRef.current 
				});
			} else {
				console.error('✗ sendCustomMessage is not available!');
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

	// Handle CTA (Yes/No) to avoid repeating prompts
	const handleMoveYes = (index: number, m: ChatMessage) => {
		// Dismiss CTA for this message
		setMessages(prev => {
			const next = [...prev];
			const original = next[index];
			if (original) {
				next[index] = { ...original, suggestedAction: undefined, spawnpointName: undefined };
			}
			return next;
		});
		// Notify backend that user accepted navigation and then request teleport
		try {
			const fallbackSpawn = m.spawnpointName || (m.poiId ? `spawnpoint_${m.poiId}` : undefined);
			console.log('[Chat] YES clicked → sending acceptance + teleport', { poiId: m.poiId, spawnpointName: m.spawnpointName, fallbackSpawn });
			if ((window as any).sendCustomMessage) {
				beginViewTransition({
					target: 'firstPerson',
					message: 'Teleporting\u2026',
					onFadeOutComplete: () => {
						((window as any).sendCustomMessage as any)('chat.moveAccepted', {
							poiId: m.poiId,
							spawnpointName: fallbackSpawn,
						});
						((window as any).sendCustomMessage as any)('chat.moveToSpawnpoint', {
							spawnpointName: fallbackSpawn,
							poiId: m.poiId,
						});
						((window as any).sendCustomMessage as any)('teleportToSpawnpoint', {
							spawnpointName: fallbackSpawn,
							poiId: m.poiId,
						});
					},
				});
			}
		} catch (e) {
			console.warn('Failed to emit move acceptance/teleport', e);
		}
	};

	const handleMoveNo = (index: number) => {
		// Dismiss CTA for this message and add a single acknowledgement
		setMessages(prev => {
			const next = [...prev];
			const original = next[index];
			if (original) {
				next[index] = { ...original, suggestedAction: undefined, spawnpointName: undefined };
			}
			return [...next, { role: 'assistant', text: "Okay — just say the word if you'd like to go." }];
		});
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
					<div className="chat-header">
						<span>Virtual Tour Guide</span>
						<button 
							className="chat-close-btn"
							onClick={() => setOpen(false)}
							aria-label="Close chat"
						>
							×
						</button>
					</div>
					<div className="chat-body" ref={chatBodyRef}>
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
						{/* CTA below each associated assistant message on its own row */}
						{messages.map((m, i) => (
							(m.role === 'assistant' && m.suggestedAction === 'moveToLocation' && m.spawnpointName) ? (
								<div key={`cta-${i}`} className="cta-block">
									<div className="cta-question">Do you want me to take you there?</div>
									<div className="cta-buttons">
										<button
											className="cta-btn cta-yes"
											onClick={() => handleMoveYes(i, m)}
										>
											Yes
										</button>
										<button
											className="cta-btn cta-no"
											onClick={() => handleMoveNo(i)}
										>
											No
										</button>
									</div>
								</div>
							) : null
						))}
						{/* Typing indicator */}
						{typing && (
							<div className="msg assistant">
								<div className="bubble typing-bubble">
									<div className="typing-dots">
										<span className="dot"></span>
										<span className="dot"></span>
										<span className="dot"></span>
									</div>
								</div>
							</div>
						)}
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
							onKeyDownCapture={(_e) => {
								// Stop at native level first if available
								// @ts-ignore
								_e.nativeEvent?.stopImmediatePropagation?.();
								_e.stopPropagation();
							}}
							onClick={() => {
								console.log('Input clicked, focusing...');
								inputRef.current?.focus();
							}}
							onKeyUpCapture={(_e) => {
								// @ts-ignore
								_e.nativeEvent?.stopImmediatePropagation?.();
								_e.stopPropagation();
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



