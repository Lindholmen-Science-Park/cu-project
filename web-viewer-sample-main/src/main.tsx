/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */

import './i18n';
import React from 'react';
import ReactDOM from 'react-dom/client';
import { App } from './app/App.tsx';
import './app/index.css';

// Global console filter for verbose streaming library messages
const ENABLE_CONSOLE_FILTERING = true; // Set to false to see all messages

if (ENABLE_CONSOLE_FILTERING) {
  const originalConsoleLog = console.log;
  const originalConsoleInfo = console.info;

  const shouldFilterNvstLibraryMessage = (text: string): boolean => {
    if (text.includes('"type":"info","title":"unknown","status":100')) return true;
    if (text.includes('"detail":"{') && text.includes('}##[')) return true;
    if (text.includes('"detail":"{') && text.includes('}","request":"message"')) return true;
    // Per-frame / per-message NVST data-channel chatter
    if (text.includes('Message successfully recieved from stream')) return true;
    if (text.includes('Message sent to the stream')) return true;
    if (text.includes('Config message successfully recieved from stream')) return true;
  // Movement outbound messages (high frequency)
    if (
      text.includes('"type":"info","title":"inProgress","status":100') &&
      text.includes('"detail":"Custom message being sent to the stream"') &&
      text.includes('"event_type":"movement"')
    ) {
      return true;
    }
    return false;
  };

  const shouldFilterMessage = (args: unknown[]): boolean => {
    return args.some((arg) => {
      if (typeof arg === 'string') {
        return shouldFilterNvstLibraryMessage(arg);
      }
      if (typeof arg === 'object' && arg !== null) {
        return shouldFilterNvstLibraryMessage(JSON.stringify(arg));
      }
      return false;
    });
  };

  console.log = (...args: unknown[]) => {
    if (!shouldFilterMessage(args)) {
      originalConsoleLog(...args);
    }
  };

  console.info = (...args: unknown[]) => {
    if (!shouldFilterMessage(args)) {
      originalConsoleInfo(...args);
    }
  };
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
