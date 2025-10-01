import React, { useState, useEffect } from 'react';

interface TeleportData {
  ui_type: string;
  display_name: string;
  message: string;
  target_location: string;
  target_position: [number, number, number];
  target_rotation: [number, number, number];
  buttons: Array<{
    text: string;
    action: string;
    style: string;
  }>;
  requires_confirmation: boolean;
}

export const TeleportHandler: React.FC = () => {
  const [currentTeleport, setCurrentTeleport] = useState<TeleportData | null>(null);
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    const handleInteraction = (event: CustomEvent) => {
      const data = event.detail.payload;
      if (data.ui_type === 'teleport') {
        setCurrentTeleport(data);
        setIsVisible(true);
      }
    };

    window.addEventListener('playerInteractionEvent', handleInteraction as EventListener);
    return () => window.removeEventListener('playerInteractionEvent', handleInteraction as EventListener);
  }, []);

  const handleButtonClick = (action: string) => {
    switch (action) {
      case 'teleport':
        if (currentTeleport) {
          // Send teleport confirmation to the backend
          window.dispatchEvent(new CustomEvent('teleportConfirmation', {
            detail: {
              target_position: currentTeleport.target_position,
              target_rotation: currentTeleport.target_rotation
            }
          }));
          setIsVisible(false);
          setCurrentTeleport(null);
        }
        break;
      case 'cancel':
        setIsVisible(false);
        setCurrentTeleport(null);
        break;
    }
  };

  if (!isVisible || !currentTeleport) return null;

  return (
    <div className="teleport-overlay">
      <div className="teleport-modal">
        <div className="teleport-header">
          <h3>{currentTeleport.display_name}</h3>
        </div>
        
        <div className="teleport-content">
          <p className="teleport-message">{currentTeleport.message}</p>
          <div className="teleport-details">
            <p><strong>Destination:</strong> {currentTeleport.target_location}</p>
            <p><strong>Position:</strong> ({currentTeleport.target_position.join(', ')})</p>
          </div>
        </div>
        
        <div className="teleport-buttons">
          {currentTeleport.buttons.map((button, index) => (
            <button
              key={index}
              className={`teleport-btn teleport-btn-${button.style}`}
              onClick={() => handleButtonClick(button.action)}
            >
              {button.text}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
