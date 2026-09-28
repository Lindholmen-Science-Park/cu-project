import { useCallback, useState } from 'react';
import { sendMessage } from '../../messaging';

export type NodePlannerToolMode = 'select' | 'add_node' | 'connect' | 'move';

export interface NodePlannerConnection {
    id: string;
    cost: number;
    type: string;
    wheelchair_accessible: boolean;
}

export interface NodePlannerNode {
    id: string;
    kind: string;
    pos?: number[];
    section?: string;
    enabled?: boolean;
    connections?: NodePlannerConnection[];
    selectedConnection?: NodePlannerConnection;
}

export interface NodePlannerState {
    toolMode: NodePlannerToolMode;
    connectFromId: string | null;
    moveFromId: string | null;
    selectedId: string | null;
    selectedConnectionTarget: string | null;
    selectedNode: NodePlannerNode | null;
    nodeCount: number;
    createDraftPos: number[] | null;
    statusMessage: string;
    dirty: boolean;
}

const EMPTY_STATE: NodePlannerState = {
    toolMode: 'select',
    connectFromId: null,
    moveFromId: null,
    selectedId: null,
    selectedConnectionTarget: null,
    selectedNode: null,
    nodeCount: 0,
    createDraftPos: null,
    statusMessage: '',
    dirty: false,
};

function sendOverlayVisible(visible: boolean) {
    try {
        sendMessage('navigationGraphShow', { visible });
    } catch { /* noop */ }
}

export function useNodePlanner() {
    const [nodePlannerOpen, setNodePlannerOpen] = useState(false);
    const [navigationGraphOverlayVisible, setNavigationGraphOverlayVisible] = useState(false);
    const [plannerState, setPlannerState] = useState<NodePlannerState>(EMPTY_STATE);

    const openNodePlanner = useCallback(() => {
        setNodePlannerOpen(true);
        setNavigationGraphOverlayVisible(true);
        sendOverlayVisible(true);
    }, []);

    const closeNodePlanner = useCallback(() => {
        setNodePlannerOpen(false);
        setNavigationGraphOverlayVisible(false);
        sendOverlayVisible(false);
        try {
            sendMessage('nodePlannerClearCreate', {});
        } catch { /* noop */ }
    }, []);

    const setToolMode = useCallback((mode: NodePlannerToolMode) => {
        try {
            sendMessage('nodePlannerToolMode', { mode });
        } catch { /* noop */ }
    }, []);

    const selectNode = useCallback((nodeId: string | null, connectionTarget?: string | null) => {
        try {
            sendMessage('nodePlannerSelect', {
                nodeId,
                connectionTarget: connectionTarget ?? null,
            });
        } catch { /* noop */ }
    }, []);

    const updateNode = useCallback((nodeId: string, fields: Record<string, unknown>) => {
        try {
            sendMessage('nodePlannerUpdateNode', { nodeId, fields });
        } catch { /* noop */ }
    }, []);

    const nudgeNodePosition = useCallback((nodeId: string, dx: number, dy: number, dz: number) => {
        try {
            sendMessage('nodePlannerNudgeNode', { nodeId, dx, dy, dz });
        } catch { /* noop */ }
    }, []);

    const updateConnection = useCallback(
        (fromId: string, toId: string, fields: Record<string, unknown>) => {
            try {
                sendMessage('nodePlannerUpdateConnection', { fromId, toId, fields });
            } catch { /* noop */ }
        },
        [],
    );

    const connectNodes = useCallback(
        (fromId: string, toId: string, fields?: Record<string, unknown>) => {
            try {
                sendMessage('nodePlannerConnect', {
                    fromId,
                    toId,
                    cost: fields?.cost ?? 1.0,
                    type: fields?.type ?? 'walk',
                    wheelchair_accessible: fields?.wheelchair_accessible ?? true,
                });
            } catch { /* noop */ }
        },
        [],
    );

    const disconnectNodes = useCallback((fromId: string, toId: string) => {
        try {
            sendMessage('nodePlannerDisconnect', { fromId, toId });
        } catch { /* noop */ }
    }, []);

    const deleteNode = useCallback((nodeId: string) => {
        try {
            sendMessage('nodePlannerDeleteNode', { nodeId });
        } catch { /* noop */ }
    }, []);

    const saveGraph = useCallback(() => {
        try {
            sendMessage('nodePlannerSave', {});
        } catch { /* noop */ }
    }, []);

    const reloadGraph = useCallback(() => {
        try {
            sendMessage('nodePlannerReload', {});
        } catch { /* noop */ }
    }, []);

    const createNode = useCallback(
        (fields: { kind: string; section?: string; nodeId?: string; pos?: number[] }) => {
            try {
                sendMessage('nodePlannerAddNode', fields);
            } catch { /* noop */ }
        },
        [],
    );

    const cancelConnect = useCallback(() => {
        try {
            sendMessage('nodePlannerCancelConnect', {});
        } catch { /* noop */ }
    }, []);

    const cancelMove = useCallback(() => {
        try {
            sendMessage('nodePlannerCancelMove', {});
        } catch { /* noop */ }
    }, []);

    const clearCreateDraft = useCallback(() => {
        try {
            sendMessage('nodePlannerClearCreate', {});
        } catch { /* noop */ }
    }, []);

    const applyPlannerStateFromKit = useCallback((payload: Record<string, unknown>) => {
        const draft = payload.createDraftPos;
        setPlannerState({
            toolMode: (payload.toolMode as NodePlannerToolMode) || 'select',
            connectFromId: (payload.connectFromId as string) || null,
            moveFromId: (payload.moveFromId as string) || null,
            selectedId: (payload.selectedId as string) || null,
            selectedConnectionTarget: (payload.selectedConnectionTarget as string) || null,
            selectedNode: (payload.selectedNode as NodePlannerNode) || null,
            nodeCount: Number(payload.nodeCount) || 0,
            createDraftPos: Array.isArray(draft) && draft.length >= 3 ? draft as number[] : null,
            statusMessage: String(payload.statusMessage || ''),
            dirty: Boolean(payload.dirty),
        });
    }, []);

    return {
        nodePlannerOpen,
        openNodePlanner,
        closeNodePlanner,
        navigationGraphOverlayVisible,
        setNavigationGraphOverlayVisible,
        plannerState,
        applyPlannerStateFromKit,
        setToolMode,
        selectNode,
        updateNode,
        nudgeNodePosition,
        updateConnection,
        connectNodes,
        disconnectNodes,
        deleteNode,
        saveGraph,
        reloadGraph,
        createNode,
        cancelConnect,
        cancelMove,
        clearCreateDraft,
    };
}
