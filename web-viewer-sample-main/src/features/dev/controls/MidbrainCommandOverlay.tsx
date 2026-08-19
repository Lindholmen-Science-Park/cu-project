import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useAppUI, useControl } from '../../streaming/contexts';
import './MidbrainCommandOverlay.css';

type CommandOption = { id: string; label: string; text: string };

const DEST_LABELS: Record<string, string> = {
    saga: 'Saga',
    oliv: 'Oliv',
    vera: 'Vera',
    kiosk: 'kiosk',
};

const DEST_ORDER = ['saga', 'oliv', 'vera', 'kiosk'] as const;

function selectedSummary(selected: string[], total: number): string {
    if (total <= 0 || selected.length === 0) return 'Select characters';
    if (selected.length === total) return `All characters (${total})`;
    if (selected.length === 1) return selected[0];
    if (selected.length <= 3) return selected.join(', ');
    return `${selected.length} of ${total} characters`;
}

function peopleAgentCommands(targets: string[], agents: string[]): CommandOption[] {
    const has = (id: string) => targets.includes(id);
    const options: CommandOption[] = [
        { id: 'crowd', label: 'Crowd behavior', text: 'crowd' },
        { id: 'find-seat', label: 'Find seat', text: 'find seat' },
    ];
    if (has('toilet')) {
        options.push({ id: 'find-toilet', label: 'Find toilet', text: 'find toilet' });
    }
    if (has('exit')) {
        options.push({ id: 'find-exit', label: 'Find emergency exit', text: 'find emergency exit' });
    }
    options.push({ id: 'walk', label: 'Walk (random)', text: 'walk' });
    for (const id of DEST_ORDER) {
        if (!has(id)) continue;
        options.push({
            id: `walk-${id}`,
            label: `Walk to ${DEST_LABELS[id] || id}`,
            text: `walk to ${id}`,
        });
    }
    for (const name of agents) {
        options.push({
            id: `walk-${name}`,
            label: `Walk to ${name}`,
            text: `walk to ${name}`,
        });
    }
    options.push(
        { id: 'animate', label: 'Animate talk', text: 'animate talk' },
        { id: 'say', label: 'Say Hello', text: 'say Hello' },
    );
    if (has('saga')) {
        options.push({ id: 'tell-saga', label: 'Talk to Saga', text: 'tell saga Hello!' });
    }
    return options;
}

const MidbrainCommandOverlay: React.FC = () => {
    const appUI = useAppUI();
    const ctrl = useControl();
    const [selected, setSelected] = useState<string[]>([]);
    const [pickerOpen, setPickerOpen] = useState(false);
    const knownAgentsRef = useRef<Set<string>>(new Set());
    const pickerRef = useRef<HTMLDivElement>(null);

    const targets = Array.isArray(ctrl.midbrainPeopleTargets) ? ctrl.midbrainPeopleTargets : [];
    const agents = Array.isArray(ctrl.midbrainPeopleAgents) ? ctrl.midbrainPeopleAgents : [];

    useEffect(() => {
        setSelected((prev) => {
            const next = prev.filter((name) => agents.includes(name));
            for (const name of agents) {
                if (!knownAgentsRef.current.has(name)) {
                    next.push(name);
                }
            }
            knownAgentsRef.current = new Set(agents);
            return next;
        });
    }, [agents]);

    useEffect(() => {
        if (!pickerOpen) return;
        const onClickAway = (event: MouseEvent) => {
            if (!pickerRef.current?.contains(event.target as Node)) {
                setPickerOpen(false);
            }
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                event.stopPropagation();
                setPickerOpen(false);
            }
        };
        window.addEventListener('mousedown', onClickAway);
        window.addEventListener('keydown', onKey, true);
        return () => {
            window.removeEventListener('mousedown', onClickAway);
            window.removeEventListener('keydown', onKey, true);
        };
    }, [pickerOpen]);

    const commands = useMemo(
        () => peopleAgentCommands(targets, agents),
        [agents, targets],
    );

    if (appUI.isViewer || appUI.seatArrivalCelebrationVisible || appUI.poiArrivalVisible) {
        return null;
    }
    if (!ctrl.midbrainPeopleActive) {
        return null;
    }

    const allSelected = agents.length > 0 && selected.length === agents.length;
    const canCommand = selected.length > 0;

    const toggleAgent = (name: string) => {
        setSelected((prev) => (
            prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
        ));
    };

    const toggleAll = () => {
        setSelected(allSelected ? [] : [...agents]);
    };

    const send = (text: string) => {
        const next = text.trim();
        if (!next || !canCommand) return;
        ctrl.handleMidbrainPeopleCommand(next, selected);
    };

    return (
        <div className="midbrain-command-overlay" role="region" aria-label="People agent commands">
            <p className="midbrain-command-overlay__title">People agents</p>
            <div className="midbrain-command-overlay__field" ref={pickerRef}>
                <span id="people-agents-select-label">Select characters</span>
                <button
                    type="button"
                    className="midbrain-command-overlay__select midbrain-command-overlay__select--trigger"
                    aria-labelledby="people-agents-select-label"
                    aria-haspopup="listbox"
                    aria-expanded={pickerOpen}
                    aria-controls="people-agents-picker"
                    onClick={() => setPickerOpen((open) => !open)}
                >
                    {selectedSummary(selected, agents.length)}
                    <span className="midbrain-command-overlay__caret" aria-hidden>▾</span>
                </button>
                {pickerOpen ? (
                    <ul
                        id="people-agents-picker"
                        className="midbrain-command-overlay__menu"
                        role="listbox"
                        aria-multiselectable="true"
                        aria-label="Characters"
                    >
                        <li role="none">
                            <label className="midbrain-command-overlay__check">
                                <input
                                    type="checkbox"
                                    checked={allSelected}
                                    onChange={toggleAll}
                                />
                                <span>All</span>
                            </label>
                        </li>
                        {agents.map((name) => (
                            <li key={name} role="none">
                                <label className="midbrain-command-overlay__check">
                                    <input
                                        type="checkbox"
                                        checked={selected.includes(name)}
                                        onChange={() => toggleAgent(name)}
                                    />
                                    <span>{name}</span>
                                </label>
                            </li>
                        ))}
                    </ul>
                ) : null}
            </div>
            <label className="midbrain-command-overlay__field" htmlFor="people-agents-command">
                <span>Select command</span>
                <select
                    id="people-agents-command"
                    className="midbrain-command-overlay__select"
                    defaultValue=""
                    disabled={!canCommand}
                    onChange={(event) => {
                        const value = event.target.value;
                        if (value) send(value);
                        event.target.value = '';
                    }}
                >
                    <option value="">Choose command…</option>
                    {commands.map((command) => (
                        <option key={command.id} value={command.text}>{command.label}</option>
                    ))}
                </select>
            </label>
            <button
                type="button"
                className="midbrain-command-overlay__btn midbrain-command-overlay__btn--remove"
                onClick={() => ctrl.handleMidbrainPeopleDespawn()}
            >
                Remove agents
            </button>
            {ctrl.midbrainPeopleLastReply ? (
                <p className="midbrain-command-overlay__status" role="status">{ctrl.midbrainPeopleLastReply}</p>
            ) : null}
        </div>
    );
};

export default MidbrainCommandOverlay;
