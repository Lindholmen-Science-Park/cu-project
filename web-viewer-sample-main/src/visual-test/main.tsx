import '../i18n';
import React from 'react';
import ReactDOM from 'react-dom/client';
import VisualTestProviders from './VisualTestProviders';
import VisualTestApp from './VisualTestApp';
import './visual-test.css';

document.documentElement.classList.add('visual-test-page');

ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
        <VisualTestProviders>
            <VisualTestApp />
        </VisualTestProviders>
    </React.StrictMode>,
);
