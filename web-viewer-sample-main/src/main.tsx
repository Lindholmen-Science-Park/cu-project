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

import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.tsx";
import "./index.css";

// Global console filter for verbose streaming library messages
const ENABLE_CONSOLE_FILTERING = true; // Set to false to see all messages

if (ENABLE_CONSOLE_FILTERING) {
    const originalConsoleLog = console.log;
    console.log = (...args: any[]) => {
        // Check if any argument contains verbose streaming library patterns
        const shouldFilter = args.some(arg => {
            if (typeof arg === 'string') {
                return arg.includes('"type":"info","title":"unknown","status":100') ||
                       (arg.includes('"detail":"{') && arg.includes('}##[')) ||
                       arg.includes('"detail":"{') && arg.includes('}","request":"message"');
            }
            if (typeof arg === 'object' && arg !== null) {
                const str = JSON.stringify(arg);
                return str.includes('"type":"info","title":"unknown","status":100') ||
                       (str.includes('"detail":"{') && str.includes('}##[')) ||
                       (str.includes('"detail":"{') && str.includes('}","request":"message"'));
            }
            return false;
        });
        
        // Only log if it doesn't match the verbose patterns
        if (!shouldFilter) {
            originalConsoleLog.apply(console, args);
        }
    };
}

ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
        <App />
    </React.StrictMode>
);
