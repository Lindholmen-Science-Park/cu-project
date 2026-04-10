import React from 'react';
import { useControl } from '../contexts';

const TriggerZoneToast: React.FC = () => {
    const ctrl = useControl();
    const n = ctrl.triggerZoneNotification;
    if (!n) return null;

    const { message, zoneType } = n;
    const onDismiss = () => ctrl.setTriggerZoneNotification(null);

    return (
    <>
        <div style={{
            position: 'absolute',
            bottom: 40,
            left: '50%',
            transform: 'translateX(-50%)',
            backgroundColor: 'rgba(0, 0, 0, 0.85)',
            color: '#fff',
            padding: '14px 28px',
            borderRadius: 12,
            fontSize: 16,
            fontWeight: 500,
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            zIndex: 2000,
            backdropFilter: 'blur(8px)',
            border: '1px solid rgba(118, 185, 0, 0.4)',
            boxShadow: '0 4px 24px rgba(0,0,0,0.5)',
            animation: 'triggerZoneToastIn 0.3s ease-out',
            pointerEvents: 'auto',
            maxWidth: '90vw',
        }}>
            <span style={{ fontSize: 22, lineHeight: 1 }}>
                {zoneType === 'navigation_arrival' ? '\u2714' : '\u26A0'}
            </span>
            <span>{message}</span>
            <button
                onClick={onDismiss}
                style={{
                    background: 'none',
                    border: 'none',
                    color: 'rgba(255,255,255,0.6)',
                    fontSize: 18,
                    cursor: 'pointer',
                    padding: '0 0 0 8px',
                    lineHeight: 1,
                }}
            >{'\u2715'}</button>
        </div>
        <style>{`
            @keyframes triggerZoneToastIn {
                from { opacity: 0; transform: translateX(-50%) translateY(20px); }
                to   { opacity: 1; transform: translateX(-50%) translateY(0); }
            }
        `}</style>
    </>
    );
};

export default TriggerZoneToast;
