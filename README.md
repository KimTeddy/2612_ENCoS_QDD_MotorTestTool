[![English](https://img.shields.io/badge/English-1f6feb?style=for-the-badge)](#encos-qdd-motor-test-tool) [![한국어](https://img.shields.io/badge/%ED%95%9C%EA%B5%AD%EC%96%B4-1f6feb?style=for-the-badge)](#encos-qdd-모터-테스트-툴)

# ENCoS QDD Motor Test Tool

A Windows program for driving and testing the ENCoS QDD motor **EC-A13715-P1-12.67** through the ENCoS USB-CAN adapter.
It works as a GUI, a command-line tool (CLI), and a Python library.

![Main window: servo position plus a sine wave on the virtual motor](docs/images/en/main.png)

With the manufacturer's tool (MotorTool V1.25), the motor stopped and the link looked dead while the window was being resized or moved.
This program runs communication and control in their own threads, separate from the GUI, so commands keep flowing even when the GUI is busy ([section 8](#8-design-why-it-does-not-drop-out)).

- **Control:** servo position / servo speed / current / torque / force-position modes, waveform generator (sine, square, triangle)
- **Safety:** E-STOP (Esc / Space, holds speed 0), soft safety limits, control is released when the link drops and the link recovers automatically
- **Recording:** 1–4 live plots, CSV data recording (1–1000 Hz), raw CAN log
- **CSV viewer:** open recorded files and inspect them with zoom, cursor values and min / max / mean, built in or as a separate `ENCoSViewer.exe`
- **Query / settings / diagnostics:** all parameters, PVT ranges, PID, zero, ID, response rate, RTT, max command gap, LOST count
- **Other:** English / Korean UI, a virtual motor (SIM) for practicing without hardware

Design notes: [docs/PLAN.md](docs/PLAN.md) · Release procedure: [docs/RELEASE.md](docs/RELEASE.md) (both in Korean)

---

## Real-motor test (2026-12-21)

Screen recordings of a real EC-A13715-P1-12.67 driven through the USB-CAN adapter in **servo speed mode** (real time, trimmed and scaled down; the UI is in Korean).
So far only servo speed control has been tested on the real motor. Servo position, current, torque and force-position modes have been checked only against the virtual motor.

**Start:** setpoint 5 rpm, current limit 5 A. After [▶ Start / Apply] the measured speed goes straight to about 5 rpm and the position rises at a steady rate.

![Real motor: servo speed control starting at 5 rpm](docs/images/demo/speed_test_start.gif)

**Stop:** [■ Stop] (0 A). The mode changes to Idle and the motor stops; the position holds at 1308.68°.

![Real motor: stopping with the Stop button](docs/images/demo/speed_test_stop.gif)

| Item | Result |
|---|---|
| Setpoint / measured speed | 5 rpm / 4.5–5.5 rpm (average 5.0 rpm: 1138.6° in 37.9 s) |
| Phase current | about 1.2–1.5 A |
| Run | 37.9 s, 170.11° → 1308.68° (about 3.2 turns) |
| Communication | send rate about 80–150 Hz, RTT 5.5–7 ms, response rate about 98%, max command gap 77.9 ms, LOST 0 |

On the real motor the send rate stays below the configured 200 Hz because each command waits for its reply (RTT about 7 ms).
The max command gap stayed far below the 300 ms LOST threshold and the motor's 500 ms CAN timeout.

---

## 1. Installation

### Option A: download a release (no Python needed, recommended)
1. From [Releases](https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool/releases), download one of the two zips and unzip it (Windows 10/11, 64-bit).

   | File | Contents | Pick it if |
   |---|---|---|
   | `ENCoSMotor-v<version>-win64-integrated.zip` | `ENCoSMotor.exe` with the CSV viewer as a tab, `encos-cli.exe` | You want one program for running the motor and viewing data (recommended) |
   | `ENCoSMotor-v<version>-win64-separate.zip` | `ENCoSMotor.exe` without the viewer tab, a separate `ENCoSViewer.exe`, `encos-cli.exe` | You want the viewer as its own program, for example to look at data in its own window or on another PC |

2. Run `ENCoSMotor\ENCoSMotor.exe` (GUI), `ENCoSViewer.exe` (CSV viewer, separate build only) or `encos-cli.exe` (command line).
3. If a "Windows protected your PC" dialog appears, click **More info → Run anyway**. The exe is not code-signed, which is why Windows warns.

To build it yourself, run `tools\build_exe.bat`. It creates `dist\integrated\ENCoSMotor\` and `dist\separate\ENCoSMotor\` (about 145 MB each); copy a whole `ENCoSMotor` folder to use it.

### Option B: run with Python
1. Install Python 3.10–3.13 (or [uv](https://docs.astral.sh/uv/)).
2. Copy this folder (without the `.venv`, `dist` and `build` folders).
3. Double-click `run_gui.bat`. The first run creates a virtual environment and installs the packages (internet required).

```
run_gui.bat            normal start
run_gui.bat --sim      connect to the virtual motor right away (practice without hardware)
run_cli.bat ports      list serial ports
run_viewer.bat         CSV viewer (you can drop a CSV file onto it)
```

The exe takes the same options (for example `ENCoSMotor.exe --sim`).

### Preparing the USB-CAN adapter
- Set the switch on the right side of the adapter to **CAN** (not CAN FD).
- If no port shows up, install the serial driver that came with the adapter.

---

## 2. Screen layout

![Screen layout: numbered areas](docs/images/en/overview.png)

| No. | Area | What it does |
|---|---|---|
| ① | Connection bar | Choose the port and motor ID and connect. An LED shows the link state → [3.1](#31-connecting) |
| ② | E-STOP | Emergency stop that works at any time (Esc / Space) → [3.4](#34-stop-and-e-stop) |
| ③ | Motor status | Position, speed, current, temperatures, control mode, error → [3.2](#32-motor-status) |
| ④ | Control | Mode and setpoints, waveform generator, start / stop → [3.3](#33-control) |
| ⑤ | Safety limits | Upper limits on the commands the PC sends → [3.5](#35-safety-limits) |
| ⑥ | Right-hand tabs | Live plot · Data recording · Query / Settings · Diagnostics · Data viewer (integrated build) → [3.6](#36-live-plot) to [3.9](#39-diagnostics), [3.11](#311-csv-viewer) |
| ⑦ | Display language | English / 한국어 → [3.10](#310-display-language) |
| ⑧ | Event log | Connection, control start/stop, errors and setting results in time order (warnings in orange, errors in red) |
| ⑨ | Status bar | Always shows send rate, RTT, response rate, max command gap and LOST count |

---

## 3. Usage

### 3.1 Connecting

![Connection bar](docs/images/en/connection.png)

| No. | Item | Description |
|---|---|---|
| ① | Port | COM port of the USB-CAN adapter. **SIM** at the end of the list is the virtual motor. ↻ refreshes the list |
| ② | Baud | Serial speed between the PC and the adapter (default 115200) |
| ③ | Model | Motor model. Its PVT ranges are used as defaults |
| ④ | Motor ID | CAN ID of the motor to control (default 1) |
| ⑤ | Connect / Disconnect | Disconnecting while the motor is under control first asks whether to stop it (0 A) |
| ⑥ | Query ID | Queries the ID of the motor on the bus (with only one motor connected) |
| ⑦ | Link state | Green **Online** means ready. Yellow: Waiting for motor. Red: Motor not responding (LOST) / Serial port error (reconnecting) |

- **If it stays at yellow "Waiting for motor"**, use ⑥ [Query ID] to find the actual ID. A different ID found on the bus is shown in the link state and in the log.
- After connecting, the program reads the PVT ranges configured in the motor (manual Table 9-1) and applies them to input ranges and scaling.

### 3.2 Motor status

![Motor status](docs/images/en/status.png)

| No. | Item | Description |
|---|---|---|
| ① | Position / Speed | Large text in ° and rpm, small text below in rad and rad/s |
| ② | Phase current / Est. torque / temperatures | Est. torque = phase current × Kt. Motor temperature and MOS (driver) temperature |
| ③ | Mode / FB age / Error | Mode badge: blue = under control, orange = Hold (HOLD), gray = Idle. FB age is the time since the last feedback. An error is shown on a red background |
| ④ | Setpoint | The setpoint currently sent to the motor (plus the waveform, if one is added) |

### 3.3 Control

![Control panel](docs/images/en/control.png)

| No. | Item | Description |
|---|---|---|
| ① | Mode tabs | Servo position / Servo speed / Current / Torque / Force-position |
| ② | Setpoints | Inputs for the selected mode (table below) |
| ③ | Waveform generator | When checked, adds a sine, square or triangle wave to the main setpoint. The amplitude uses the main setpoint's unit. It is computed in the control thread, so it stays smooth regardless of the GUI |
| ④ | Apply changes immediately | When on, edited values take effect at once while running in the same mode |
| ⑤ | ▶ Start / Apply | Starts control in the selected mode or applies edited values (**Ctrl+Enter**) |
| ⑥ | ■ Stop | 0 A, free-running |
| ⑦ | ⛔ E-STOP | Holds speed at 0 rpm (same as ② at the top, **Esc / Space**) |

| Mode | Inputs | Notes |
|---|---|---|
| Servo position | Position setpoint (°), Move speed (rpm), Current limit (A) | [To current position] copies the present position into the setpoint. Setpoints beyond ±180° move multi-turn (the turn count resets on power cycle) |
| Servo speed | Speed setpoint (rpm, +/− direction), Current limit (A) | Output shaft speed |
| Current | Current setpoint (A) | ⚠ With no load, the motor accelerates to full speed |
| Torque | Torque setpoint (Nm) | ⚠ With no load, the motor accelerates to full speed |
| Force-position | KP, KD, Position setpoint (°), Speed setpoint (rad/s), Feedforward torque (Nm) | No-load reference: KP 15, KD 0.5. Starting with a setpoint more than 15° away from the current position asks for confirmation. See the [warning in 3.5](#35-safety-limits) |

The maximum of each input follows the safety limits (3.5) and the motor's PVT ranges.

### 3.4 Stop and E-STOP
- **[■ Stop]**: 0 A, free-running.
- **⛔ E-STOP** (button at the top right, button at the bottom of the control panel, **Esc / Space**): holds the servo speed at 0 rpm (the braking method the manual recommends).
  - The keys work even while the cursor is in a number field or a confirmation dialog is open while the motor is running. While a dialog is open you cannot click the button with the mouse, so use **Esc**.
  - In text fields such as a save path, Space types a space, so use **Esc**.
- When a motor error (overheating and so on) occurs, the program switches to Hold (HOLD) by default ("Action on motor error" in [3.9](#39-diagnostics)).
- While a motor error is still active, starting is refused. Start again after the error clears.

### 3.5 Safety limits

![Safety limits](docs/images/en/safety.png)

| No. | Item | Description |
|---|---|---|
| ① | Max current / torque / speed, HOLD cur. limit | Conservative defaults: 10 A / 20 Nm / 30 rpm. The HOLD current limit (default 20 A) caps the current used while E-STOP holds speed 0 |
| ② | Position limit | When the position leaves the range, speed / current / torque modes switch to Hold (HOLD) |
| ③ | Apply | Changes take effect only after you click it. Values beyond the model's limits are clamped automatically |

> [!WARNING]
> **In force-position mode, the current does not follow the max current limit.**
> The motor itself computes `current = KP·Δposition + KD·Δspeed + feedforward torque ÷ Kt` (manual 4.1).
> The safety limits apply only to the position setpoint, speed setpoint and feedforward torque that the PC sends; the current from the KP and KD terms can reach the motor's PVT current range (±220 A).
> Keep the position setpoint close to the current position and start with a small KP.

### 3.6 Live plot

![Live plot tab](docs/images/en/plot.png)

| No. | Item | Description |
|---|---|---|
| ① | Window | 5 / 10 / 30 / 60 / 120 s |
| ② | Plots | 1–4. The selected data and the number of plots are kept for the next run |
| ③ | Pause / Show setpoint / Clear | The setpoint is drawn as an orange dashed line |
| ④ | ▶ Live | Leaves a zoomed or panned view and follows the newest data again |
| ⑤ | View state | Live / Paused / Frozen, visible width, number of points, feedback rate |
| ⑥ | ● Record CSV | Starts / stops recording with the settings of the Data recording tab (3.7) |
| ⑦ | Data selection | Chosen per plot: position (°/rad), speed (rpm/rad/s), phase current, est. torque, position/speed error (setpoint − measured), motor/MOS temperature |
| ⑧ | Legend | Solid line = measured, orange dashed line = setpoint |

Over a plot, the **mouse wheel zooms the time axis** and **dragging pans it**. The vertical axis fits the visible data automatically.
- Zooming out shows past data (about 10 minutes at 200 Hz) while still following live data.
- Zooming in or panning to the left (the past) freezes on that range so you can inspect it. Return with ④ **[▶ Live]**.

### 3.7 Data recording (CSV)

![Data recording tab](docs/images/en/record.png)

| No. | Item | Description |
|---|---|---|
| ① | Data to save and column order | Checked items become CSV columns in numbered order from the top. Drag and drop to reorder. A newly checked item goes to the end of the checked group (the last column) |
| ② | ▲ Up / ▼ Down | Moves the selected item |
| ③ | Select all / Select none / Defaults | |
| ④ | Sampling rate | 1–1000 Hz. Each period, the latest values at that moment are saved as one row |
| ⑤ | Save folder | By default `data\` inside the program folder. [Change…], [Default folder], [Open] |
| ⑥ | File name / Column order | Preview of the file name and header the current settings will produce |
| ⑦ | ● Start recording | Turns into **■ Stop recording**. Same as button ⑥ on the Live plot tab |
| ⑧ | Open in viewer | Opens the last recorded file in the CSV viewer: the Data viewer tab (integrated build) or `ENCoSViewer.exe` (separate build) → [3.11](#311-csv-viewer) |

**File name**: `YYMMDD_HHMM_<sampling rate>Hz_<name1>+<name2>+....csv`
- Example: `261217_1530_100Hz_t+pos_deg+spd_rpm+cur_A.csv`
- The time is when recording started. If a file with the same name exists, it is not overwritten; `_2`, `_3` is appended.
- The first line is the header (names below). Missing values are left empty (for example the position setpoint in servo speed mode).

| Name | Content | Unit |
|---|---|---|
| `t` | Time (recording start = 0, actual sampling time) | s |
| `pos_deg` / `pos_rad` | Position | ° / rad |
| `spd_rpm` / `spd_rads` | Speed | rpm / rad/s |
| `cur_A` | Phase current | A |
| `tq_Nm` | Estimated torque (current × Kt) | Nm |
| `pos_ref_deg`, `spd_ref_rpm`, `cur_ref_A`, `tq_ref_Nm` | Position / speed / current / torque setpoint (only in the matching mode; in current and torque modes both `cur_ref_A` and `tq_ref_Nm` are filled, converted with Kt) | °, rpm, A, Nm |
| `temp_motor_C`, `temp_mos_C` | Motor / MOS temperature | °C |
| `mode` | Control mode number: 0 idle, 1 force-position, 2 servo position, 3 servo speed, 4 current, 5 torque, 6 hold (HOLD) | |
| `err` | Motor error code (0 = OK) | |
| `fb_age_ms` | How many ms old the feedback in that row is | ms |

**Choosing the sampling rate**: feedback updates at these rates (with a 200 Hz control rate).
- Force-position mode: position, speed and current all at about 200 Hz
- Servo position / servo speed / current / torque modes: position and speed at about 80 Hz each (the reply types alternate)
- Idle (stopped): about 10 Hz

A sampling rate above these just repeats the same values.
If the PC stalls for more than one period, the missed samples are skipped rather than written in a burst (they show up as gaps in the `t` column, and the event log records how many).

### 3.8 Query / Settings

![Query / Settings tab](docs/images/en/settings.png)

| No. | Item | Description |
|---|---|---|
| ① | Query all parameters | Reads 21 items, from position, speed and current to PVT ranges, version, CAN timeout, PID and encoder |
| ② | Sync PVT ranges (motor → app) | Reads the motor's PVT ranges and Kt again and applies them (done once automatically on connect) |
| ③ | Result table | Query results. Values whose reply carries an error flag are shown in red |
| ④ | ID / zero | Query motor ID on bus, Change ID, Reset ID (→ 1), Set current position as zero (optionally with an offset angle). **Only while the motor is stopped.** The 500 ms wait after these commands is automatic (manual 3.5) |
| ⑤ | Advanced settings | Check the box to unlock. Acceleration, CAN timeout, Kt, PVT ranges, current/speed/position loop gains and zero offset, each with [Read] / [Write]. Wrong values can make the motor behave dangerously |

### 3.9 Diagnostics

![Diagnostics tab](docs/images/en/diagnostics.png)

| No. | Item | Description |
|---|---|---|
| ① | Motor communication statistics | Requests / responses / missed, recent response rate, RTT, **max command gap**, send rate, LOST count and more |
| ② | Serial statistics | Frames and bytes between the PC and the adapter, checksum errors, bytes discarded by resync, port errors / reconnects |
| ③ | Reset statistics | |
| ④ | Control loop settings | Control rate (default 200 Hz), response timeout (20 ms), LOST threshold (300 ms), action on motor error (HOLD, recommended / Disable control (0 A) / Do nothing) |
| ⑤ | Raw CAN log | Writes every sent and received frame with timestamps to `logs\raw_*.log` |
| ⑥ | Dropout troubleshooting guide | Same content as [section 5](#5-troubleshooting-dropouts-lost) |

The program log is saved to `logs\encos_gui.log` in the program folder.

### 3.10 Display language

<img src="docs/images/en/language.png" alt="Korean UI" width="720">

- Choose **English / 한국어** with 🌐 at the right end of the right-hand tab bar ([section 2](#2-screen-layout) ⑦). The default is Korean; your choice is kept for the next run.
- The window switches to the new language right away while staying connected to the motor (window size, inputs, plot settings and a running CSV recording are kept).
- While the motor is under control (including E-STOP HOLD), the language selector is disabled. Click [■ Stop] first.
- Lines already in the event log stay in the language they were written in. CLI output and CSV headers are the same in both languages.
- To choose at startup: `ENCoSMotor.exe --lang en` (or `run_gui.bat --lang en`)

### 3.11 CSV viewer

![CSV viewer](docs/images/en/viewer.png)

| No. | Item | Description |
|---|---|---|
| ① | Open… | Opens a CSV file. You can also drop a file onto the window |
| ② | File name | Hover over it to see the full path |
| ③ | File info | Number of rows, recorded time and sampling rate |
| ④ | Plots / Show setpoint / Show all | 1–4 plots, setpoint overlaid as an orange dashed line, [Show all] returns to the whole file |
| ⑤ | Column | The column shown in each plot. Measured columns come first; setpoint columns are overlaid on their measured column instead of getting a plot of their own |
| ⑥ | Cursor value | Value at the mouse position (with the setpoint). A dotted line marks that time in every plot |
| ⑦ | Visible range | Min / max / mean of the part currently shown |

- **Where it is:** the **Data viewer** tab in the integrated build, or `ENCoSViewer.exe` in the separate build (the same screen in its own window, with its own 🌐 language selector).
- **Opening a file:** [Open…], dropping a file onto the window, [Open in viewer] on the Data recording tab after a recording, or `ENCoSViewer.exe file.csv`.
- **Moving around:** the mouse wheel zooms the time axis and dragging pans it; the vertical axis follows the visible data, as in the live plot.
- **Files it reads:** files recorded by this program, and any CSV whose first line holds column names. Empty cells are left out, and a last line cut off by an interrupted recording is skipped (counted in ③).
- Large files load in the background, so the window keeps responding while a file opens.

---

## 4. First hardware connection checklist

0. Turn on the motor power (20–57 V, rated 48 V) and wait **at least 5 seconds** before connecting (manual 3.5: driver start-up time).
1. Connect → check Online → Query / Settings tab **[Query all parameters]**. Check that the PVT ranges match these values:
   - KP 0–500, KD 0–50, position ±12.5 rad, speed ±18 rad/s, torque ±320, current ±220, Kt 2.5 (manual Table 9-1, EC-A13715-P1-12.67)
   - **SW/HW version**: check that the order matches the version shown in the manufacturer's MotorTool (the manual is ambiguous).
2. Test in small steps in this order: current 1 A → servo speed 10 rpm → servo position ±30° → force-position (KP 15, KD 0.5).
3. While the motor is running, resize, move and minimize the window, and check that the **max command gap** on the Diagnostics tab stays small.
4. In Advanced settings, write the **acceleration** once with its current value. "Setting 0x01 OK" in the event log means it works.
   - In manual 9.2.1 the field table (C1, with reply) and the example (C0) disagree, so the program tries C1 then C0 and uses the format that replies.
5. After 30 minutes of continuous running, check the response rate (≥ 99.9%) and the LOST count (0).

---

## 5. Troubleshooting dropouts (LOST)

Use the numbers on the Diagnostics tab to find the cause.

| Symptom | Cause and what to check |
|---|---|
| LOST occurs while the **max command gap** is small and the send rate is normal | The PC keeps sending, so the problem is in the **adapter ↔ motor CAN segment**. Check the **120 Ω termination** (about 60 Ω between CANH and CANL with the power off), wiring and connector contact, and the adapter's CAN/CANFD switch |
| After recovering from LOST, the position or turn count was reset | The motor rebooted. Check the power supply (voltage drop, regenerative energy). With a lab power supply, a large capacitor is recommended (manual 3.4) |
| Error code 3 / 4 (overvoltage / undervoltage) | Power supply problem |
| Checksum errors or resync bytes increase | USB quality between the PC and the adapter (cable, hub) |
| Port errors / reconnects increase | The USB connection itself drops. Check the Windows USB power-saving settings and the cable |

When a problem reproduces, turn on the **raw CAN log** to record every sent and received frame with timestamps.

---

## 6. Command-line tool (CLI)

```
run_cli.bat ports                                       list ports
run_cli.bat --port COM5 id                              query motor ID
run_cli.bat --port COM5 --id 1 ping --count 500         measure response rate / RTT
run_cli.bat --port COM5 --id 1 query                    PVT ranges + all parameters
run_cli.bat --port COM5 --id 1 monitor                  status monitor (does not change the motor state)
run_cli.bat --port COM5 --id 1 run --mode speed --value 10 --current-limit 5 --duration 5
run_cli.bat --port COM5 --id 1 run --mode speed --value 0 --duration 1800 --report 10 --raw-log   (30-minute stability test)
run_cli.bat --port COM5 --id 1 run --mode position --value 30 --duration 5 --csv --csv-rate 200 --csv-fields t,pos_deg,pos_ref_deg,cur_A
```

- With the exe, use `encos-cli.exe` instead of `run_cli.bat`. To try it without hardware, pass `--sim` instead of `--port COM5`.
- `run` modes: `position` (deg) / `speed` (rpm) / `current` (A) / `torque` (Nm) / `fph` (deg, `--kp --kd --tff`)
- `--csv`: CSV recording like the Data recording tab. `--csv-rate` sampling rate (default 100), `--csv-fields` columns and order, `--csv-dir` folder (default `data`)
- When it finishes or you press Ctrl+C, control is released automatically (0 A).
- CLI output is in Korean regardless of the GUI language.

---

## 7. Using it as a library

```python
from encos import Bus, Motor, ServoPosition, ServoSpeed, ForcePosition, SafetyLimits
import math, time

with Bus("COM5") as bus:
    m = Motor(bus, motor_id=1, rate_hz=200,
              safety=SafetyLimits(max_current_a=20, max_torque_nm=50, max_speed_rpm=60))
    m.start()                       # background control loop (keepalive)
    while m.link.value != "online":
        time.sleep(0.05)
    m.sync_limits()                 # apply the PVT ranges / Kt configured in the motor

    m.enable(ServoPosition(pos_deg=90, speed_rpm=20, current_limit_a=10))
    time.sleep(3)
    s = m.snapshot()
    print(s.position_deg, s.speed_rpm, s.current_a, s.error_text, s.comm.response_rate_recent)

    m.update(ServoPosition(pos_deg=0, speed_rpm=20, current_limit_a=10))   # change the setpoint
    m.enable(ForcePosition(kp=15, kd=0.5, pos_rad=0.0))                     # switch mode
    m.disable()                     # 0 A, free-running
    m.close()
```

- One-shot commands: `m.query(code)`, `m.query_all()`, `m.set_zero()`, `m.set_id(n)`, `m.set_can_timeout(ms)`, `m.set_acceleration()`, `m.set_speed_pi()` and more
- Low level: `encos.protocol` (payload encoding/decoding, no I/O), `bus.request(can_id, data, match, timeout)`
- Developing without hardware: `from encos.simulator import SimTransport; Bus(transport=SimTransport())`
- CSV recording: `rec = CsvRecorder(m, ["t", "pos_deg", "cur_A"], rate_hz=100, folder="data"); rec.start(); ...; rec.stop()` (`from encos.recorder import CsvRecorder`)
- Reading a recorded CSV: `d = load_record_csv(path); d.x, d.column("pos_deg")` (numpy arrays, empty cells = NaN; `from encos.recorder import load_record_csv`)

---

## 8. Design: why it does not drop out

**Why the link dropped.** The motor **stops by itself if it receives no control command for 500 ms** (manual 3.5, CAN timeout protection).
It works in question-and-answer fashion, so no command means no feedback either, and on the PC side it looks as if the adapter ↔ motor link died.
MotorTool.exe sends control commands and reads the serial port from **timers on the GUI thread**.
While Windows holds the GUI thread during a window resize or close, sending stops and the 500 ms timeout trips.

**How this program handles it**

| Item | Details |
|---|---|
| Communication / control separated from the GUI | A dedicated serial receive thread plus a dedicated control thread (independent of Qt). The GUI only reads the state at 30 Hz |
| Fixed-rate sending | 200 Hz by default; one command, then wait for its reply (avoids overloading the adapter / bus) |
| Measured (virtual motor) | 200 Hz while continuously resizing the window, 200 Hz while the GUI is frozen for 2 s (max gap 5.8 ms), 168 Hz with the GUI at 100% CPU (max gap 8 ms) |
| Dropout detection / recovery | No reply for 300 ms → LOST, control released. When replies return, the link goes back to Online automatically (motion does not resume by itself) |
| Port errors | On a USB serial error, reconnects automatically every second |
| Error handling | On a motor error code, switches to HOLD (holds speed 0). A GUI exception does not stop the program or communication |
| Diagnostics | Response rate, RTT, max command gap, LOST count, checksum errors, raw CAN log |

---

## 9. Protocol notes (differences from the manual and pitfalls)

- Serial frame: `AA | ID_H | ID_L | LEN(=data+5) | DATA | SUM&0xFF`, 115200-8N1. CAN 1 Mbps standard frames.
- **Typo in the manual**: in the position range example `C0 07 FA 1E 04 E2`, −12.5 rad (−1250) should be `FB 1E`.
- First byte of query commands: the manual V1.19 example uses `0xE1`, the older demo `0xE0`. If there is no reply, the program switches automatically.
- Position in Type1 feedback saturates at the PVT range (±12.5 rad ≈ ±716°). Servo modes use Type2 (float, deg).
- The 500 ms wait after setting zero or the ID is applied automatically.
- Bugs fixed relative to the manufacturer's Python demo:
  - Missing byte masking (exception in the servo position command)
  - Wrong encoding of negative currents
  - Feedback current interpreted as unsigned

---

## 10. Development

```
encos/            Core library, no Qt dependency
  models.py       PVT ranges per model (all models in Table 9-1)
  protocol.py     CAN command/feedback encoding and decoding (pure functions)
  framing.py      0xAA serial framing + resynchronizing decoder
  transport.py    pyserial port
  bus.py          RX thread, request/reply matching, auto-reconnect, event log
  motor.py        Control loop, state machine, query/settings API
  simulator.py    Virtual adapter + motor (fault injection supported)
  recorder.py     CSV data recording (fixed sampling rate) and reading (load_record_csv) / raw CAN log
  i18n.py         Translation: tr("Korean source text") → selected language (i18n_en.py = English library messages)
encos_gui/        PySide6 + pyqtgraph GUI (i18n_en/ = English UI translations)
  panels/viewer.py   CSV viewer panel (Data viewer tab and ENCoSViewer)
  viewer_app.py      standalone CSV viewer (ENCoSViewer.exe, run_viewer.bat)
tools/cli.py      Command-line tool
tools/i18n_check.py        Finds missing translations
tools/make_screenshots.py  README screenshots (docs/images/en, docs/images/ko)
assets/encos.ico  App icon (drawing: encos_gui/icon.py, rebuild: python -m tools.make_icon)
tools/build_exe.bat, tools/encos.spec   exe build (integrated and separate; tools/entry_gui_separate.py = ENCoSMotor.exe of the separate build)
tests/            pytest (manual example frames + simulator integration tests + English UI checks)
```

- **Tests**: `.venv\Scripts\python -m pytest`
- **Translation**: wrap new UI text in `tr("Korean source text")` and add the English to `encos_gui/i18n_en/*.py` (library messages: `encos/i18n_en.py`).
  Constants built once at import time are marked with `N_("...")` and passed through `tr()` where they are displayed.
  `.venv\Scripts\python -m tools.i18n_check` finds missing translations.
- **Screenshots**: after changing the screen layout, run `.venv\Scripts\python -m tools.make_screenshots` to regenerate `docs/images/en/` and `docs/images/ko/`, then commit them.
  It captures the real GUI on the virtual motor and draws the numbers. The numbers in the images match the ①②… explanations in this document (both languages), so check both when you move a widget.
- **Reference material**: the manual V1.19EAP and the manufacturer's C/Python demos are kept in a `자료/` folder (not in the repository for redistribution reasons).

---

## 11. License

- The source code is released under the [MIT License](LICENSE) (Copyright (c) 2026 KimTeddy).
- The Windows release also contains third-party software under its own licenses: Qt and Qt for Python (PySide6) under LGPL-3.0, the Python runtime, NumPy, pyqtgraph, pySerial and colorama.
  See [licenses/THIRD_PARTY_NOTICES.md](licenses/THIRD_PARTY_NOTICES.md); the same files are included in the release zip.
- The manufacturer's manual and demo code are not included in this repository.

---

[![English](https://img.shields.io/badge/English-1f6feb?style=for-the-badge)](#encos-qdd-motor-test-tool) [![한국어](https://img.shields.io/badge/%ED%95%9C%EA%B5%AD%EC%96%B4-1f6feb?style=for-the-badge)](#encos-qdd-모터-테스트-툴)

# ENCoS QDD 모터 테스트 툴

ENCoS QDD 모터 **EC-A13715-P1-12.67** 을 ENCoS USB-CAN 모듈로 구동하고 시험하는 Windows 프로그램입니다.
GUI, 명령줄 도구(CLI), 파이썬 라이브러리로 쓸 수 있습니다.

![메인 화면: 가상 모터로 서보 위치 + 사인파를 실행하는 모습](docs/images/ko/main.png)

제조사 툴(MotorTool V1.25)은 창 크기를 조절하거나 창을 옮기는 동안 모터가 멈추고 연결이 끊긴 것처럼 보였습니다.
이 프로그램은 통신과 제어를 화면과 분리한 별도 스레드에서 돌려, 화면이 바빠도 명령이 끊기지 않습니다 ([8장](#8-설계-끊기지-않는-구조)).

- **제어:** 서보 위치 / 서보 속도 / 전류 / 토크 / 힘-위치 모드, 파형 발생기(사인·사각·삼각)
- **안전:** 비상정지(Esc / Space, 속도 0 유지), 소프트 안전 제한, 통신이 끊기면 제어 해제 후 자동 복구
- **기록:** 실시간 그래프 1\~4개, CSV 데이터 기록(1\~1000 Hz), raw CAN 로그
- **CSV 뷰어:** 기록한 파일을 열어 확대·커서 값·최소/최대/평균으로 살펴봄. 프로그램에 들어 있는 판과 따로 쓰는 `ENCoSViewer.exe` 판이 있음
- **조회 / 설정 / 진단:** 전체 파라미터, PVT 범위·PID·영점·ID, 응답률·RTT·최대 명령 간격·LOST 횟수
- **기타:** 한국어 / English 화면, 하드웨어 없이 연습하는 가상 모터(SIM)

설계 문서: [docs/PLAN.md](docs/PLAN.md) · 배포 절차: [docs/RELEASE.md](docs/RELEASE.md)

---

## 실제 모터 작동 테스트 (2026-12-21)

EC-A13715-P1-12.67 실물을 USB-CAN 모듈로 연결해 **서보 속도 모드**로 돌린 화면 녹화입니다 (실시간 1배속, 앞뒤를 자르고 크기만 줄임).
실물로 확인한 것은 지금까지 서보 속도 제어뿐입니다. 서보 위치, 전류, 토크, 힘-위치 모드는 가상 모터로만 확인했습니다.

**시작:** 목표 속도 5 rpm, 전류 제한 5 A. [▶ 시작 / 적용] 을 누르면 측정 속도가 바로 약 5 rpm 이 되고 위치가 일정하게 늘어납니다.

![실제 모터: 서보 속도 5 rpm 으로 시작](docs/images/demo/speed_test_start.gif)

**정지:** [■ 정지] (0 A). 제어 모드가 비활성으로 바뀌고 모터가 멈춥니다. 위치는 1308.68° 에서 그대로입니다.

![실제 모터: 정지 버튼으로 멈춤](docs/images/demo/speed_test_stop.gif)

| 항목 | 결과 |
|---|---|
| 목표 / 측정 속도 | 5 rpm / 4.5\~5.5 rpm (평균 5.0 rpm: 37.9 초 동안 1138.6°) |
| 상전류 | 약 1.2\~1.5 A |
| 운전 | 37.9 초, 170.11° → 1308.68° (약 3.2 바퀴) |
| 통신 | 송신 약 80\~150 Hz, RTT 5.5\~7 ms, 응답률 약 98%, 최대 명령 간격 77.9 ms, LOST 0 |

실물에서는 명령마다 응답을 기다리므로(RTT 약 7 ms) 송신 주기가 설정값 200 Hz 보다 낮습니다.
최대 명령 간격은 LOST 판정(300 ms)과 모터 CAN 타임아웃(500 ms)보다 훨씬 짧았습니다.

---

## 1. 설치와 실행

### 방법 A: 릴리스에서 받기 (Python 불필요, 권장)
1. [Releases](https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool/releases) 에서 zip 두 개 중 하나를 받아 압축을 풉니다 (Windows 10/11 64비트).

   | 파일 | 들어 있는 것 | 이럴 때 |
   |---|---|---|
   | `ENCoSMotor-v<버전>-win64-integrated.zip` | CSV 뷰어가 탭으로 들어 있는 `ENCoSMotor.exe`, `encos-cli.exe` | 모터 구동과 데이터 보기를 한 프로그램으로 할 때 (권장) |
   | `ENCoSMotor-v<버전>-win64-separate.zip` | 뷰어 탭이 없는 `ENCoSMotor.exe`, 따로 실행하는 `ENCoSViewer.exe`, `encos-cli.exe` | 뷰어를 별도 프로그램으로 쓰고 싶을 때 (따로 띄운 창이나 다른 PC 에서 데이터 보기) |

2. `ENCoSMotor\ENCoSMotor.exe` (GUI), `ENCoSViewer.exe` (CSV 뷰어, 분리판만) 또는 `encos-cli.exe` (명령줄) 를 실행합니다.
3. "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행** 을 누릅니다. 코드 서명이 없는 exe 라서 나오는 경고입니다.

직접 빌드하려면 `tools\build_exe.bat` 을 실행합니다. `dist\integrated\ENCoSMotor\` 와 `dist\separate\ENCoSMotor\` (각각 약 145 MB)가 생기며, `ENCoSMotor` 폴더를 통째로 복사해 씁니다.

### 방법 B: Python 으로 실행
1. Python 3.10\~3.13 (또는 [uv](https://docs.astral.sh/uv/)) 을 설치합니다.
2. 이 폴더를 복사합니다 (`.venv`, `dist`, `build` 폴더는 빼고).
3. `run_gui.bat` 을 더블클릭합니다. 처음 한 번만 가상환경을 만들고 패키지를 설치합니다 (인터넷 필요).

```
run_gui.bat            일반 실행
run_gui.bat --sim      가상 모터로 바로 연결 (하드웨어 없이 연습)
run_cli.bat ports      시리얼 포트 목록
run_viewer.bat         CSV 뷰어 (CSV 파일을 끌어다 놓아도 됨)
```

exe 도 같은 옵션을 받습니다 (예: `ENCoSMotor.exe --sim`).

### USB-CAN 모듈 준비
- 모듈 오른쪽 스위치를 **CAN** 으로 둡니다 (CAN FD 아님).
- 포트가 안 보이면 모듈에 동봉된 시리얼 드라이버를 설치합니다.

---

## 2. 화면 구성

![화면 구성: 번호별 영역](docs/images/ko/overview.png)

| 번호 | 영역 | 하는 일 |
|---|---|---|
| ① | 연결 바 | 포트·모터 ID 를 고르고 연결합니다. 통신 상태를 LED 로 표시 → [3.1](#31-연결) |
| ② | 비상정지 | 언제든 누르는 비상정지 (Esc / Space) → [3.4](#34-정지와-비상정지) |
| ③ | 모터 상태 | 위치, 속도, 전류, 온도, 제어 모드, 오류 → [3.2](#32-모터-상태) |
| ④ | 제어 | 모드와 목표값, 파형 발생기, 시작 / 정지 → [3.3](#33-제어) |
| ⑤ | 안전 제한 | PC 가 보내는 명령의 상한 → [3.5](#35-안전-제한) |
| ⑥ | 오른쪽 탭 | 실시간 그래프 · 데이터 기록 · 조회 / 설정 · 통신 진단 · 데이터 보기(통합판) → [3.6](#36-실시간-그래프) \~ [3.9](#39-통신-진단), [3.11](#311-csv-뷰어) |
| ⑦ | 화면 언어 | 한국어 / English → [3.10](#310-화면-언어) |
| ⑧ | 이벤트 로그 | 연결, 제어 시작·정지, 오류, 설정 결과가 시간순으로 남습니다 (경고는 주황, 오류는 빨강) |
| ⑨ | 상태 표시줄 | 송신 주기, RTT, 응답률, 최대 명령 간격, LOST 횟수를 항상 표시 |

---

## 3. 사용법

### 3.1 연결

![연결 바](docs/images/ko/connection.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 포트 | USB-CAN 모듈의 COM 포트. 목록 맨 끝의 **SIM** 은 가상 모터입니다. ↻ 는 목록 새로고침 |
| ② | 보드레이트 | PC ↔ 모듈 시리얼 속도 (기본 115200) |
| ③ | 모델 | 모터 모델. 모델별 PVT 범위를 기본값으로 씁니다 |
| ④ | 모터 ID | 제어할 모터의 CAN ID (기본 1) |
| ⑤ | 연결 / 연결 해제 | 제어 중에 연결을 해제하면 정지(0 A) 할지 먼저 묻습니다 |
| ⑥ | ID 조회 | 버스에 있는 모터의 ID 를 조회합니다 (모터 1대만 연결했을 때) |
| ⑦ | 통신 상태 | 초록 **정상 통신** 이면 준비 완료. 노랑 모터 응답 대기, 빨강 모터 응답 끊김 / 시리얼 포트 오류 |

- **노랑 "모터 응답 대기" 에서 멈춰 있으면** ⑥ [ID 조회] 로 실제 ID 를 확인하세요. 다른 ID 가 감지되면 상태 칸과 로그에 표시됩니다.
- 연결되면 모터에 설정된 PVT 범위(매뉴얼 Table 9-1)를 자동으로 읽어 입력 범위와 스케일에 반영합니다.

### 3.2 모터 상태

![모터 상태](docs/images/ko/status.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 위치 / 속도 | 큰 글씨는 ° 와 rpm, 아래 작은 글씨는 rad 와 rad/s |
| ② | 상전류 / 추정 토크 / 온도 | 추정 토크 = 상전류 × Kt. 모터 온도와 MOS(드라이버) 온도 |
| ③ | 제어 모드 / 피드백 경과 / 오류 | 모드 표시는 파랑 = 제어 중, 주황 = 정지 유지(HOLD), 회색 = 비활성. 피드백 경과는 마지막 피드백을 받은 뒤 지난 시간. 오류가 있으면 빨간 바탕 |
| ④ | 목표값 | 지금 모터에 보내는 목표값 (파형을 더하는 중이면 파형 설명도 함께) |

### 3.3 제어

![제어 패널](docs/images/ko/control.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 모드 탭 | 서보 위치 / 서보 속도 / 전류 / 토크 / 힘-위치 |
| ② | 목표값 | 고른 모드의 입력값 (아래 표) |
| ③ | 파형 발생기 | 체크하면 주 목표값에 사인·사각·삼각파를 더합니다. 진폭은 주 목표값과 같은 단위. 제어 스레드에서 계산하므로 화면과 무관하게 매끄럽게 동작합니다 |
| ④ | 값 변경 즉시 적용 | 켜면 같은 모드로 제어 중일 때 바꾼 값이 바로 반영됩니다 |
| ⑤ | ▶ 시작 / 적용 | 고른 모드로 제어를 시작하거나 바꾼 값을 적용 (**Ctrl+Enter**) |
| ⑥ | ■ 정지 | 0 A, 자유 상태 |
| ⑦ | ⛔ 비상정지 | 속도 0 rpm 유지 (상단 ② 와 같음, **Esc / Space**) |

| 모드 | 입력값 | 참고 |
|---|---|---|
| 서보 위치 | 목표 위치(°), 이동 속도(rpm), 전류 제한(A) | [현재 위치로] 는 지금 위치를 목표로 넣습니다. ±180° 를 넘는 목표는 다회전 이동 (전원을 다시 켜면 회전수 초기화) |
| 서보 속도 | 목표 속도(rpm, +/− 방향), 전류 제한(A) | 출력축 속도 |
| 전류 | 목표 전류(A) | ⚠ 무부하에서는 최고 속도까지 가속합니다 |
| 토크 | 목표 토크(Nm) | ⚠ 무부하에서는 최고 속도까지 가속합니다 |
| 힘-위치 | KP, KD, 목표 위치(°), 목표 속도(rad/s), 전향 토크(Nm) | 무부하 참고값 KP 15, KD 0.5. 시작할 때 목표가 현재 위치와 15° 넘게 다르면 확인 창이 뜹니다. [3.5 의 주의](#35-안전-제한) 참고 |

입력칸의 최대값은 안전 제한(3.5)과 모터의 PVT 범위를 따릅니다.

### 3.4 정지와 비상정지
- **[■ 정지]**: 0 A, 자유 상태입니다.
- **⛔ 비상정지** (상단 오른쪽 버튼, 제어 칸 맨 아래 버튼, **Esc / Space**): 서보 속도 0 rpm 을 유지합니다 (매뉴얼 권장 제동).
  - 숫자 입력칸에 커서가 있어도, 모터가 도는 중 확인 창이 떠 있어도 키로 동작합니다. 확인 창이 떠 있을 때는 마우스로 버튼을 누를 수 없으니 **Esc** 를 쓰세요.
  - 저장 경로처럼 글자를 넣는 칸에서는 Space 가 공백으로 입력되므로 **Esc** 를 쓰세요.
- 모터 오류(과열 등)가 생기면 기본으로 정지 유지(HOLD)로 바뀝니다 ([3.9](#39-통신-진단) 의 "모터 오류 시 동작").
- 모터 오류가 남아 있는 동안에는 시작이 거부됩니다. 오류가 풀린 뒤 다시 시작하세요.

### 3.5 안전 제한

![안전 제한](docs/images/ko/safety.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 최대 전류 / 토크 / 속도, HOLD 전류 제한 | 기본값은 보수적으로 10 A / 20 Nm / 30 rpm 입니다. HOLD 전류 제한(기본 20 A)은 비상정지로 속도 0 을 유지할 때 쓰는 전류 상한 |
| ② | 위치 제한 사용 | 위치가 범위를 벗어나면 속도·전류·토크 모드는 정지 유지(HOLD)로 바뀝니다 |
| ③ | 적용 | 값을 바꾼 뒤 눌러야 반영됩니다. 모델 한계를 넘는 값은 자동으로 잘립니다 |

> [!WARNING]
> **힘-위치 모드의 전류는 최대 전류 제한을 따르지 않습니다.**
> 모터가 `전류 = KP·Δ위치 + KD·Δ속도 + 전향토크 ÷ Kt` (매뉴얼 4.1) 를 직접 계산합니다.
> 안전 제한은 PC 가 보내는 목표 위치·목표 속도·전향 토크에만 걸리고, KP·KD 항의 전류는 모터 PVT 전류 범위(±220 A)까지 나갈 수 있습니다.
> 목표 위치를 현재 위치 가까이 두고 KP 를 작게 시작하세요.

### 3.6 실시간 그래프

![실시간 그래프 탭](docs/images/ko/plot.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 표시 구간 | 5 / 10 / 30 / 60 / 120 s |
| ② | 그래프 수 | 1\~4개. 고른 종류와 개수는 다음 실행 때도 유지됩니다 |
| ③ | 일시정지 / 목표값 표시 / 지우기 | 목표값은 주황 점선으로 겹쳐 그립니다 |
| ④ | ▶ 실시간 | 확대·이동해서 멈춘 보기를 풀고 최신 데이터를 따라갑니다 |
| ⑤ | 보기 상태 | 실시간 / 일시정지 / 멈춘 구간, 보이는 폭, 점 수, 피드백 수신 주기 |
| ⑥ | ● CSV 기록 | 데이터 기록 탭(3.7)의 설정 그대로 기록을 시작 / 정지 |
| ⑦ | 데이터 선택 | 그래프마다 고릅니다: 위치(°/rad), 속도(rpm/rad/s), 상전류, 추정 토크, 위치/속도 오차(목표−측정), 모터/MOS 온도 |
| ⑧ | 범례 | 실선 = 측정, 주황 점선 = 목표 |

그래프 위에서 **마우스 휠 = 시간축 확대/축소**, **끌기 = 시간축 이동** 입니다. 세로축은 보이는 구간의 데이터에 자동으로 맞춰집니다.
- 축소하면 과거 데이터(200 Hz 기준 약 10분 보관)까지 보이면서 계속 실시간으로 따라갑니다.
- 확대하거나 왼쪽(과거)으로 옮기면 그 구간에 멈춰 자세히 볼 수 있습니다. ④ **[▶ 실시간]** 으로 돌아옵니다.

### 3.7 데이터 기록 (CSV)

![데이터 기록 탭](docs/images/ko/record.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 저장할 데이터와 순서 | 체크한 항목이 위에서부터 번호 순서대로 CSV 의 열이 됩니다. 끌어서 놓아 순서를 바꿉니다. 새로 체크한 항목은 체크된 묶음의 맨 끝(마지막 열)으로 갑니다 |
| ② | ▲ 위로 / ▼ 아래로 | 고른 항목의 순서를 바꿉니다 |
| ③ | 전체 선택 / 전체 해제 / 기본값 | |
| ④ | 샘플링 주파수 | 1\~1000 Hz. 이 주기마다 그 순간의 최신값을 한 행으로 저장합니다 |
| ⑤ | 저장 폴더 | 기본은 실행 폴더 안의 `data\`. [변경…], [기본 폴더], [열기] |
| ⑥ | 파일명 / 열 순서 | 지금 설정으로 만들어질 파일명과 머리글 미리보기 |
| ⑦ | ● 기록 시작 | 누르면 **■ 기록 정지** 로 바뀝니다. 그래프 탭의 ⑥ 버튼과 같습니다 |
| ⑧ | 뷰어로 열기 | 마지막으로 기록한 파일을 CSV 뷰어로 엽니다: 데이터 보기 탭(통합판) 또는 `ENCoSViewer.exe`(분리판) → [3.11](#311-csv-뷰어) |

**파일명**: `YYMMDD_HHMM_<샘플링주파수>Hz_<이름1>+<이름2>+....csv`
- 예: `261217_1530_100Hz_t+pos_deg+spd_rpm+cur_A.csv`
- 시각은 기록을 시작한 때입니다. 같은 이름의 파일이 있으면 덮어쓰지 않고 `_2`, `_3` 을 붙입니다.
- 첫 줄은 머리글(아래 이름)입니다. 값이 없으면 빈 칸입니다 (예: 서보 속도 모드에서 목표 위치).

| 이름 | 내용 | 단위 |
|---|---|---|
| `t` | 시간 (기록 시작 = 0, 실제 샘플링 시각) | s |
| `pos_deg` / `pos_rad` | 위치 | ° / rad |
| `spd_rpm` / `spd_rads` | 속도 | rpm / rad/s |
| `cur_A` | 상전류 | A |
| `tq_Nm` | 추정 토크 (전류 × Kt) | Nm |
| `pos_ref_deg`, `spd_ref_rpm`, `cur_ref_A`, `tq_ref_Nm` | 목표 위치 / 속도 / 전류 / 토크 (해당 모드일 때만. 전류·토크 모드에서는 Kt 로 환산해 `cur_ref_A` 와 `tq_ref_Nm` 를 둘 다 채움) | °, rpm, A, Nm |
| `temp_motor_C`, `temp_mos_C` | 모터 / MOS 온도 | °C |
| `mode` | 제어 모드 번호: 0 비활성, 1 힘-위치, 2 서보 위치, 3 서보 속도, 4 전류, 5 토크, 6 정지 유지(HOLD) | |
| `err` | 모터 오류 코드 (0 정상) | |
| `fb_age_ms` | 그 행의 값이 몇 ms 전에 받은 피드백인지 | ms |

**샘플링 주파수 고르기**: 피드백 갱신 속도는 다음과 같습니다 (제어 주기 200 Hz 기준).
- 힘-위치 모드: 위치·속도·전류 모두 약 200 Hz
- 서보 위치 / 서보 속도 / 전류 / 토크 모드: 위치, 속도 각각 약 80 Hz (응답 종류를 번갈아 받기 때문)
- 비활성(정지): 약 10 Hz

샘플링 주파수가 이보다 높으면 같은 값이 반복해서 저장됩니다.
PC 가 잠깐 멈춰 한 주기 이상 늦어지면 밀린 샘플은 몰아서 쓰지 않고 건너뜁니다 (`t` 열에 간격으로 보이고, 이벤트 로그에 개수가 남음).

### 3.8 조회 / 설정

![조회 / 설정 탭](docs/images/ko/settings.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 전체 파라미터 조회 | 위치·속도·전류부터 PVT 범위, 버전, CAN 타임아웃, PID, 엔코더까지 21개 항목을 읽습니다 |
| ② | PVT 범위 동기화 | 모터의 PVT 범위와 Kt 를 다시 읽어 프로그램에 반영합니다 (연결할 때 자동으로 한 번 함) |
| ③ | 결과 표 | 조회 결과. 응답에 오류 표시가 있으면 빨간 글씨 |
| ④ | ID / 영점 | 버스 모터 ID 조회, ID 변경, ID 리셋(→ 1), 현재 위치를 영점으로 설정(오프셋 각도 선택 가능). **모터가 정지한 상태에서만** 됩니다. 설정 후 500 ms 대기는 자동입니다 (매뉴얼 3.5) |
| ⑤ | 고급 설정 | 체크해야 잠금이 풀립니다. 가속도, CAN 타임아웃, Kt, PVT 범위, 전류·속도·위치 루프 게인, 영점 오프셋을 항목마다 [읽기] / [쓰기]. 잘못된 값은 모터 동작을 위험하게 만들 수 있습니다 |

### 3.9 통신 진단

![통신 진단 탭](docs/images/ko/diagnostics.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 모터 통신 통계 | 요청 / 응답 / 미응답, 최근 응답률, RTT, **최대 명령 간격**, 송신 주기, LOST 횟수 등 |
| ② | 시리얼 통계 | PC ↔ 모듈 구간의 프레임·바이트 수, 체크섬 오류, 재동기화로 버린 바이트, 포트 오류 / 재연결 |
| ③ | 통계 초기화 | |
| ④ | 제어 루프 설정 | 제어 주기(기본 200 Hz), 응답 대기 타임아웃(20 ms), LOST 판정 시간(300 ms), 모터 오류 시 동작(HOLD 권장 / 0 A / 아무것도 안 함) |
| ⑤ | raw CAN 로그 | 모든 송수신 프레임을 시간과 함께 `logs\raw_*.log` 에 기록합니다 |
| ⑥ | 끊김 원인 구분 가이드 | [5장](#5-끊김lost-원인-구분)과 같은 내용 |

프로그램 로그는 실행 폴더의 `logs\encos_gui.log` 에 저장됩니다.

### 3.10 화면 언어

<img src="docs/images/ko/language.png" alt="영어 화면" width="720">

- 오른쪽 탭 줄 오른쪽 끝의 🌐 ([2장](#2-화면-구성) ⑦)에서 **한국어 / English** 를 고릅니다. 기본은 한국어이고, 고른 언어는 다음 실행 때도 유지됩니다.
- 바꾸면 모터 연결을 유지한 채 창이 바로 그 언어로 바뀝니다 (창 크기, 입력값, 그래프 설정, 기록 중인 CSV 유지).
- 모터를 제어하는 중(비상정지 HOLD 포함)에는 언어 선택 칸이 꺼집니다. [■ 정지] 후 바꾸세요.
- 이미 이벤트 로그에 찍힌 줄은 그때의 언어로 남습니다. CLI 출력과 CSV 머리글은 언어와 관계없이 같습니다.
- 시작할 때 지정: `ENCoSMotor.exe --lang en` (또는 `run_gui.bat --lang en`)

### 3.11 CSV 뷰어

![CSV 뷰어](docs/images/ko/viewer.png)

| 번호 | 항목 | 설명 |
|---|---|---|
| ① | 열기… | CSV 파일을 엽니다. 창에 파일을 끌어다 놓아도 됩니다 |
| ② | 파일 이름 | 마우스를 올리면 전체 경로가 보입니다 |
| ③ | 파일 정보 | 행 수, 기록 시간, 샘플링 주파수 |
| ④ | 그래프 수 / 목표값 표시 / 전체 보기 | 그래프 1\~4개, 목표값은 주황 점선으로 겹쳐 그림, [전체 보기] 는 파일 전체로 되돌림 |
| ⑤ | 열 선택 | 그래프마다 보여 줄 열. 측정값 열이 먼저 오고, 목표값 열은 따로 그래프를 만들지 않고 그 측정값 그래프에 겹칩니다 |
| ⑥ | 커서 값 | 마우스 위치의 값 (목표값 포함). 모든 그래프에 그 시각을 점선으로 표시 |
| ⑦ | 보이는 구간 | 지금 보이는 부분의 최소 / 최대 / 평균 |

- **어디에 있나:** 통합판은 **데이터 보기** 탭, 분리판은 `ENCoSViewer.exe` 입니다 (같은 화면을 따로 띄운 창, 🌐 언어 선택 포함).
- **파일 여는 방법:** [열기…], 창에 끌어다 놓기, 기록을 마친 뒤 데이터 기록 탭의 [뷰어로 열기], 또는 `ENCoSViewer.exe 파일.csv`.
- **움직이기:** 마우스 휠 = 시간축 확대/축소, 끌기 = 시간축 이동. 세로축은 보이는 구간에 자동으로 맞춰집니다 (실시간 그래프와 같음).
- **읽는 파일:** 이 프로그램이 기록한 파일, 그리고 첫 줄이 열 이름인 CSV. 빈 칸은 빼고 그리며, 기록이 중간에 끊겨 잘린 마지막 줄은 건너뜁니다 (③ 에 개수 표시).
- 큰 파일은 백그라운드에서 읽으므로 파일을 여는 동안에도 창이 멈추지 않습니다.

---

## 4. 처음 하드웨어 연결 시 점검 순서

0. 모터 전원(20\~57 V, 정격 48 V)을 켜고 **5초 이상** 기다린 뒤 연결합니다 (매뉴얼 3.5: 드라이버 기동 시간).
1. 연결 → 정상 통신 확인 → 조회 / 설정 탭 **[전체 파라미터 조회]**. PVT 범위가 아래 값과 같은지 확인합니다.
   - KP 0\~500, KD 0\~50, 위치 ±12.5 rad, 속도 ±18 rad/s, 토크 ±320, 전류 ±220, Kt 2.5 (매뉴얼 Table 9-1, EC-A13715-P1-12.67)
   - **SW/HW 버전**: 제조사 MotorTool 에 보이는 버전과 순서가 같은지 확인합니다 (매뉴얼 표기가 애매함).
2. 전류 1 A → 서보 속도 10 rpm → 서보 위치 ±30° → 힘-위치(KP 15, KD 0.5) 순서로 조금씩 시험합니다.
3. 동작 중에 창 크기 조절, 이동, 최소화를 해 보고, 통신 진단 탭의 **최대 명령 간격** 이 작게 유지되는지 확인합니다.
4. 고급 설정에서 **가속도** 를 현재 값 그대로 한 번 써 봅니다. "설정 0x01 성공" 이 나오면 정상입니다.
   - 매뉴얼 9.2.1 은 필드 표(C1, 응답 있음)와 예제(C0)가 달라, 프로그램이 C1 → C0 순서로 시도하고 응답한 형식을 씁니다.
5. 30분 연속 운전 후 응답률(≥ 99.9%)과 LOST 횟수(0)를 확인합니다.

---

## 5. 끊김(LOST) 원인 구분

통신 진단 탭의 수치로 원인을 구분합니다.

| 증상 | 원인과 점검 |
|---|---|
| **최대 명령 간격** 이 작고 송신 주기도 정상인데 LOST 발생 | PC 는 계속 보내고 있습니다. **모듈 ↔ 모터 CAN 구간** 문제입니다. **120 Ω 종단저항**(전원 OFF 상태에서 CANH–CANL 사이 약 60 Ω), 배선과 커넥터 접촉, 모듈 CAN/CANFD 스위치를 확인하세요 |
| LOST 후 복구됐는데 위치나 회전수가 초기화됨 | 모터가 재부팅된 것입니다. 전원(전압 강하, 회생 에너지)을 점검하세요. 실험용 전원이면 대용량 커패시터를 권장합니다 (매뉴얼 3.4) |
| 오류 코드 3 / 4 (전압 과다 / 부족) | 전원 문제 |
| 체크섬 오류, 재동기화 바이트 증가 | PC ↔ 모듈 USB 품질 문제 (케이블, 허브) |
| 포트 오류 / 재연결 증가 | USB 연결 자체가 끊깁니다. Windows USB 절전 설정과 케이블을 확인하세요 |

문제가 재현될 때 **raw CAN 로그** 를 켜 두면 모든 송수신 프레임이 시간과 함께 기록됩니다.

---

## 6. 명령줄 도구 (CLI)

```
run_cli.bat ports                                       포트 목록
run_cli.bat --port COM5 id                              모터 ID 조회
run_cli.bat --port COM5 --id 1 ping --count 500         응답률/RTT 측정
run_cli.bat --port COM5 --id 1 query                    PVT 범위 + 전체 파라미터
run_cli.bat --port COM5 --id 1 monitor                  상태 모니터 (모터 상태 변경 없음)
run_cli.bat --port COM5 --id 1 run --mode speed --value 10 --current-limit 5 --duration 5
run_cli.bat --port COM5 --id 1 run --mode speed --value 0 --duration 1800 --report 10 --raw-log   (30분 안정성 시험)
run_cli.bat --port COM5 --id 1 run --mode position --value 30 --duration 5 --csv --csv-rate 200 --csv-fields t,pos_deg,pos_ref_deg,cur_A
```

- exe 버전은 `run_cli.bat` 대신 `encos-cli.exe` 를 씁니다. 하드웨어 없이 해 보려면 `--port COM5` 대신 `--sim` 을 줍니다.
- `run` 의 모드: `position`(deg) / `speed`(rpm) / `current`(A) / `torque`(Nm) / `fph`(deg, `--kp --kd --tff`)
- `--csv`: 데이터 기록 탭과 같은 CSV 기록. `--csv-rate` 샘플링 주파수(기본 100), `--csv-fields` 열과 순서, `--csv-dir` 저장 폴더(기본 `data`)
- 끝나거나 Ctrl+C 를 누르면 자동으로 해제(0 A)됩니다.

---

## 7. 라이브러리로 사용 (로봇 코드에서 import)

```python
from encos import Bus, Motor, ServoPosition, ServoSpeed, ForcePosition, SafetyLimits
import math, time

with Bus("COM5") as bus:
    m = Motor(bus, motor_id=1, rate_hz=200,
              safety=SafetyLimits(max_current_a=20, max_torque_nm=50, max_speed_rpm=60))
    m.start()                       # 백그라운드 제어 루프 (keepalive)
    while m.link.value != "online":
        time.sleep(0.05)
    m.sync_limits()                 # 모터에 설정된 PVT 범위/Kt 반영

    m.enable(ServoPosition(pos_deg=90, speed_rpm=20, current_limit_a=10))
    time.sleep(3)
    s = m.snapshot()
    print(s.position_deg, s.speed_rpm, s.current_a, s.error_text, s.comm.response_rate_recent)

    m.update(ServoPosition(pos_deg=0, speed_rpm=20, current_limit_a=10))   # 목표 변경
    m.enable(ForcePosition(kp=15, kd=0.5, pos_rad=0.0))                     # 모드 전환
    m.disable()                     # 0 A 자유 상태
    m.close()
```

- 단발 명령: `m.query(code)`, `m.query_all()`, `m.set_zero()`, `m.set_id(n)`, `m.set_can_timeout(ms)`, `m.set_acceleration()`, `m.set_speed_pi()` 등
- 저수준: `encos.protocol` (페이로드 인코딩/디코딩, I/O 없음), `bus.request(can_id, data, match, timeout)`
- 하드웨어 없이 개발: `from encos.simulator import SimTransport; Bus(transport=SimTransport())`
- CSV 기록: `rec = CsvRecorder(m, ["t", "pos_deg", "cur_A"], rate_hz=100, folder="data"); rec.start(); ...; rec.stop()` (`from encos.recorder import CsvRecorder`)
- 기록한 CSV 읽기: `d = load_record_csv(path); d.x, d.column("pos_deg")` (numpy 배열, 빈 칸 = NaN, `from encos.recorder import load_record_csv`)

---

## 8. 설계: 끊기지 않는 구조

**왜 끊겼나.** 모터는 **500 ms 동안 제어 명령이 없으면 스스로 멈춥니다** (매뉴얼 3.5, CAN 타임아웃 보호).
문답(Q&A) 방식이라 명령을 안 보내면 피드백도 오지 않으므로, PC 쪽에서는 "모듈 ↔ 모터 연결이 끊긴 것"처럼 보입니다.
MotorTool.exe 는 제어 명령 송신과 시리얼 수신을 **GUI 스레드의 타이머**에서 처리합니다.
Windows 에서 창 크기를 조절하거나 창을 끄는 동안 GUI 스레드가 붙잡히면 송신이 멈추고, 500 ms 타임아웃이 걸립니다.

**이 프로그램의 대응**

| 항목 | 내용 |
|---|---|
| 통신 / 제어 분리 | 시리얼 수신 전용 스레드 + 제어 전용 스레드 (Qt 와 무관). GUI 는 30 Hz 로 상태만 읽음 |
| 고정 주기 송신 | 기본 200 Hz, 명령 1개 보내고 응답 대기 (모듈 / 버스 과부하 방지) |
| 측정 결과 (가상 모터) | 창 크기 연속 변경 중 200 Hz, GUI 2초 정지 중 200 Hz (최대 간격 5.8 ms), GUI CPU 100% 중 168 Hz (최대 간격 8 ms) |
| 끊김 감지 / 복구 | 응답이 300 ms 없으면 LOST, 제어 해제. 응답이 돌아오면 자동으로 정상 통신 (모션 자동 재개는 안 함) |
| 포트 오류 | USB 시리얼 오류 시 1초 간격 자동 재연결 |
| 오류 처리 | 모터 오류 코드 발생 시 HOLD(속도 0 유지). GUI 예외가 나도 프로그램 / 통신은 계속 동작 |
| 진단 | 응답률, RTT, 최대 명령 간격, LOST 횟수, 체크섬 오류, raw CAN 로그 |

---

## 9. 프로토콜 메모 (매뉴얼과 다르거나 주의할 점)

- 시리얼 프레임: `AA | ID_H | ID_L | LEN(=데이터+5) | DATA | SUM&0xFF`, 115200-8N1. CAN 1 Mbps 표준 프레임.
- **매뉴얼 오타**: 위치 범위 설정 예제 `C0 07 FA 1E 04 E2` 의 −12.5 rad(−1250)는 `FB 1E` 가 맞습니다.
- 조회 명령 첫 바이트: 매뉴얼 V1.19 예제는 `0xE1`, 구형 데모는 `0xE0` 입니다. 응답이 없으면 프로그램이 자동으로 바꿔 시도합니다.
- Type1 피드백 위치는 PVT 범위(±12.5 rad ≈ ±716°)로 포화됩니다. 서보 모드에서는 Type2(float, deg)를 씁니다.
- 영점, ID 설정 후 500 ms 대기를 자동으로 적용합니다.
- 제조사 Python 데모의 버그를 수정했습니다:
  - 바이트 마스킹 누락 (서보 위치 명령 예외)
  - 음수 전류 인코딩 오류
  - 피드백 전류를 unsigned 로 해석하던 문제

---

## 10. 개발

```
encos/            Qt 비의존 코어 라이브러리
  models.py       모델별 PVT 범위 (Table 9-1 전 모델)
  protocol.py     CAN 명령/피드백 인코딩·디코딩 (순수 함수)
  framing.py      0xAA 시리얼 프레이밍 + 재동기화 디코더
  transport.py    pyserial 포트
  bus.py          RX 스레드, 요청/응답 매칭, 자동 재연결, 이벤트 로그
  motor.py        제어 루프, 상태 머신, 조회/설정 API
  simulator.py    가상 모듈+모터 (장애 주입 가능)
  recorder.py     CSV 데이터 기록(고정 샘플링 주파수)과 읽기(load_record_csv) / raw CAN 로그
  i18n.py         다국어: tr("한국어 원문") → 선택한 언어 (i18n_en.py = 라이브러리 메시지 영어)
encos_gui/        PySide6 + pyqtgraph GUI (i18n_en/ = 화면 영어 번역)
  panels/viewer.py   CSV 뷰어 화면 (데이터 보기 탭과 ENCoSViewer)
  viewer_app.py      CSV 뷰어 단독 실행 (ENCoSViewer.exe, run_viewer.bat)
tools/cli.py      명령줄 도구
tools/i18n_check.py        번역 누락 검사
tools/make_screenshots.py  README 화면 캡처 (docs/images/en, docs/images/ko)
assets/encos.ico  앱 아이콘 (그림: encos_gui/icon.py, 다시 만들기: python -m tools.make_icon)
tools/build_exe.bat, tools/encos.spec   exe 빌드 (통합판·분리판, tools/entry_gui_separate.py = 분리판의 ENCoSMotor.exe)
tests/            pytest (매뉴얼 예제 프레임 검증 + 시뮬레이터 통합 테스트 + 영어 화면 검사)
```

- **테스트**: `.venv\Scripts\python -m pytest`
- **번역**: 화면 글을 새로 추가할 때는 `tr("한국어 원문")` 으로 감싸고 영어를 `encos_gui/i18n_en/*.py` (라이브러리 메시지는 `encos/i18n_en.py`) 에 넣습니다.
  모듈을 불러올 때 한 번 만들어지는 상수는 `N_("...")` 로 표시하고 화면에 쓰는 곳에서 `tr()` 합니다.
  `.venv\Scripts\python -m tools.i18n_check` 가 빠진 번역을 찾아 줍니다.
- **화면 캡처**: 화면 배치를 바꾸면 `.venv\Scripts\python -m tools.make_screenshots` 로 `docs/images/en/`, `docs/images/ko/` 를 다시 만들고 커밋합니다.
  가상 모터로 실제 GUI 를 찍고 번호를 그립니다. 그림의 번호와 이 문서(영어판·한국어판)의 ①②… 설명이 짝이므로 위젯을 옮기면 둘 다 확인하세요.
- **근거 자료**: 매뉴얼 V1.19EAP, 제조사 C/Python 데모는 `자료/` 폴더에 두고 씁니다 (재배포 문제로 저장소에는 없음).

---

## 11. 라이선스

- 소스 코드는 [MIT 라이선스](LICENSE) 입니다 (Copyright (c) 2026 KimTeddy).
- Windows 배포판에는 각자의 라이선스를 따르는 제3자 소프트웨어가 함께 들어 있습니다: Qt 와 Qt for Python(PySide6, LGPL-3.0), Python 런타임, NumPy, pyqtgraph, pySerial, colorama.
  자세한 내용은 [licenses/THIRD_PARTY_NOTICES.md](licenses/THIRD_PARTY_NOTICES.md) 를 보세요. 같은 파일이 배포 zip 에도 들어 있습니다.
- 제조사 매뉴얼과 데모 코드는 이 저장소에 들어 있지 않습니다.
