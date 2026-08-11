import React from 'react';
import QuickLoadingOverlay, { type QuickLoadingOverlayProps } from './QuickLoadingOverlay';

export type PanelQuickLoadingOverlayProps = Omit<QuickLoadingOverlayProps, 'stackAbovePanels'>;

/**
 * Fullscreen quick loader portaled above CU search panels (toilet / quiet / seat).
 */
const PanelQuickLoadingOverlay: React.FC<PanelQuickLoadingOverlayProps> = (props) => (
    <QuickLoadingOverlay {...props} stackAbovePanels />
);

export default PanelQuickLoadingOverlay;
