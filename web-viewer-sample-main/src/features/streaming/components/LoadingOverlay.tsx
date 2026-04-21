import React from 'react';
import { useTranslation } from 'react-i18next';
import { useStream } from '../contexts';

const LoadingOverlay: React.FC = () => {
    const stream = useStream();
    const { t } = useTranslation();

    if (stream.streamReady) return null;

    const showRetry = stream.loadingText.includes('timeout') || stream.loadingText.includes('failed');
    const onRetry = () => stream.retryConnection();

    return (
    <div style={{
        position: 'absolute',
        top: 0, left: 0, right: 0, bottom: 0,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems: 'center',
        backgroundColor: '#1a1a1a',
        color: '#ffffff',
        zIndex: 1000,
    }}>
        <div
            className="essential-motion"
            role="progressbar"
            aria-label={stream.loadingText}
            style={{
                width: '50px',
                height: '50px',
                border: '4px solid #333',
                borderTop: '4px solid #76b900',
                borderRadius: '50%',
                animation: 'spin 1s linear infinite',
                marginBottom: '20px',
            }}
        />
        <div style={{
            fontSize: '18px',
            fontWeight: '500',
            textAlign: 'center',
            marginBottom: '20px',
        }}>
            {stream.loadingText}
        </div>
        {showRetry && (
            <button
                onClick={onRetry}
                style={{
                    padding: '10px 20px',
                    backgroundColor: '#76b900',
                    color: 'white',
                    border: 'none',
                    borderRadius: '4px',
                    fontSize: '16px',
                    cursor: 'pointer',
                    fontWeight: '500',
                }}
            >
                {t('loading.retryConnection')}
            </button>
        )}
        <style>{`
            @keyframes spin {
                0% { transform: rotate(0deg); }
                100% { transform: rotate(360deg); }
            }
        `}</style>
    </div>
    );
};

export default LoadingOverlay;
