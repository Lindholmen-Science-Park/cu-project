import React from 'react';
import ExportShareModal, { type ExportShareModalProps } from './ExportShareModal';

export type ExportSettingsModalProps = Omit<ExportShareModalProps, 'variant'>;

const ExportSettingsModal: React.FC<ExportSettingsModalProps> = (props) => (
    <ExportShareModal variant="settings" {...props} />
);

export default ExportSettingsModal;
