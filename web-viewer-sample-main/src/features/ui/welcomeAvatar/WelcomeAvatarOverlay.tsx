import React, { useState } from 'react';
import './WelcomeAvatarOverlay.css';

const avatarModules: Record<string, string> = {};
const rawModules = import.meta.glob(
    '@kit-avatars/*.{png,jpg,webp}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawModules)) {
    const filename = path.split('/').pop();
    if (filename) avatarModules[filename] = url as string;
}

interface WelcomeAvatarOverlayProps {
    avatarImage?: string;
    message?: string;
    onDismiss?: () => void;
}

const WelcomeAvatarOverlay: React.FC<WelcomeAvatarOverlayProps> = ({
    avatarImage = 'red_wave.png',
    message = 'Choose where to start!',
    onDismiss,
}) => {
    const [dismissed, setDismissed] = useState(false);

    const imgUrl = avatarModules[avatarImage];

    if (dismissed) return null;

    const handleDismiss = () => {
        setDismissed(true);
        onDismiss?.();
    };

    return (
        <div className="welcome-avatar-root">
            <div className="welcome-avatar-wrapper">
                <div className="welcome-avatar-bubble">
                    <p className="welcome-avatar-bubble-text">{message}</p>
                    <div className="welcome-avatar-bubble-actions">
                        <button
                            className="welcome-avatar-bubble-btn"
                            title="Listen"
                            aria-label="Listen"
                        >
                            &#x1F50A;
                        </button>
                        <button
                            className="welcome-avatar-bubble-btn close"
                            title="Dismiss"
                            aria-label="Dismiss"
                            onClick={handleDismiss}
                        >
                            &times;
                        </button>
                    </div>
                </div>
                {imgUrl && (
                    <img
                        className="welcome-avatar-image"
                        src={imgUrl}
                        alt="Welcome avatar"
                    />
                )}
            </div>
        </div>
    );
};

export default WelcomeAvatarOverlay;
