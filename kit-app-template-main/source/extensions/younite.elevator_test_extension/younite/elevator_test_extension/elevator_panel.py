import omni.ui as ui


class ElevatorTestPanel:
    """Composer UI for elevator travel and landing + car doors."""

    WINDOW_TITLE = "Elevator Test"

    def __init__(self, elevator_service, door_coordinator=None):
        self._service = elevator_service
        self._doors = door_coordinator
        self._window = None
        self._y_label = None
        self._status_label = None
        self._floor_label = None
        self._cab_floor_label = None
        self._trip_label = None
        self._door_status_label = None
        self._btn_floor0 = None
        self._btn_floor1 = None

    @property
    def visible(self) -> bool:
        return bool(self._window and self._window.visible)

    @visible.setter
    def visible(self, value: bool) -> None:
        if self._window:
            self._window.visible = bool(value)

    def show(self) -> None:
        if self._window is None:
            self._build_window()
        self._window.visible = True
        self.refresh()

    def destroy(self) -> None:
        if self._window:
            self._window.visible = False
            self._window.destroy()
        self._window = None
        self._y_label = None
        self._status_label = None
        self._floor_label = None
        self._cab_floor_label = None
        self._trip_label = None
        self._door_status_label = None
        self._btn_floor0 = None
        self._btn_floor1 = None

    def _update_floor_buttons(self) -> None:
        busy = self._doors.is_busy() if self._doors else False
        cab = None
        if self._doors:
            cab = self._doors.get_elevator_floor()
        if cab is None:
            state = self._service.get_state()
            cab = state.get("currentFloor")

        for floor, btn in ((0, self._btn_floor0), (1, self._btn_floor1)):
            if btn is None:
                continue
            btn.enabled = not busy and cab is not None and int(cab) != floor

    def refresh(self) -> None:
        if not self._window:
            return
        state = self._service.get_state()
        if "error" in state and "primPath" not in state:
            if self._status_label:
                self._status_label.text = state["error"]
            if self._y_label:
                self._y_label.text = "Z: —"
        else:
            axis = state.get("travelAxis", "Z")
            pos = state.get("position", state.get("z", 0.0))
            if state.get("moving") and "targetPosition" in state:
                target = state["targetPosition"]
                if self._y_label:
                    self._y_label.text = f"{axis}: {pos:.3f}  →  {target:.3f}"
                if self._status_label:
                    self._status_label.text = f"{state.get('primPath', '')}  (moving)"
            else:
                if self._y_label:
                    self._y_label.text = f"{axis}: {pos:.3f}"
                if self._status_label:
                    self._status_label.text = state.get("primPath", "")

            if self._floor_label is not None:
                low = state.get("floorLow", self._service._floor_low)
                high = state.get("floorHigh", self._service._floor_high)
                self._floor_label.text = f"Car stops {low:.5f}  …  {high:.5f}"

            if self._cab_floor_label is not None:
                cab = state.get("currentFloor")
                if cab is None and self._doors:
                    cab = self._doors.get_elevator_floor()
                if cab is None:
                    self._cab_floor_label.text = "Cab floor: —"
                else:
                    self._cab_floor_label.text = f"Cab floor: {int(cab)}"

            if self._trip_label is not None and self._doors:
                phase = self._doors.get_trip_phase()
                if phase:
                    self._trip_label.text = f"Trip: {phase}…"
                else:
                    self._trip_label.text = ""

        self._update_floor_buttons()

        if self._doors and self._door_status_label is not None:
            parts = []
            for floor in (0, 1):
                ds = self._doors.get_floor_state(floor)
                if "error" in ds:
                    parts.append(f"F{floor} outer: {ds['error']}")
                else:
                    label = "open" if ds.get("open") else "closed"
                    if ds.get("animating"):
                        label += " (moving)"
                    parts.append(f"F{floor} outer: {label}")
            cs = self._doors.get_car_state()
            if "error" in cs:
                parts.append(f"inner: {cs['error']}")
            else:
                label = "open" if cs.get("open") else "closed"
                if cs.get("animating"):
                    label += " (moving)"
                parts.append(f"inner: {label}")
            self._door_status_label.text = "  |  ".join(parts)

    def _build_window(self) -> None:
        self._window = ui.Window(
            self.WINDOW_TITLE,
            width=340,
            height=460,
            visible=True,
            dockPreference=ui.DockPreference.RIGHT_BOTTOM,
        )

        with self._window.frame:
            with ui.VStack(spacing=8, height=0):
                ui.Label("Elevator car", style={"font_size": 14})
                ui.Label(
                    "Run to a floor: close doors → move → open doors there.",
                    word_wrap=True,
                )
                self._status_label = ui.Label(self._service.prim_path)
                self._y_label = ui.Label("Z: —")
                self._cab_floor_label = ui.Label("")
                self._trip_label = ui.Label("")

                with ui.HStack(spacing=8):
                    self._btn_floor0 = ui.Button(
                        "Floor 0",
                        clicked_fn=lambda: self._on_trip(0),
                    )
                    self._btn_floor1 = ui.Button(
                        "Floor 1",
                        clicked_fn=lambda: self._on_trip(1),
                    )
                    ui.Button("Refresh", clicked_fn=self.refresh)

                self._floor_label = ui.Label("")

                if self._doors:
                    ui.Spacer(height=8)
                    ui.Label("Landing doors (outer)", style={"font_size": 14})
                    ui.Label("Manual override (optional).", word_wrap=True)
                    with ui.HStack(spacing=8):
                        ui.Button(
                            "Open floor 0",
                            clicked_fn=lambda: self._on_door(0, True),
                        )
                        ui.Button(
                            "Close floor 0",
                            clicked_fn=lambda: self._on_door(0, False),
                        )
                    with ui.HStack(spacing=8):
                        ui.Button(
                            "Open floor 1",
                            clicked_fn=lambda: self._on_door(1, True),
                        )
                        ui.Button(
                            "Close floor 1",
                            clicked_fn=lambda: self._on_door(1, False),
                        )

                    ui.Spacer(height=8)
                    ui.Label("Car doors (inner)", style={"font_size": 14})
                    ui.Label("Manual override (optional).", word_wrap=True)
                    with ui.HStack(spacing=8):
                        ui.Button(
                            "Open inner",
                            clicked_fn=lambda: self._on_car_door(True),
                        )
                        ui.Button(
                            "Close inner",
                            clicked_fn=lambda: self._on_car_door(False),
                        )

                    self._door_status_label = ui.Label("")

        self.refresh()

    def _on_trip(self, floor: int) -> None:
        if not self._doors:
            return
        result = self._doors.request_trip_to_floor(floor)
        if self._trip_label:
            if "error" in result:
                self._trip_label.text = result["error"]
            else:
                self._trip_label.text = (
                    f"Trip: floor {result.get('fromFloor')} → {result.get('targetFloor')}"
                )
        self.refresh()

    def _on_car_door(self, open_doors: bool) -> None:
        if not self._doors:
            return
        if self._doors.is_busy():
            if self._door_status_label:
                self._door_status_label.text = "Wait for trip or motion to finish"
            return
        if open_doors:
            result = self._doors.request_open_car()
        else:
            result = self._doors.request_close_car()
        if self._door_status_label:
            if "error" in result:
                self._door_status_label.text = result["error"]
            else:
                action = "opening" if open_doors else "closing"
                self._door_status_label.text = f"Inner doors {action}"
        self.refresh()

    def _on_door(self, floor: int, open_doors: bool) -> None:
        if not self._doors:
            return
        if self._doors.is_busy():
            if self._door_status_label:
                self._door_status_label.text = "Wait for trip or motion to finish"
            return
        if open_doors:
            result = self._doors.request_open_floor(floor)
        else:
            result = self._doors.request_close_floor(floor)
        if self._door_status_label:
            if "error" in result:
                self._door_status_label.text = result["error"]
            elif result.get("syncedCarDoors"):
                self._door_status_label.text = (
                    f"Floor {floor}: outer + inner doors moving"
                )
            elif result.get("carDoorError"):
                self._door_status_label.text = (
                    f"Outer moving; inner: {result['carDoorError']}"
                )
            elif result.get("elevatorFloor") != floor:
                self._door_status_label.text = (
                    f"Floor {floor} outer only (cab on floor {result.get('elevatorFloor')})"
                )
        self.refresh()
