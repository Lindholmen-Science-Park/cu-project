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
import { defineConfig } from "vite";
import { resolve } from "path";

import { viteExternalsPlugin } from 'vite-plugin-externals';
import cesium from 'vite-plugin-cesium';
import react from "@vitejs/plugin-react";
// https://vitejs.dev/config/
export default defineConfig({
    plugins: [
        react(),
        cesium(),
        viteExternalsPlugin({
            GFN: 'GFN'
        }),
    ],
    envDir: resolve(__dirname, '..'),
    envPrefix: ['VITE_', 'CESIUM_'],
    resolve: {
        alias: {
            '@icons': resolve(__dirname, 'src/icons'),
            '@kit-avatars': resolve(__dirname, '../kit-app-template-main/source/data/Assets/Avatars'),
        },
    },
    server: {
        host: true,
        fs: {
            allow: ['.', '../kit-app-template-main/source/data'],
        },
        // Office supervised demo: single-viewer claim API in watch-kit-invalid-state.ps1
        proxy: {
            '/api/viewer-slot': {
                target: 'http://127.0.0.1:5174',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/api/, ''),
            },
        },
    },
    // Default entry is index.html only. Do not add visual-test.html as a second
    // Rollup input: it is a legacy harness (visual-ui-capture.mdc) and a second
    // entry splits StreamOnlyWindow into a shared chunk, which makes
    // contexts/index.ts re-exports warn as circular across chunks.
});
