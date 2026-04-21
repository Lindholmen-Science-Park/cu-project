import React from 'react';
import { useTranslation } from 'react-i18next';
import { useStream } from '../contexts';

const SceneLoadingOverlay: React.FC = () => {
    const stream = useStream();
    const { t } = useTranslation();

    if (!stream.sceneLoading) return null;

    const message = stream.loadingPhase.message;
    const phase = stream.loadingPhase.phase;
    const onRerequestStatus = stream.handleRerequestSceneStatus;

    return (
    <div style={{
        position: 'absolute',
        top: 0, left: 0, right: 0, bottom: 0,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems: 'center',
        backgroundColor: '#000000',
        color: '#ffffff',
        zIndex: 1000,
    }}>
        <div
            className="essential-motion"
            role="progressbar"
            aria-label={message || t('loading.loadingScene')}
            style={{
                width: '48px',
                height: '48px',
                border: '4px solid rgba(255,255,255,0.25)',
                borderTop: '4px solid #76b900',
                borderRadius: '50%',
                animation: 'spin 1s linear infinite',
                marginBottom: '16px',
            }}
        />
        <div style={{
            fontSize: '16px',
            fontWeight: 500,
            textAlign: 'center',
            marginBottom: message.includes('longer than expected') ? 12 : 0,
        }}>
            {message || t('loading.loadingScene')}
        </div>
        {(message.includes('longer than expected') || phase === 'waiting') && (
            <button
                type="button"
                onClick={onRerequestStatus}
                style={{
                    marginTop: 12,
                    padding: '8px 16px',
                    backgroundColor: '#76b900',
                    color: '#000',
                    border: 'none',
                    borderRadius: 4,
                    fontSize: 14,
                    fontWeight: 600,
                    cursor: 'pointer',
                }}
            >
                {t('loading.reRequestStatus')}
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

export default SceneLoadingOverlay;
