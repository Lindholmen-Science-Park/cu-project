import React, { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import '../features/cu/CUControls.css';
import '../features/streaming/DarkMode.css';
import '../features/streaming/StreamOnlyWindow.css';
import './visual-test.css';
import { parseVisualTestQuery, runVisualTestAnchorAction } from './visualTestConfig';
import { renderVisualTestView } from './visualTestViews';

function markVisualTestReady() {
    document.documentElement.setAttribute('data-visual-test-ready', 'true');
}

const VisualTestApp: React.FC = () => {
    const config = parseVisualTestQuery();
    const { i18n } = useTranslation();

    useEffect(() => {
        document.documentElement.style.setProperty('--visual-test-width', `${config.width}px`);
        document.documentElement.style.setProperty('--visual-test-height', `${config.height}px`);
        document.documentElement.setAttribute('data-theme', config.theme);
    }, [config.theme, config.width, config.height]);

    useEffect(() => {
        const lang = config.lang;
        if (i18n.language.split('-')[0] !== lang) {
            void i18n.changeLanguage(lang);
        }
    }, [config.lang, i18n]);

    useEffect(() => {
        document.documentElement.removeAttribute('data-visual-test-ready');

        const needsAnchorAction = runVisualTestAnchorAction(config.view, config.anchor);
        const delayMs = needsAnchorAction ? 950 : 350;

        const timer = window.setTimeout(markVisualTestReady, delayMs);
        return () => window.clearTimeout(timer);
    }, [config.view, config.anchor]);

    return (
        <div className="visual-test-root" data-visual-view={config.view} data-visual-anchor={config.anchor ?? ''}>
            <div className="visual-test-stream-placeholder" aria-hidden="true" />
            <div className="visual-test-ui-layer">{renderVisualTestView(config.view)}</div>
        </div>
    );
};

export default VisualTestApp;
