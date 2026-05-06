"""Loader for ``interactions.json`` — the single source of truth for interactions.

Responsibilities:

* Discover the data file (carb setting + filesystem probe).
* Re-read the file when its mtime changes or when the current scene changes.
* Expand template entries: NPC auto-expansion, icon auto-expansion, and
  ``iconGroup`` fan-out across matching Xforms under ``/World``.
* For ``iconGroup`` entries and NPCs with ``npcConfig.avatarAsset``, attach the
  payload + Collider via a session-layer override so avatar sublayers stay
  minimal (bare Xforms only). NPCs also get a ``PlayerSpawnPoint_*`` Xform
  ~``npcSpawnMeters`` in front of the avatar for teleport / bird-eye magnets.
* Parse the unified interaction-point format into a :class:`LoadedConfig`.

The loader is deliberately side-effect-free with respect to the rest of the
extension — it never touches the spatial / marker / projection services. The
:class:`InteractionsExtension` consumes :class:`LoadedConfig` and applies it.

Intentional USD side-effects: :meth:`_attach_payload_and_collider` and
:meth:`_create_or_update_npc_spawn_point` author session-layer overrides for
``iconGroup`` templates and NPC ``avatarAsset`` entries (no persistence).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import usd_helpers

BoundsType = Tuple[Tuple[float, float, float], Tuple[float, float, float]]

# Kit-only npcConfig keys (paths / collider / spawn tuning) — stripped from web payloads.
_NPC_KIT_ONLY_KEYS = frozenset({
    "avatarAsset",
    "collider",
    "npcSpawnMeters",
    "spawnPointPrimName",
    "skipNpcSpawn",
    "npcSpawnForwardLocalZ",
})


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass
class SpatialTriggerSpec:
    """Kwargs forwarded to ``SpatialTriggerService.add_trigger``."""

    trigger_id: str
    position: Tuple[float, float, float]
    trigger_type: str
    radius: float
    radius_meters: Optional[float]
    xz_only: bool
    one_shot: bool
    activation: str
    behaviors: list
    bounds: Optional[BoundsType]
    active: bool


@dataclass
class LoadedConfig:
    """Parsed output of one ``interactions.json`` reload."""

    all_points: list = field(default_factory=list)
    projectable_points: list = field(default_factory=list)
    click_points_by_path: dict = field(default_factory=dict)

    meters_per_unit: float = 0.01
    spatial_triggers: List[SpatialTriggerSpec] = field(default_factory=list)
    npc_registry: dict = field(default_factory=dict)
    icon_registry: dict = field(default_factory=dict)
    npc_marker_paths: list = field(default_factory=list)
    icon_marker_paths: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

# Extensions recognised when indexing iconGroup media folders.
# Audio/video belong to the primary media index; .vtt is the captions sidecar.
_MEDIA_EXTS = {".wav", ".mp3", ".ogg", ".flac", ".mp4", ".webm", ".mov", ".m4v"}
_CAPTION_EXTS = {".vtt"}


class ConfigLoader:
    """Stateful loader that tracks file mtime + scene changes."""

    SETTINGS_KEY = "/exts/younite.interactions_extension/data_file"

    def __init__(self, settings=None):
        self._settings = settings

        self._cfg_mtime: int = 0
        self._cfg_last_check_ms: int = 0
        self._cfg_warned_missing: bool = False
        self._raw_cfg: Optional[dict] = None
        self._last_scene_key: str = ""
        self._last_applied_theme: str = ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear caches so the next :meth:`maybe_reload` definitely reloads."""
        self._cfg_mtime = 0
        self._cfg_last_check_ms = 0
        self._last_scene_key = ""

    def get_config_path(self) -> str:
        """Resolve the config file path, preferring the carb setting override."""
        try:
            if self._settings:
                p = str(self._settings.get(self.SETTINGS_KEY) or "").strip()
                if p:
                    return p
        except Exception:
            pass

        try:
            from pathlib import Path

            here = Path(__file__).resolve()
            probe = here
            for _ in range(12):
                if probe.name.lower() == "source" and (probe / "data" / "interactions.json").exists():
                    return str(probe / "data" / "interactions.json")
                if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data" / "interactions.json").exists():
                    return str(probe / "source" / "data" / "interactions.json")
                if probe.parent == probe:
                    break
                probe = probe.parent
        except Exception:
            pass
        return ""

    def maybe_reload(
        self,
        *,
        now_ms: int,
        stage,
        media_content_theme: str = "horseshow",
        force: bool = False,
    ) -> Optional[LoadedConfig]:
        """Return a :class:`LoadedConfig` if a reload happened, else ``None``.

        Throttled: the on-disk mtime is only checked once per second. The
        scene key is derived from the stage root-layer identifier, so a
        scene switch re-applies the file against the new scene filter even
        when the file itself is unchanged.

        When ``media_content_theme`` changes, the cached JSON is re-parsed
        immediately so ``iconGroup`` entries filtered by ``contentThemes``
        update without an ``interactions.json`` mtime bump.
        """
        theme = str(media_content_theme or "horseshow").strip() or "horseshow"
        theme_changed = theme != str(self._last_applied_theme or "")

        if not force:
            if not theme_changed:
                try:
                    if (now_ms - int(self._cfg_last_check_ms or 0)) < 1000:
                        return None
                except Exception:
                    pass
        try:
            self._cfg_last_check_ms = int(now_ms)
        except Exception:
            self._cfg_last_check_ms = int(now_ms)

        path = self.get_config_path()
        if not path:
            return None

        candidates = self._scene_candidates_from_stage(stage)
        scene_key = "|".join(sorted(candidates))

        try:
            import os

            mtime = int(os.path.getmtime(path))
            same_file = int(self._cfg_mtime or 0) == mtime
            # ``force`` only bypasses the 1-second throttle above; the same-file
            # guard still applies so click_router-triggered force reloads stay free.
            # Callers that need a re-attach pass (e.g. scene.loaded retry) must
            # call ``reset()`` first to clear ``_cfg_mtime`` / ``_last_scene_key``.
            if same_file and scene_key == str(self._last_scene_key or "") and not theme_changed:
                return None
            self._cfg_mtime = mtime
        except Exception:
            if not self._cfg_warned_missing:
                self._cfg_warned_missing = True
                print(f"[interactions] config missing/unreadable: {path}")
            return None

        if not same_file or self._raw_cfg is None:
            try:
                import json

                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f) or {}
                self._raw_cfg = raw
            except Exception:
                return None
        else:
            raw = self._raw_cfg or {}

        result = self._parse(raw, candidates, stage, theme)
        self._last_scene_key = scene_key
        self._last_applied_theme = theme
        return result

    # ------------------------------------------------------------------
    # Scene filtering
    # ------------------------------------------------------------------

    @staticmethod
    def _scene_candidates_from_stage(stage) -> set:
        out: set = set()
        try:
            if not stage:
                return out
            root = stage.GetRootLayer()
            ident = str(getattr(root, "identifier", "") or "").strip()
            if ident:
                out.add(ident)
                try:
                    import os

                    base = os.path.basename(ident)
                    if base:
                        out.add(base)
                        if "." in base:
                            out.add(base.rsplit(".", 1)[0])
                except Exception:
                    pass
        except Exception:
            pass
        return out

    @staticmethod
    def _scene_match(entry: dict, scene_candidates: set) -> bool:
        s = entry.get("scene", None)
        if s is None or (isinstance(s, str) and s.strip() == ""):
            return True
        if isinstance(s, list):
            return any(str(v) in scene_candidates for v in s)
        return str(s) in scene_candidates

    # ------------------------------------------------------------------
    # Parse
    # ------------------------------------------------------------------

    @staticmethod
    def _icon_group_matches_content_theme(pt: dict, media_content_theme: str) -> bool:
        """If ``contentThemes`` is set, the active theme must be listed."""
        tc = pt.get("contentThemes")
        if tc is None:
            return True
        if isinstance(tc, str):
            allowed = {tc.strip()} if str(tc).strip() else set()
        else:
            allowed = {str(x).strip() for x in tc if x is not None and str(x).strip()}
        if not allowed:
            return True
        return str(media_content_theme or "").strip() in allowed

    def _parse(
        self, raw: dict, scene_candidates: set, stage, media_content_theme: str = "horseshow",
    ) -> LoadedConfig:
        meters_per_unit = usd_helpers.get_stage_meters_per_unit(stage) if stage else 0.01
        result = LoadedConfig(meters_per_unit=meters_per_unit)

        raw_points = list(raw.get("interactionPoints") or [])
        expanded_points: list = []
        for pt in raw_points:
            if not isinstance(pt, dict):
                continue
            if isinstance(pt.get("npcConfig"), dict):
                expanded_points.extend(self._expand_npc_entry(pt))
            elif str(pt.get("interactionType") or "") == "iconGroup":
                expanded_points.extend(
                    self._expand_icon_group_entry(pt, media_content_theme)
                )
            elif isinstance(pt.get("iconConfig"), dict):
                expanded_points.extend(self._expand_icon_entry(pt))
            else:
                expanded_points.append(pt)

        for pt in expanded_points:
            if not isinstance(pt, dict):
                continue
            if not self._scene_match(pt, scene_candidates):
                continue
            _id = str(pt.get("id") or "").strip()
            if not _id:
                continue

            pos_cfg = pt.get("position") or {}
            npc_cfg_attach = pt.get("npcConfig")
            if isinstance(npc_cfg_attach, dict):
                asset_rel = str(npc_cfg_attach.get("avatarAsset") or "").strip()
                if asset_rel:
                    prim_attach = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                    if prim_attach:
                        self._attach_npc_payload(prim_attach, npc_cfg_attach)

            result.all_points.append(pt)

            trigger_cfg = pt.get("trigger") or {}
            behaviors_cfg = pt.get("behaviors") or []
            if not isinstance(behaviors_cfg, list):
                behaviors_cfg = [behaviors_cfg] if behaviors_cfg else []

            pos_type = str(pos_cfg.get("type") or "xform")
            trigger_type = str(trigger_cfg.get("type") or "proximity")
            behavior_types = {str(b.get("type") or "") for b in behaviors_cfg if isinstance(b, dict)}

            world_pos = None
            bounds = None

            if pos_type == "xform":
                prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                if prim_path:
                    world_pos = usd_helpers.resolve_prim_position(prim_path)
            elif pos_type == "coordinates":
                coords = pos_cfg.get("coordinates")
                if isinstance(coords, (list, tuple)) and len(coords) >= 3:
                    world_pos = (float(coords[0]), float(coords[1]), float(coords[2]))
            elif pos_type == "volume":
                prim_path = str(pos_cfg.get("primPath") or "")
                if prim_path:
                    world_pos, bounds = usd_helpers.resolve_prim_bounds(prim_path)
            elif pos_type == "geoCoords":
                print(f"[interactions] geoCoords position not yet supported, skipping: {_id}")
                continue

            if world_pos is None:
                continue

            offset = pos_cfg.get("positionOffset")
            if isinstance(offset, (list, tuple)) and len(offset) >= 3:
                world_pos = (
                    world_pos[0] + float(offset[0]),
                    world_pos[1] + float(offset[1]),
                    world_pos[2] + float(offset[2]),
                )

            npc_cfg = pt.get("npcConfig")
            if isinstance(npc_cfg, dict):
                npc_prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                result.npc_registry[_id] = {
                    "prim_path": npc_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "npc_config": self._npc_config_for_web(npc_cfg),
                }

            icon_cfg = pt.get("iconConfig")
            if isinstance(icon_cfg, dict):
                icon_prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                icon_cfg_with_path = dict(icon_cfg)
                if icon_prim_path:
                    icon_cfg_with_path["primPath"] = icon_prim_path
                result.icon_registry[_id] = {
                    "prim_path": icon_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "icon_config": icon_cfg_with_path,
                }

            if trigger_type == "click":
                click_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                if click_path:
                    result.click_points_by_path[click_path] = pt
            elif trigger_type in ("proximity", "volume"):
                activation = str(trigger_cfg.get("activation") or "always")
                one_shot = bool(trigger_cfg.get("oneShot", False))
                xz_only = bool(trigger_cfg.get("xzOnly", False))
                radius = float(trigger_cfg.get("radius", 150.0) or 150.0)
                radius_meters = trigger_cfg.get("radiusMeters")
                radius_meters = float(radius_meters) if radius_meters is not None else None

                result.spatial_triggers.append(SpatialTriggerSpec(
                    trigger_id=_id,
                    position=world_pos,
                    trigger_type=trigger_type,
                    radius=radius,
                    radius_meters=radius_meters,
                    xz_only=xz_only,
                    one_shot=one_shot,
                    activation=activation,
                    behaviors=list(behaviors_cfg),
                    bounds=bounds,
                    active=(activation == "always"),
                ))

            if "projectable" in behavior_types:
                it = str(pt.get("interactionType") or "")
                if it not in ("npc", "icon"):
                    result.projectable_points.append(pt)

        # Collect NPC/icon prim paths for the marker service.
        for pt in result.all_points:
            it = str(pt.get("interactionType") or "")
            pos_cfg = pt.get("position") or {}
            pp = usd_helpers.resolve_prim_path_from_config(pos_cfg)
            if not pp:
                continue
            if it == "npc" and pp not in result.npc_marker_paths:
                result.npc_marker_paths.append(pp)
            elif it == "icon" and isinstance(pt.get("iconConfig"), dict) and pp not in result.icon_marker_paths:
                result.icon_marker_paths.append(pp)

        try:
            print(
                f"[interactions] loaded: {len(result.all_points)} points "
                f"(projectable={len(result.projectable_points)}, "
                f"clickable={len(result.click_points_by_path)}, "
                f"spatial={len(result.spatial_triggers)}, "
                f"npc={len(result.npc_registry)}, "
                f"icon={len(result.icon_registry)})"
            )
        except Exception:
            pass

        return result

    # ------------------------------------------------------------------
    # Entry expansion (NPC / icon / iconGroup)
    # ------------------------------------------------------------------

    @staticmethod
    def _expand_npc_entry(pt: dict) -> list:
        """Auto-expand a single NPC entry into pointer + click synthetic points."""
        npc_cfg = pt.get("npcConfig")
        if not isinstance(npc_cfg, dict):
            return [pt]

        _id = str(pt.get("id") or "").strip()
        pos_cfg = pt.get("position") or {}
        scene = pt.get("scene")
        trigger_cfg = pt.get("trigger") or {}
        approach_cfg = pt.get("approach")

        pointer_pt = {
            "id": f"{_id}__pointer",
            "label": npc_cfg.get("avatarName", _id),
            "interactionType": "npc",
            "category": "interactive",
            "scene": scene,
            "position": dict(pos_cfg),
            "trigger": dict(trigger_cfg),
            "_npc_pointer": True,
            "behaviors": [
                {"type": "projectable", "ui": {"style": "interactivePointer"}},
            ],
        }

        click_pt = {
            "id": f"{_id}__chat",
            "label": f"{npc_cfg.get('avatarName', _id)} Chat",
            "interactionType": "npc",
            "category": "interactive",
            "scene": scene,
            "position": {k: v for k, v in pos_cfg.items() if k != "positionOffset"},
            "trigger": {"type": "click", "activation": "always"},
            "behaviors": [
                {
                    "type": "action",
                    "actions": {
                        "onClick": [
                            {
                                "target": "web",
                                "action": "avatarChat.open",
                                "payload": ConfigLoader._npc_config_for_web(npc_cfg),
                            }
                        ]
                    },
                }
            ],
        }
        if approach_cfg:
            click_pt["approach"] = dict(approach_cfg)

        return [pt, pointer_pt, click_pt]

    @staticmethod
    def _npc_config_for_web(npc_cfg: dict) -> dict:
        return {k: v for k, v in npc_cfg.items() if k not in _NPC_KIT_ONLY_KEYS}

    @staticmethod
    def _expand_icon_entry(pt: dict) -> list:
        """Auto-expand an icon entry into pointer + click synthetic points."""
        icon_cfg = pt.get("iconConfig")
        if not isinstance(icon_cfg, dict):
            return [pt]

        _id = str(pt.get("id") or "").strip()
        pos_cfg = pt.get("position") or {}
        scene = pt.get("scene")
        trigger_cfg = pt.get("trigger") or {}

        pointer_pt = {
            "id": f"{_id}__pointer",
            "label": icon_cfg.get("iconName", _id),
            "interactionType": "icon",
            "category": "interactive",
            "scene": scene,
            "position": dict(pos_cfg),
            "trigger": dict(trigger_cfg),
            "_icon_pointer": True,
            "behaviors": [
                {"type": "projectable", "ui": {"style": "interactivePointer"}},
            ],
        }

        mt = icon_cfg.get("mediaType")
        if mt == "spatialSound":
            action_name = "spatialSound.open"
        elif mt == "video360":
            action_name = "video360.open"
        else:
            action_name = "videobook.open"

        click_payload = dict(icon_cfg)
        prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
        if prim_path:
            click_payload["primPath"] = prim_path

        click_pt = {
            "id": f"{_id}__click",
            "label": f"{icon_cfg.get('iconName', _id)} Click",
            "interactionType": "icon",
            "category": "interactive",
            "scene": scene,
            "position": {k: v for k, v in pos_cfg.items() if k != "positionOffset"},
            "trigger": {"type": "click", "activation": "always"},
            "behaviors": [
                {
                    "type": "action",
                    "actions": {
                        "onClick": [
                            {
                                "target": "web",
                                "action": action_name,
                                "payload": click_payload,
                            }
                        ]
                    },
                }
            ],
        }

        return [pt, pointer_pt, click_pt]

    def _expand_icon_group_entry(self, pt: dict, media_content_theme: str = "horseshow") -> list:
        """Fan out an iconGroup template across every matching Xform under /World.

        Discovers prims by glob (``primNamePattern``), binds each to a media file
        in ``soundsDir`` by leading number prefix in the prim name, attaches the
        shared icon payload + Collider via session-layer override, and synthesises
        a normal icon entry per match (passed through ``_expand_icon_entry`` to
        emit pointer + click).
        """
        if not self._icon_group_matches_content_theme(pt, media_content_theme):
            return []

        icon_cfg = pt.get("iconConfig") or {}
        pattern = str(pt.get("primNamePattern") or "").strip()
        if not pattern or not isinstance(icon_cfg, dict):
            return []

        matches = usd_helpers.find_xforms_by_glob(pattern)
        if not matches:
            if usd_helpers.stage_has_world_children():
                print(f"[interactions] iconGroup '{pt.get('id')}': no Xforms match pattern '{pattern}'")
            return []

        media_dir = self._expand_env(icon_cfg.get("soundsDir") or icon_cfg.get("videosDir") or "")
        media_index = self._index_files_by_prefix(media_dir) if media_dir else {}
        # Sidecar captions live next to the media file with the same numeric
        # prefix and a `.vtt` extension. Optional — locations without a sidecar
        # still expand normally; the overlay leaves the CC button disabled.
        captions_dir = self._expand_env(icon_cfg.get("captionsDir") or "") or media_dir
        captions_index = (
            self._index_files_by_prefix(captions_dir, _CAPTION_EXTS)
            if captions_dir else {}
        )

        media_field = "soundUrl" if icon_cfg.get("mediaType") == "spatialSound" else "videoUrl"
        i18n_pattern = str(icon_cfg.get("i18nKeyPattern") or "interactions.{id}")
        icon_asset = icon_cfg.get("iconAsset")

        shared_icon = {
            k: v for k, v in icon_cfg.items()
            if k not in ("soundsDir", "videosDir", "captionsDir", "iconAsset", "i18nKeyPattern")
        }

        expanded: list = []
        for prim_path, leaf_name in matches:
            prefix = self._extract_number_prefix(leaf_name)
            if prefix is None:
                print(f"[interactions] iconGroup: cannot extract number prefix from '{leaf_name}', skipping")
                continue
            media_filename = media_index.get(prefix)
            if not media_filename:
                print(
                    f"[interactions] iconGroup: no media file with prefix '{prefix}' in '{media_dir}' for {leaf_name}"
                )
                continue

            if icon_asset:
                self._attach_icon_payload(prim_path, str(icon_asset))

            synth_id = f"icon_{leaf_name}"
            i18n_base = i18n_pattern.format(id=synth_id)
            pos_offset = (pt.get("position") or {}).get("positionOffset")

            icon_payload = {
                **shared_icon,
                media_field: media_filename,
                "greeting": f"{i18n_base}.greeting",
                "title": f"{i18n_base}.title",
                "subtitle": f"{i18n_base}.subtitle",
                "soundTitle": f"{i18n_base}.soundTitle",
                "videoTitle": f"{i18n_base}.videoTitle",
            }
            captions_filename = captions_index.get(prefix)
            if captions_filename:
                icon_payload["captionsUrl"] = captions_filename

            synth_entry = {
                "id": synth_id,
                "interactionType": "icon",
                "scene": pt.get("scene"),
                "position": {
                    "type": "xform",
                    "primName": leaf_name,
                    "positionOffset": pos_offset,
                },
                "trigger": dict(pt.get("trigger") or {}),
                "iconConfig": icon_payload,
            }
            expanded.extend(self._expand_icon_entry(synth_entry))

        return expanded

    # ------------------------------------------------------------------
    # iconGroup media index + session-layer payload attach
    # ------------------------------------------------------------------

    def _data_root(self):
        """Return ``Path(source/data)`` derived from the resolved config path."""
        try:
            from pathlib import Path

            cfg = self.get_config_path()
            if cfg:
                return Path(cfg).resolve().parent
        except Exception:
            pass
        return None

    # Hardcoded fallbacks for env-var-driven `iconConfig` paths. Used only when
    # the variable is unset (typically a CI / fresh-clone setup that hasn't
    # populated `.env` yet) — keeps the iconGroup expander working out of the box
    # so spatial sound markers still bind to files instead of silently breaking.
    _ENV_FALLBACKS = {
        "NUCLEUS_SPATIAL_SOUNDS_FOLDER": "nucleus/sounds/spatial/",
    }

    @classmethod
    def _expand_env(cls, raw: str) -> str:
        """Expand ``${VAR}`` / ``$VAR`` tokens in *raw* against ``os.environ``.

        Mirrors the convention used in `.env` (and `startstream.bat`'s set
        chain). When a referenced variable is unset, falls back to
        :attr:`_ENV_FALLBACKS` so the iconGroup expander still binds files
        instead of returning the literal token. Returns the input unchanged
        if it contains no ``$`` tokens — cheap fast path for hardcoded paths.
        """
        import os
        import re

        if not raw or "$" not in raw:
            return raw
        expanded = os.path.expandvars(raw)
        # Anything still wrapped in `${…}` (or starting with `$`) means the
        # env var is unset. Substitute hardcoded fallbacks where we have one
        # and warn so a missing .env is visible in the log.
        if "$" in expanded:
            def _resolve(match):
                name = match.group(1) or match.group(2)
                fallback = cls._ENV_FALLBACKS.get(name, "")
                if fallback:
                    print(
                        f"[interactions] env var ${{{name}}} unset — falling back to "
                        f"hardcoded default '{fallback}'. Add {name} to repo-root .env "
                        f"to silence this warning."
                    )
                else:
                    print(f"[interactions] env var ${{{name}}} unset and no fallback registered")
                return fallback
            expanded = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", _resolve, expanded)
        return expanded

    def _index_files_by_prefix(self, rel_dir: str, extensions: Optional[set] = None) -> dict:
        """List files in ``<data_root>/<rel_dir>`` as ``{numeric_prefix: filename}``.

        ``extensions`` filters by lowercase suffix (including the dot). When
        omitted, defaults to the audio/video media set so callers that just
        want the primary asset don't accidentally pick up sidecar files such
        as captions.
        """
        import os
        import re

        out: dict = {}
        root = self._data_root()
        if not root or not rel_dir:
            return out
        ext_filter = extensions if extensions is not None else _MEDIA_EXTS
        try:
            abs_dir = (root / rel_dir).resolve()
            if not abs_dir.is_dir():
                print(f"[interactions] iconGroup: media dir not found: {abs_dir}")
                return out
            for name in os.listdir(str(abs_dir)):
                m = re.match(r"^(\d+)_", name)
                if not m:
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext_filter and ext not in ext_filter:
                    continue
                prefix = m.group(1)
                # First match per (prefix, extension-set) wins — directories
                # are not expected to contain duplicate prefixes per kind.
                if prefix not in out:
                    out[prefix] = name
        except Exception:
            pass
        return out

    @staticmethod
    def _extract_number_prefix(leaf_name: str):
        """Extract trailing numeric token from a prim leaf name (preserving leading zeros)."""
        import re

        m = re.search(r"_(\d+)$", leaf_name)
        if not m:
            m = re.search(r"(\d+)$", leaf_name)
        return m.group(1) if m else None

    def _attach_icon_payload(self, prim_path: str, asset_rel_path: str) -> None:
        """Icon defaults: collider centered ~waist height for the speaker mesh."""
        self._attach_payload_and_collider(
            prim_path,
            asset_rel_path,
            collider_translate=(0.0, 30.0, 0.0),
            collider_scale=(20.0, 30.0, 20.0),
        )

    def _attach_npc_payload(self, prim_path: str, npc_cfg: dict) -> None:
        """Session-layer character payload + invisible Collider (humanoid defaults).

        Optional ``npcConfig.collider``: ``{ "translate": [x,y,z], "scale": [x,y,z] }``
        (stage units, same as existing authored Red Collider).
        """
        asset_rel = str(npc_cfg.get("avatarAsset") or "").strip()
        if not asset_rel:
            return
        tx, ty, tz = 0.0, 90.0, 0.0
        sx, sy, sz = 30.0, 90.0, 20.0
        cc = npc_cfg.get("collider")
        if isinstance(cc, dict):
            tr = cc.get("translate")
            if isinstance(tr, (list, tuple)) and len(tr) >= 3:
                tx, ty, tz = float(tr[0]), float(tr[1]), float(tr[2])
            sc = cc.get("scale")
            if isinstance(sc, (list, tuple)) and len(sc) >= 3:
                sx, sy, sz = float(sc[0]), float(sc[1]), float(sc[2])
        self._attach_payload_and_collider(
            prim_path,
            asset_rel,
            collider_translate=(tx, ty, tz),
            collider_scale=(sx, sy, sz),
            purpose_label="npc",
        )
        self._create_or_update_npc_spawn_point(prim_path, npc_cfg)

    def _create_or_update_npc_spawn_point(self, avatar_prim_path: str, npc_cfg: dict) -> None:
        """Session-layer ``<avatar>/PlayerSpawnPoint_<name>`` — child of the NPC.

        Authored as a **child** of the avatar prim with **local** translate
        ``(0, 0, ±distance_in_stage_units)`` and no rotate. USD compose then keeps
        the spawn glued to the avatar — when ``RotationService`` rewrites the
        avatar's ``xformOp:orient`` (e.g. on click → face player), the spawn's
        composed world pose follows automatically. ``TeleportService`` reads the
        composed world pose for nested spawns, so the player lands in front of
        the NPC regardless of orientation.

        ``npcSpawnForwardLocalZ`` (``1`` default = local **+Z**, RPM-style;
        ``-1`` for **−Z** / camera-style rigs). Default ``npcSpawnMeters`` 1.0 m.
        Removes any legacy flat ``/World/PlayerSpawnPoint_<name>`` from the
        session layer so old runs don't leave stale siblings around.
        """
        if npc_cfg.get("skipNpcSpawn"):
            return
        try:
            import re

            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            avatar_prim = stage.GetPrimAtPath(avatar_prim_path)
            if not avatar_prim or not avatar_prim.IsValid():
                return

            name_hint = str(npc_cfg.get("spawnPointPrimName") or "").strip()
            if name_hint:
                spawn_leaf = name_hint.split("/")[-1].strip()
                if not spawn_leaf.startswith("PlayerSpawnPoint_"):
                    spawn_leaf = f"PlayerSpawnPoint_{spawn_leaf}"
            else:
                raw = str(npc_cfg.get("avatarName") or "NPC").strip()
                suffix = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_") or "NPC"
                spawn_leaf = f"PlayerSpawnPoint_{suffix}"

            mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 0.01)
            if mpu <= 0.0:
                mpu = 0.01
            dist_m = float(npc_cfg.get("npcSpawnMeters", 1.0) or 1.0)
            step = dist_m / mpu

            z_sign = float(npc_cfg.get("npcSpawnForwardLocalZ", 1.0) or 1.0)
            if z_sign not in (-1.0, 1.0):
                z_sign = 1.0

            session_layer = stage.GetSessionLayer()

            # Drop legacy flat /World sibling if a previous version of this code authored one.
            legacy_path = f"/World/{spawn_leaf}"
            try:
                legacy_spec = session_layer.GetPrimAtPath(Sdf.Path(legacy_path))
                if legacy_spec is not None:
                    session_layer.RemovePrim(legacy_spec)
            except Exception:
                pass

            parent_path = str(avatar_prim_path).rstrip("/")
            nested_path = f"{parent_path}/{spawn_leaf}"

            # ``CreatePrimInLayer`` defaults to ``SpecifierOver``; an *over* with no
            # underlying ``def`` does not materialize on the composed stage. The spawn
            # must be ``def Xform`` so ``find_spawn_point_prim`` can resolve it.
            parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(parent_path))
            if parent_spec is None:
                return
            spawn_spec = session_layer.GetPrimAtPath(Sdf.Path(nested_path))
            if spawn_spec is None:
                spawn_spec = Sdf.PrimSpec(parent_spec, spawn_leaf, Sdf.SpecifierDef, "Xform")
            else:
                spawn_spec.specifier = Sdf.SpecifierDef
                if not spawn_spec.typeName:
                    spawn_spec.typeName = "Xform"

            with Usd.EditContext(stage, session_layer):
                sp = stage.GetPrimAtPath(nested_path)
                if not sp or not sp.IsValid():
                    return
                xf = UsdGeom.Xformable(sp)
                xf.ClearXformOpOrder()
                xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(0.0, 0.0, z_sign * step)
                )
                # No local rotate: the player rig's default forward is **−Z**, so
                # if the spawn just inherits the avatar's orientation (spawn local
                # +Z aligned with avatar's +Z), the player at the spawn faces
                # ``-spawn_fwd = -avatar_fwd`` — i.e. *back at the avatar*. Adding
                # a 180° here would double-flip and make the player face away.
        except Exception as ex:
            print(f"[interactions] npc spawn point failed for {avatar_prim_path}: {ex}")

    def _attach_payload_and_collider(
        self,
        prim_path: str,
        asset_rel_path: str,
        *,
        collider_translate: Tuple[float, float, float],
        collider_scale: Tuple[float, float, float],
        purpose_label: str = "iconGroup",
    ) -> None:
        """Attach a payload reference + invisible Collider child via session-layer override.

        Structural create uses raw Sdf so the parent primSpec is guaranteed
        on the session layer before the child Cube is defined (avoids
        _DefinePrim failures). Attribute / schema authoring then runs through
        UsdGeom + UsdPhysics under an EditContext so the values land in the
        composed stage correctly. Idempotent on hot-reload.
        """
        try:
            import omni.usd
            from pxr import Sdf, Usd, UsdGeom, UsdPhysics, Gf

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                return

            root = self._data_root()
            if not root:
                return
            abs_asset = (root / asset_rel_path).resolve()
            asset_str = str(abs_asset).replace("\\", "/")

            session_layer = stage.GetSessionLayer()

            parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(prim_path))
            if parent_spec is None:
                print(
                    f"[interactions] {purpose_label}: cannot create primSpec on session layer for {prim_path}"
                )
                return

            existing_assets = {str(item.assetPath) for item in
                               list(parent_spec.payloadList.prependedItems) +
                               list(parent_spec.payloadList.appendedItems)}
            if asset_str not in existing_assets:
                parent_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))

            collider_path = Sdf.Path(prim_path).AppendChild("Collider")
            collider_existing = stage.GetPrimAtPath(collider_path)
            if collider_existing and collider_existing.IsValid():
                return
            if session_layer.GetPrimAtPath(collider_path) is not None:
                return
            Sdf.PrimSpec(parent_spec, "Collider", Sdf.SpecifierDef, "Cube")

            with Usd.EditContext(stage, session_layer):
                cube_prim = stage.GetPrimAtPath(collider_path)
                if cube_prim and cube_prim.IsValid():
                    cube = UsdGeom.Cube(cube_prim)
                    cube.AddTranslateOp().Set(
                        Gf.Vec3d(collider_translate[0], collider_translate[1], collider_translate[2])
                    )
                    cube.AddScaleOp().Set(
                        Gf.Vec3f(collider_scale[0], collider_scale[1], collider_scale[2])
                    )
                    cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
                    try:
                        collision = UsdPhysics.CollisionAPI.Apply(cube_prim)
                        collision.CreateCollisionEnabledAttr().Set(True)
                    except Exception:
                        pass
                    try:
                        from pxr import PhysxSchema
                        PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)
                    except Exception:
                        pass
        except Exception as ex:
            print(f"[interactions] {purpose_label}: _attach_payload_and_collider failed for {prim_path}: {ex}")
