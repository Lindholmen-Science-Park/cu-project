import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigation } from '../../streaming/contexts';
import type { NodePlannerToolMode } from '../../streaming/hooks/navigationHandlers/useNodePlanner';
import AxisNudgeRow from './AxisNudgeRow';
import './NodePlannerWidget.css';

/** Same physical nudges as the old cm stage: ‹ = 1 cm, « = 10 cm. */
const POS_STEP = 0.01;
const POS_LARGE = 0.10;

const NODE_KINDS = [
    'outside',
    'corridor',
    'section_entrance',
    'main_entrance',
    'stair',
    'bowl',
    'transfer',
] as const;

const CONN_TYPES = ['walk', 'stair', 'transfer', 'wheelchair'] as const;

const TOOL_MODES: { id: NodePlannerToolMode; label: string }[] = [
    { id: 'select', label: 'Select' },
    { id: 'connect', label: 'Connect' },
    { id: 'move', label: 'Move' },
    { id: 'add_node', label: 'Create' },
];

const NodePlannerWidget: React.FC = () => {
    const nav = useNavigation();
    const {
        nodePlannerOpen,
        closeNodePlanner,
        plannerState,
        setToolMode,
        selectNode,
        updateNode,
        nudgeNodePosition,
        updateConnection,
        disconnectNodes,
        deleteNode,
        saveGraph,
        reloadGraph,
        createNode,
        cancelConnect,
        cancelMove,
        clearCreateDraft,
    } = nav;

    const toolMode = plannerState.toolMode;
    const selected = plannerState.selectedNode;
    const isCreateMode = toolMode === 'add_node';
    const isConnectMode = toolMode === 'connect';
    const isMoveMode = toolMode === 'move';
    const isSelectMode = toolMode === 'select';

    const [nodeKind, setNodeKind] = useState('corridor');
    const [nodeSection, setNodeSection] = useState('');
    const [nodeEnabled, setNodeEnabled] = useState(true);
    const [newNodeId, setNewNodeId] = useState('');
    const [posX, setPosX] = useState('');
    const [posY, setPosY] = useState('');
    const [posZ, setPosZ] = useState('');
    const [connCost, setConnCost] = useState('1');
    const [connType, setConnType] = useState<string>('walk');
    const [connWheelchair, setConnWheelchair] = useState(true);
    const [pos, setPos] = useState({ x: 16, y: 120 });
    const [dragging, setDragging] = useState(false);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });
    const wasCreateModeRef = useRef(false);

    useEffect(() => {
        if (!selected || isCreateMode) return;
        setNodeKind(selected.kind || 'corridor');
        setNodeSection(selected.section || '');
        setNodeEnabled(selected.enabled !== false);
        const sc = selected.selectedConnection;
        if (sc) {
            setConnCost(String(sc.cost ?? 1));
            setConnType(sc.type || 'walk');
            setConnWheelchair(sc.wheelchair_accessible !== false);
        }
    }, [selected?.id, selected?.selectedConnection?.id, isCreateMode]);

    useEffect(() => {
        if (!isCreateMode) return;
        const draft = plannerState.createDraftPos;
        if (!draft || draft.length < 3) return;
        setPosX(String(draft[0]));
        setPosY(String(draft[1]));
        setPosZ(String(draft[2]));
    }, [isCreateMode, plannerState.createDraftPos]);

    useEffect(() => {
        if (isCreateMode && !wasCreateModeRef.current) {
            setNewNodeId('');
            setNodeSection('');
            setNodeKind('corridor');
        }
        wasCreateModeRef.current = isCreateMode;
    }, [isCreateMode]);

    useEffect(() => {
        if (nodePlannerOpen || !isCreateMode) return;
        setNewNodeId('');
        setNodeSection('');
        setNodeKind('corridor');
    }, [nodePlannerOpen, isCreateMode]);

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: PointerEvent) => {
            const { mouseX, mouseY, posX: startX, posY: startY } = dragStartRef.current;
            setPos({ x: startX + (e.clientX - mouseX), y: startY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
        return () => {
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
        };
    }, [dragging]);

    const onHeaderPointerDown = useCallback((e: React.PointerEvent) => {
        if ((e.target as HTMLElement).closest('button')) return;
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    }, [pos.x, pos.y]);

    const handlePositionNudge = useCallback((dx: number, dy: number, dz: number) => {
        if (!selected?.id) return;
        nudgeNodePosition(selected.id, dx, dy, dz);
    }, [selected?.id, nudgeNodePosition]);

    const selectedPos = selected?.pos || [0, 0, 0];
    const selectedPosX = Number(selectedPos[0]) || 0;
    const selectedPosY = Number(selectedPos[1]) || 0;
    const selectedPosZ = Number(selectedPos[2]) || 0;

    const applyConnectionFields = useCallback(() => {
        if (!selected?.id || !plannerState.selectedConnectionTarget) return;
        updateConnection(selected.id, plannerState.selectedConnectionTarget, {
            cost: parseFloat(connCost) || 1,
            type: connType,
            wheelchair_accessible: connWheelchair,
        });
    }, [
        selected?.id,
        plannerState.selectedConnectionTarget,
        connCost,
        connType,
        connWheelchair,
        updateConnection,
    ]);

    const submitCreateNode = useCallback(() => {
        const draft = plannerState.createDraftPos;
        if (!draft || draft.length < 3) return;
        const section = nodeSection.trim();
        createNode({
            kind: nodeKind,
            ...(section ? { section } : {}),
            nodeId: newNodeId.trim() || undefined,
            pos: draft,
        });
    }, [plannerState.createDraftPos, nodeKind, nodeSection, newNodeId, createNode]);

    if (!nodePlannerOpen) return null;

    return (
        <div className="node-planner-widget" style={{ left: pos.x, top: pos.y }}>
            <div
                className="node-planner-header"
                onPointerDown={onHeaderPointerDown}
                role="presentation"
            >
                <span className="node-planner-title">Node Planner</span>
                <button
                    type="button"
                    className="node-planner-close"
                    aria-label="Close Node Planner"
                    onClick={() => closeNodePlanner()}
                >
                    ×
                </button>
            </div>

            <div className="node-planner-btn-row node-planner-mode-row">
                {TOOL_MODES.map(({ id, label }) => (
                    <button
                        key={id}
                        type="button"
                        className={`node-planner-btn ${toolMode === id ? 'active' : ''}`}
                        onClick={() => setToolMode(id)}
                    >
                        {label}
                    </button>
                ))}
            </div>

            {plannerState.statusMessage && (
                <p className="node-planner-status" role="status">
                    {plannerState.statusMessage}
                </p>
            )}

            {isConnectMode && plannerState.connectFromId && (
                <div className="node-planner-connect-banner">
                    <strong>From:</strong> {plannerState.connectFromId}
                    <button type="button" className="node-planner-btn-inline" onClick={() => cancelConnect()}>
                        Cancel
                    </button>
                </div>
            )}

            {isMoveMode && plannerState.moveFromId && (
                <div className="node-planner-connect-banner">
                    <strong>Moving:</strong> {plannerState.moveFromId}
                    <button type="button" className="node-planner-btn-inline" onClick={() => cancelMove()}>
                        Cancel
                    </button>
                </div>
            )}

            <p className="node-planner-meta">
                {plannerState.nodeCount} nodes
                {isSelectMode && plannerState.selectedId ? ` · ${plannerState.selectedId}` : ''}
            </p>

            <div className="node-planner-btn-row">
                <button
                    type="button"
                    className={`node-planner-btn ${plannerState.dirty ? 'node-planner-btn-dirty' : ''}`}
                    onClick={() => saveGraph()}
                    title={
                        plannerState.dirty
                            ? 'Write unsaved edits to navigation_graph.json on disk'
                            : 'No unsaved changes'
                    }
                >
                    {plannerState.dirty ? 'Save graph *' : 'Save graph'}
                </button>
                <button
                    type="button"
                    className="node-planner-btn"
                    onClick={() => reloadGraph()}
                    title="Discard unsaved edits and reload from navigation_graph.json"
                >
                    Reload
                </button>
            </div>
            {plannerState.dirty && (
                <p className="node-planner-dirty-hint" role="status">
                    Unsaved changes — live in this session only until you click Save graph.
                </p>
            )}

            {isCreateMode && (
                <section className="node-planner-section">
                    <h3 className="node-planner-subtitle">New node</h3>
                    {!plannerState.createDraftPos ? (
                        <p className="node-planner-hint">
                            Click walkable ground in the stream to set the position, then fill in the fields below.
                        </p>
                    ) : (
                        <>
                            <p className="node-planner-hint">
                                Position set — adjust fields if needed, then click Create node. Use Save graph to persist.
                            </p>
                            <label className="node-planner-label" htmlFor="np-new-id">ID (optional)</label>
                            <input
                                id="np-new-id"
                                className="node-planner-input"
                                value={newNodeId}
                                onChange={(e) => setNewNodeId(e.target.value)}
                                placeholder="auto-generated if empty"
                            />
                            <label className="node-planner-label" htmlFor="np-new-kind">Kind</label>
                            <select
                                id="np-new-kind"
                                className="node-planner-select"
                                value={nodeKind}
                                onChange={(e) => setNodeKind(e.target.value)}
                            >
                                {NODE_KINDS.map((k) => (
                                    <option key={k} value={k}>{k}</option>
                                ))}
                            </select>
                            <label className="node-planner-label" htmlFor="np-new-section">Section (optional)</label>
                            <input
                                id="np-new-section"
                                className="node-planner-input"
                                value={nodeSection}
                                onChange={(e) => setNodeSection(e.target.value)}
                                placeholder="Leave empty for main entrances"
                            />
                            <span className="node-planner-label">Position (m)</span>
                            <div className="node-planner-row">
                                <input className="node-planner-input" aria-label="X" readOnly value={posX} />
                                <input className="node-planner-input" aria-label="Y" readOnly value={posY} />
                                <input className="node-planner-input" aria-label="Z" readOnly value={posZ} />
                            </div>
                            <div className="node-planner-btn-row">
                                <button
                                    type="button"
                                    className="node-planner-btn active"
                                    onClick={() => submitCreateNode()}
                                >
                                    Create node
                                </button>
                                <button
                                    type="button"
                                    className="node-planner-btn"
                                    onClick={() => clearCreateDraft()}
                                >
                                    Repick
                                </button>
                            </div>
                        </>
                    )}
                </section>
            )}

            {isSelectMode && selected && (
                <section className="node-planner-section">
                    <h3 className="node-planner-subtitle">Node</h3>
                    <label className="node-planner-label" htmlFor="np-node-id">ID</label>
                    <input id="np-node-id" className="node-planner-input" readOnly value={selected.id} />

                    <label className="node-planner-label" htmlFor="np-node-kind">Kind</label>
                    <select
                        id="np-node-kind"
                        className="node-planner-select"
                        value={nodeKind}
                        onChange={(e) => {
                            const v = e.target.value;
                            setNodeKind(v);
                            if (selected?.id) updateNode(selected.id, { kind: v });
                        }}
                    >
                        {NODE_KINDS.map((k) => (
                            <option key={k} value={k}>{k}</option>
                        ))}
                    </select>

                    <label className="node-planner-label" htmlFor="np-node-section">Section (optional)</label>
                    <input
                        id="np-node-section"
                        className="node-planner-input"
                        value={nodeSection}
                        placeholder="Leave empty for main entrances"
                        onChange={(e) => setNodeSection(e.target.value)}
                        onBlur={(e) => {
                            if (selected?.id) updateNode(selected.id, { section: e.target.value.trim() });
                        }}
                    />

                    <span className="node-planner-label">Position (m)</span>
                    <div className="node-planner-axis-group">
                        <AxisNudgeRow axis="x" value={selectedPosX} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={handlePositionNudge} />
                        <AxisNudgeRow axis="y" value={selectedPosY} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={handlePositionNudge} />
                        <AxisNudgeRow axis="z" value={selectedPosZ} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={handlePositionNudge} />
                    </div>

                    <label className="node-planner-label">
                        <input
                            type="checkbox"
                            checked={nodeEnabled}
                            onChange={(e) => {
                                const v = e.target.checked;
                                setNodeEnabled(v);
                                if (selected?.id) updateNode(selected.id, { enabled: v });
                            }}
                        />
                        {' '}Enabled
                    </label>

                    <button
                        type="button"
                        className="node-planner-btn node-planner-btn-danger"
                        onClick={() => deleteNode(selected.id)}
                    >
                        Delete node
                    </button>

                    <h3 className="node-planner-subtitle">Connections</h3>
                    <ul className="node-planner-conn-list">
                        {(selected.connections || []).map((c) => (
                            <li key={c.id}>
                                <button
                                    type="button"
                                    className={`node-planner-btn ${plannerState.selectedConnectionTarget === c.id ? 'active' : ''}`}
                                    onClick={() => selectNode(selected.id, c.id)}
                                >
                                    → {c.id} ({c.type}, {c.cost})
                                </button>
                            </li>
                        ))}
                    </ul>

                    {plannerState.selectedConnectionTarget && (
                        <>
                            <label className="node-planner-label" htmlFor="np-conn-cost">Cost</label>
                            <input
                                id="np-conn-cost"
                                type="number"
                                step="0.1"
                                className="node-planner-input"
                                value={connCost}
                                onChange={(e) => setConnCost(e.target.value)}
                            />
                            <label className="node-planner-label" htmlFor="np-conn-type">Type</label>
                            <select
                                id="np-conn-type"
                                className="node-planner-select"
                                value={connType}
                                onChange={(e) => setConnType(e.target.value)}
                            >
                                {CONN_TYPES.map((t) => (
                                    <option key={t} value={t}>{t}</option>
                                ))}
                            </select>
                            <label className="node-planner-label">
                                <input
                                    type="checkbox"
                                    checked={connWheelchair}
                                    onChange={(e) => setConnWheelchair(e.target.checked)}
                                />
                                {' '}Wheelchair accessible
                            </label>
                            <button type="button" className="node-planner-btn" onClick={() => applyConnectionFields()}>
                                Apply connection
                            </button>
                            <button
                                type="button"
                                className="node-planner-btn"
                                onClick={() => disconnectNodes(selected.id, plannerState.selectedConnectionTarget!)}
                            >
                                Remove link (both ways)
                            </button>
                            <button
                                type="button"
                                className="node-planner-btn"
                                onClick={() => selectNode(plannerState.selectedConnectionTarget)}
                            >
                                Go to target node
                            </button>
                        </>
                    )}
                </section>
            )}

            {isSelectMode && !selected && (
                <p className="node-planner-hint">Click a colored sphere in the stream to inspect a node.</p>
            )}

            {isConnectMode && !plannerState.connectFromId && (
                <p className="node-planner-hint">
                    Step 1: click directly on the first node sphere. Step 2: click the second node to link them.
                </p>
            )}

            {isMoveMode && !plannerState.moveFromId && (
                <p className="node-planner-hint">
                    Click a node sphere, then click the ground where it should move.
                </p>
            )}
        </div>
    );
};

export default NodePlannerWidget;
