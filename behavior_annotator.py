"""
Behavior Video Annotator GUI
----------------------------

This program is a small Tkinter desktop app for manually annotating behaviors
in a video. It is designed for behavioral neuroscience / animal behavior coding,
where the user watches a video and presses keyboard keys to mark when a behavior
starts and stops.

Basic workflow:
1. User chooses a video file.
2. User chooses the folder where the CSV should be saved.
3. User defines behaviors and assigns one key to each behavior.
   Example:
       1 -> grooming
       2 -> sniffing
       3 -> chasing
4. User plays through the video.
5. Pressing a behavior key once starts that behavior.
6. Pressing the same key again stops that behavior.
7. Each completed behavior bout is written to a CSV file.

Important design choice:
- Annotation timestamps are based on the VIDEO FRAME currently displayed.
- Playback speed only changes how fast the video is shown to the user.
- Playback speed does NOT change the saved video timestamps.

Install dependencies:
    pip install opencv-python pillow

Photometry trace CSV:
    Use the Photometry CSV button to load a CSV with a timestamp/time column
    and one or more numeric trace columns.

Run:
    python behavior_video_annotator.py

Controls:
    Space       Play / pause
    Left arrow  Step backward one frame
    Right arrow Step forward one frame
    Behavior keys defined by the user, e.g. 1, 2, 3, a, b, c
"""

import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# OpenCV is used for video loading, decoding, seeking, and reading frames.
try:
    import cv2
except ImportError:
    raise SystemExit("Missing dependency: opencv-python. Install with: pip install opencv-python")

# Pillow is used to convert OpenCV frames into images Tkinter can display.
try:
    from PIL import Image, ImageTk
except ImportError:
    raise SystemExit("Missing dependency: pillow. Install with: pip install pillow")


# These are the playback speed buttons shown in the GUI.
# 1.0 means normal speed.
# 2.0 means twice as fast.
# 0.5 means half speed.
SPEED_OPTIONS = [0.5, 1.0, 1.25, 1.5, 2.0]

# Default width of the moving photometry window shown at the bottom of the app.
# The user can change this from the Window dropdown in the photometry panel.
PHOTOMETRY_WINDOW_SEC = 60.0

# User-selectable viewing windows for the photometry graphs.
# "Full" shows the entire photometry trace instead of a moving local window.
PHOTOMETRY_WINDOW_OPTIONS = {
    "10s": 10.0,
    "30s": 30.0,
    "60s": 60.0,
    "2 min": 120.0,
    "5 min": 300.0,
    "10 min": 600.0,
    "Full": None,
}

# Display modes for the bottom photometry area.
# No trace = hide graph canvases
# 1 trace  = one wide graph across the bottom
# 2 traces = two side-by-side graphs
TRACE_DISPLAY_OPTIONS = ["No trace", "1 trace", "2 traces"]

# How often the photometry graphs are redrawn while the video is playing.
# Redrawing the full graphs every video frame makes 1.5x/2x playback stutter.
# This value keeps the graph cursor visually synced without overloading Tkinter.
PHOTOMETRY_PLAYBACK_REDRAW_INTERVAL_SEC = 0.08

# Optional app icon.
# Put your icon image path here, for example:
# APP_ICON_PATH = "/Users/yourname/Desktop/mouse_icon.png"
# PNG, JPG, JPEG, and other Pillow-readable image files should work.
# Leave it blank if you do not want a custom icon.
APP_ICON_PATH = "/Users/yashdeswal/Downloads/mouse_icon.png"

# Column order for the output CSV.
# Each completed behavior bout creates one row with these columns.
CSV_FIELDS = [
    "video_name",
    "behavior",
    "key",
    "start_time_sec",
    "stop_time_sec",
    "duration_sec",
    "start_timestamp",
    "stop_timestamp",
    "start_frame",
    "stop_frame",
    "annotated_at",
]

# Central color palette for the dark mode interface.
# Keeping colors in one dictionary makes it easy to redesign the app later.
COLORS = {
    "bg": "#12161f",
    "panel": "#1b2230",
    "panel_2": "#232c3d",
    "input": "#0f141c",
    "text": "#e8edf5",
    "muted": "#aeb8c7",
    "accent": "#4da3ff",
    "accent_hover": "#75b7ff",
    "button": "#2c3748",
    "button_hover": "#3a4658",
    "border": "#3c4658",
    "video_bg": "#000000",
    "danger": "#ff6b6b",
    "success": "#42d392",
    "warning": "#ffd166",
    "trace": "#42d392",
    "grid": "#2c3748",
}


def apply_dark_theme(root):
    """
    Apply a dark theme to ttk widgets.

    Tkinter/ttk styling can be inconsistent on macOS if the native 'aqua'
    theme is used, so this function forces the more styleable 'clam' theme
    when it is available.
    """
    root.configure(bg=COLORS["bg"])
    style = ttk.Style(root)

    try:
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass

    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Panel.TFrame", background=COLORS["panel"])
    style.configure("Toolbar.TFrame", background=COLORS["bg"])

    style.configure(
        "TLabel",
        background=COLORS["bg"],
        foreground=COLORS["text"],
        font=("Arial", 12),
    )
    style.configure(
        "Muted.TLabel",
        background=COLORS["bg"],
        foreground=COLORS["muted"],
        font=("Arial", 11),
    )
    style.configure(
        "Time.TLabel",
        background=COLORS["bg"],
        foreground=COLORS["warning"],
        font=("Arial", 16, "bold"),
    )
    style.configure(
        "Path.TLabel",
        background=COLORS["bg"],
        foreground=COLORS["muted"],
        font=("Arial", 11),
    )
    style.configure(
        "Panel.TLabel",
        background=COLORS["panel"],
        foreground=COLORS["text"],
        font=("Arial", 12),
    )
    style.configure(
        "TButton",
        background=COLORS["button"],
        foreground=COLORS["text"],
        borderwidth=0,
        focusthickness=0,
        padding=(12, 7),
        font=("Arial", 12),
    )
    style.map(
        "TButton",
        background=[("active", COLORS["button_hover"]), ("pressed", COLORS["accent"])],
        foreground=[("active", COLORS["text"])],
    )
    style.configure(
        "Accent.TButton",
        background=COLORS["accent"],
        foreground="#ffffff",
        borderwidth=0,
        padding=(12, 7),
        font=("Arial", 12, "bold"),
    )
    style.map(
        "Accent.TButton",
        background=[("active", COLORS["accent_hover"]), ("pressed", COLORS["accent"])],
        foreground=[("active", "#ffffff")],
    )
    style.configure(
        "SelectedSpeed.TButton",
        background=COLORS["accent"],
        foreground="#ffffff",
        borderwidth=0,
        padding=(10, 6),
        font=("Arial", 11, "bold"),
    )
    style.configure(
        "Speed.TButton",
        background=COLORS["button"],
        foreground=COLORS["text"],
        borderwidth=0,
        padding=(10, 6),
        font=("Arial", 11),
    )
    style.map(
        "Speed.TButton",
        background=[("active", COLORS["button_hover"]), ("pressed", COLORS["accent"])],
    )
    style.configure(
        "TLabelframe",
        background=COLORS["panel"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        relief="flat",
    )
    style.configure(
        "TLabelframe.Label",
        background=COLORS["panel"],
        foreground=COLORS["text"],
        font=("Arial", 12, "bold"),
    )
    style.configure(
        "Horizontal.TScale",
        background=COLORS["bg"],
        troughcolor=COLORS["panel_2"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["accent"],
        darkcolor=COLORS["accent"],
    )
    return style


def seconds_to_timestamp(seconds: float) -> str:
    """
    Convert time in seconds into a readable timestamp.

    Example:
        75.432 seconds -> 00:01:15.432

    This is useful because the CSV stores both raw seconds and a readable
    HH:MM:SS.mmm timestamp.
    """
    if seconds < 0:
        seconds = 0

    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))

    # Handle rare rounding case where 59.9996 seconds rounds to 60.000.
    if millis >= 1000:
        secs += 1
        millis -= 1000
    if secs >= 60:
        minutes += 1
        secs -= 60
    if minutes >= 60:
        hours += 1
        minutes -= 60

    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def safe_float(value: float, digits: int = 4) -> str:
    """
    Format a float consistently for the CSV.

    Saving strings like 1.3333 instead of long floating point values makes
    the CSV easier to read in Excel, Numbers, R, or Python.
    """
    return f"{value:.{digits}f}"


def get_lanczos_filter():
    """
    Return Pillow's high-quality resize filter.

    Pillow changed where this constant lives in newer versions, so this helper
    keeps the app compatible with both older and newer Pillow installs.
    """
    try:
        return Image.Resampling.LANCZOS
    except AttributeError:
        return Image.LANCZOS


def set_app_icon(root, icon_path):
    """
    Set the app/window icon from an image path.

    How to use:
    1. Put the icon file path in APP_ICON_PATH near the top of this file.
    2. The file can be PNG, JPG, JPEG, or most image formats Pillow can open.
    3. The image is resized to a normal icon size and applied when the app starts.

    Note:
    - This controls the Tkinter window icon.
    - On some macOS setups, the Dock icon may still show the Python/Tk icon
      unless the script is packaged as a real .app.
    """
    if not icon_path:
        return

    icon_file = Path(icon_path).expanduser()

    if not icon_file.exists():
        messagebox.showwarning(
            "Icon not found",
            f"The app icon file was not found:\n{icon_file}\n\n"
            "The app will continue with the default icon.",
        )
        return

    try:
        icon_image = Image.open(icon_file).convert("RGBA")
        icon_image.thumbnail((256, 256), get_lanczos_filter())
        icon_photo = ImageTk.PhotoImage(icon_image)

        # Keep a reference so Tkinter does not garbage-collect the icon image.
        root.app_icon_photo = icon_photo
        root.iconphoto(True, icon_photo)
    except Exception as exc:
        messagebox.showwarning(
            "Icon error",
            f"Could not load the app icon:\n{icon_file}\n\nProblem:\n{exc}",
        )


class BehaviorSetupWindow(tk.Toplevel):
    """
    Popup window where the user defines behavior names and keyboard keys.

    The previous version could appear blank on macOS because the native ttk
    spinbox/entry widgets did not render reliably. This version uses standard
    tk widgets with explicit colors, so the input fields are always visible.
    """

    def __init__(self, parent, existing_behaviors=None, existing_behavior_modes=None):
        super().__init__(parent.root)
        self.parent = parent
        self.title("Define Behaviors")
        self.geometry("760x540")
        self.minsize(600, 420)
        self.configure(bg=COLORS["bg"])

        self.behavior_rows = []
        self.existing_behaviors = existing_behaviors or {}
        self.existing_behavior_modes = existing_behavior_modes or {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        title = tk.Label(
            self,
            text="Define behavior keys",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("Arial", 18, "bold"),
        )
        title.grid(row=0, column=0, sticky="w", padx=18, pady=(18, 4))

        intro = tk.Label(
            self,
            text="Enter each behavior name, keyboard key, and choose duration or single event.",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Arial", 12),
        )
        intro.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 12))

        count_frame = tk.Frame(self, bg=COLORS["panel"])
        count_frame.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 12))
        count_frame.columnconfigure(4, weight=1)

        tk.Label(
            count_frame,
            text="Number of behaviors:",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Arial", 12),
        ).grid(row=0, column=0, padx=(12, 8), pady=12, sticky="w")

        self.count_var = tk.IntVar(value=max(1, len(self.existing_behaviors) or 3))
        self.count_spin = tk.Spinbox(
            count_frame,
            from_=1,
            to=30,
            textvariable=self.count_var,
            width=6,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            buttonbackground=COLORS["button"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            font=("Arial", 12),
        )
        self.count_spin.grid(row=0, column=1, padx=(0, 8), pady=12, sticky="w")

        ttk.Button(
            count_frame,
            text="Update rows",
            command=self.create_rows,
        ).grid(row=0, column=2, padx=(0, 8), pady=12, sticky="w")

        outer = tk.Frame(self, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"])
        outer.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 12))
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        header = tk.Frame(outer, bg=COLORS["panel_2"])
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        tk.Label(
            header,
            text="Behavior name",
            bg=COLORS["panel_2"],
            fg=COLORS["text"],
            font=("Arial", 12, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=8)
        tk.Label(
            header,
            text="Key",
            bg=COLORS["panel_2"],
            fg=COLORS["text"],
            font=("Arial", 12, "bold"),
        ).grid(row=0, column=1, sticky="w", padx=12, pady=8)
        tk.Label(
            header,
            text="Single event?",
            bg=COLORS["panel_2"],
            fg=COLORS["text"],
            font=("Arial", 12, "bold"),
        ).grid(row=0, column=2, sticky="w", padx=12, pady=8)

        scroll_container = tk.Frame(outer, bg=COLORS["panel"])
        scroll_container.grid(row=1, column=0, sticky="nsew")
        scroll_container.columnconfigure(0, weight=1)
        scroll_container.rowconfigure(0, weight=1)

        self.rows_canvas = tk.Canvas(scroll_container, bg=COLORS["panel"], highlightthickness=0)
        self.rows_canvas.grid(row=0, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(scroll_container, orient="vertical", command=self.rows_canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.rows_canvas.configure(yscrollcommand=scrollbar.set)

        self.rows_frame = tk.Frame(self.rows_canvas, bg=COLORS["panel"])
        self.rows_canvas_window = self.rows_canvas.create_window((0, 0), window=self.rows_frame, anchor="nw")
        self.rows_frame.bind("<Configure>", self._update_rows_scroll_region)
        self.rows_canvas.bind("<Configure>", self._resize_rows_canvas_window)

        button_frame = tk.Frame(self, bg=COLORS["bg"])
        button_frame.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 18))
        button_frame.columnconfigure(0, weight=1)

        ttk.Button(
            button_frame,
            text="Cancel",
            command=self.destroy,
        ).grid(row=0, column=1, padx=(8, 0), sticky="e")

        ttk.Button(
            button_frame,
            text="Save behavior map",
            command=self.save_behavior_map,
            style="Accent.TButton",
        ).grid(row=0, column=2, padx=(8, 0), sticky="e")

        self.create_rows()
        self.transient(parent.root)
        self.grab_set()
        self.lift()
        self.focus_force()
        self.after(150, self.focus_first_entry)

    def _update_rows_scroll_region(self, event=None):
        """Update scrolling area whenever behavior rows change size."""
        self.rows_canvas.configure(scrollregion=self.rows_canvas.bbox("all"))

    def _resize_rows_canvas_window(self, event=None):
        """Make the inner row frame fill the canvas width."""
        self.rows_canvas.itemconfigure(self.rows_canvas_window, width=event.width)

    def create_rows(self):
        """Create visible input rows for behavior names and keys."""
        for widget in self.rows_frame.winfo_children():
            widget.destroy()
        self.behavior_rows.clear()

        try:
            count = int(self.count_var.get())
        except Exception:
            count = 1
        count = max(1, min(count, 30))
        self.count_var.set(count)

        existing_items = list(self.existing_behaviors.items())

        for i in range(count):
            row = tk.Frame(self.rows_frame, bg=COLORS["panel"])
            row.grid(row=i, column=0, sticky="ew", padx=10, pady=6)
            row.columnconfigure(0, weight=1)

            name_var = tk.StringVar()
            key_var = tk.StringVar()
            single_event_var = tk.BooleanVar(value=False)

            if i < len(existing_items):
                existing_key, existing_name = existing_items[i]
                key_var.set(existing_key)
                name_var.set(existing_name)
                single_event_var.set(self.existing_behavior_modes.get(existing_key, "duration") == "event")
            else:
                key_var.set(str(i + 1))
                name_var.set("")
                single_event_var.set(False)

            name_entry = tk.Entry(
                row,
                textvariable=name_var,
                bg=COLORS["input"],
                fg=COLORS["text"],
                insertbackground=COLORS["text"],
                relief="flat",
                highlightthickness=1,
                highlightbackground=COLORS["border"],
                highlightcolor=COLORS["accent"],
                font=("Arial", 12),
            )
            name_entry.grid(row=0, column=0, sticky="ew", padx=(0, 12), ipady=6)

            key_entry = tk.Entry(
                row,
                textvariable=key_var,
                width=8,
                justify="center",
                bg=COLORS["input"],
                fg=COLORS["text"],
                insertbackground=COLORS["text"],
                relief="flat",
                highlightthickness=1,
                highlightbackground=COLORS["border"],
                highlightcolor=COLORS["accent"],
                font=("Arial", 12),
            )
            key_entry.grid(row=0, column=1, sticky="e", ipady=6)

            event_check = tk.Checkbutton(
                row,
                text="one click",
                variable=single_event_var,
                bg=COLORS["panel"],
                fg=COLORS["text"],
                selectcolor=COLORS["input"],
                activebackground=COLORS["panel"],
                activeforeground=COLORS["text"],
                font=("Arial", 12),
            )
            event_check.grid(row=0, column=2, sticky="w", padx=(12, 0))

            self.behavior_rows.append((name_var, key_var, single_event_var, name_entry, key_entry))

        self._update_rows_scroll_region()
        self.focus_first_entry()

    def focus_first_entry(self):
        """Place the cursor in the first behavior-name field."""
        if self.behavior_rows:
            self.behavior_rows[0][3].focus_set()

    def save_behavior_map(self):
        """Validate behavior rows and send the final key map to the main app."""
        behavior_map = {}
        behavior_modes = {}
        errors = []

        for idx, (name_var, key_var, single_event_var, _name_entry, _key_entry) in enumerate(self.behavior_rows, start=1):
            behavior_name = name_var.get().strip()
            key = key_var.get().strip().lower()

            if not behavior_name:
                errors.append(f"Row {idx}: behavior name is empty.")
                continue

            if len(key) != 1 or not key.isprintable():
                errors.append(f"Row {idx}: key must be one printable character, e.g. 1 or a.")
                continue

            if key in {" ", "	", "", "\n"}:
                errors.append(f"Row {idx}: key cannot be space, tab, or enter.")
                continue

            if key in behavior_map:
                errors.append(f"Row {idx}: duplicate key '{key}'.")
                continue

            behavior_map[key] = behavior_name
            behavior_modes[key] = "event" if single_event_var.get() else "duration"

        if errors:
            messagebox.showerror("Behavior setup problem", "\n".join(errors), parent=self)
            return

        self.parent.set_behavior_map(behavior_map, behavior_modes)
        self.destroy()


class BehaviorAnnotatorApp:
    """
    Main application window.

    This class controls:
    - video loading
    - canvas-based frame display
    - playback and speed controls
    - keyboard behavior annotation
    - active bout tracking
    - CSV saving
    """

    def __init__(self, root):
        self.root = root
        self.root.title("Behavior Video Annotator")
        self.root.geometry("1220x820")
        self.root.minsize(1000, 700)

        # -----------------------------
        # File paths and output settings
        # -----------------------------
        self.video_path = None
        self.output_folder = None
        self.csv_path = None

        # -----------------------------
        # Video properties
        # -----------------------------
        self.cap = None                 # cv2.VideoCapture object
        self.fps = 30.0                 # frames per second from the video file
        self.total_frames = 0           # total number of frames in the video
        self.duration_sec = 0.0         # total video duration in seconds
        self.current_frame = 0          # currently displayed frame index

        # -----------------------------
        # Playback state
        # -----------------------------
        self.is_playing = False         # True when video playback is active
        self.after_id = None            # ID of Tkinter's scheduled playback callback
        self.playback_speed = 1.0       # speed multiplier, e.g. 0.5x, 1x, 2x
        self.play_start_time = None     # wall-clock time when playback started/resumed
        self.play_start_frame = 0       # video frame displayed when playback started/resumed
        self.speed_buttons = {}         # speed value -> corresponding button widget

        # -----------------------------
        # Image display state
        # -----------------------------
        self.photo = None               # keeps ImageTk.PhotoImage alive
        self.last_frame_bgr = None      # last OpenCV frame, used for redraw after resize
        self.updating_slider = False    # prevents slider updates from triggering unwanted seeks

        # -----------------------------
        # Annotation state
        # -----------------------------
        self.behavior_map = {}          # key -> behavior name
        self.behavior_modes = {}        # key -> "duration" or "event"
        self.active_bouts = {}          # key -> active bout start metadata
        self.annotations = []           # completed annotation rows waiting/saved to CSV

        # -----------------------------
        # Photometry trace state
        # -----------------------------
        self.photometry_path = None
        self.photometry_time = []       # list of timestamps in seconds
        self.photometry_signals = {}    # signal name -> list of values
        self.photometry_signal_names = []

        # Two independently selectable traces from the same photometry CSV.
        # This is useful when you want to compare two fibers/channels at once.
        self.photometry_signal_var_left = tk.StringVar(value="")
        self.photometry_signal_var_right = tk.StringVar(value="")
        self.photometry_window_var = tk.StringVar(value="60s")
        self.trace_display_mode_var = tk.StringVar(value="2 traces")
        self.photometry_plot_bounds = {}  # canvas widget -> visible x-axis bounds for click-to-seek
        self.last_photometry_draw_wall_time = 0.0

        self.resample_filter = get_lanczos_filter()

        self.build_ui()
        self.bind_keys()
        self.refresh_speed_buttons()

    def build_ui(self):
        """Build all Tkinter widgets in the main window."""
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=0)
        self.root.rowconfigure(1, weight=1)
        self.root.rowconfigure(2, weight=0)

        # -----------------------------
        # Top toolbar
        # -----------------------------
        top_bar = ttk.Frame(self.root, padding=8, style="Toolbar.TFrame")
        top_bar.grid(row=0, column=0, columnspan=2, sticky="ew")

        ttk.Button(top_bar, text="Select video", command=self.choose_video, style="Accent.TButton").pack(side="left", padx=4)
        ttk.Button(top_bar, text="CSV folder", command=self.choose_output_folder).pack(side="left", padx=4)
        ttk.Button(top_bar, text="Load annotation CSV", command=self.load_existing_csv).pack(side="left", padx=4)
        ttk.Button(top_bar, text="Define behaviors", command=self.open_behavior_setup).pack(side="left", padx=4)
        ttk.Button(top_bar, text="Save CSV", command=self.save_csv).pack(side="left", padx=16)
        ttk.Button(top_bar, text="Undo last bout", command=self.undo_last_bout).pack(side="left", padx=4)

        self.file_label_var = tk.StringVar(value="Video: none selected")
        self.csv_label_var = tk.StringVar(value="CSV: choose output folder")
        ttk.Label(top_bar, textvariable=self.file_label_var, style="Muted.TLabel").pack(side="left", padx=(12, 8))
        ttk.Label(top_bar, text="|", style="Muted.TLabel").pack(side="left")
        ttk.Label(top_bar, textvariable=self.csv_label_var, style="Muted.TLabel").pack(side="left", padx=(8, 0))

        # -----------------------------
        # Main video area
        # -----------------------------
        video_area = ttk.Frame(self.root, padding=(8, 0, 8, 8), style="TFrame")
        video_area.grid(row=1, column=0, sticky="nsew")
        video_area.columnconfigure(0, weight=1)
        video_area.rowconfigure(0, weight=1)

        # Canvas is used instead of a Label because it is more reliable for
        # rapidly updating images and redrawing when the window is resized.
        self.video_canvas = tk.Canvas(
            video_area,
            bg=COLORS["video_bg"],
            highlightthickness=0,
            relief="flat",
        )
        self.video_canvas.grid(row=0, column=0, sticky="nsew")
        self.video_canvas.bind("<Configure>", self.on_canvas_resize)
        self.draw_message_on_canvas("Choose a video to begin")

        # -----------------------------
        # Playback control bar
        # -----------------------------
        control_bar = ttk.Frame(video_area, style="TFrame")
        control_bar.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        control_bar.columnconfigure(2, weight=1)

        self.play_button = ttk.Button(control_bar, text="Play", command=self.toggle_play)
        self.play_button.grid(row=0, column=0, padx=4)

        ttk.Button(control_bar, text="-1 frame", command=lambda: self.step_frame(-1)).grid(
            row=0, column=1, padx=4
        )
        ttk.Button(control_bar, text="+1 frame", command=lambda: self.step_frame(1)).grid(
            row=0, column=3, padx=4
        )

        # Slider allows the user to jump to a frame in the video.
        self.frame_slider = ttk.Scale(control_bar, from_=0, to=1, orient="horizontal")
        self.frame_slider.grid(row=0, column=2, sticky="ew", padx=8)
        self.frame_slider.bind("<ButtonRelease-1>", self.on_slider_release)

        # -----------------------------
        # Playback speed buttons
        # -----------------------------
        # These buttons only change the playback delay. They do not change
        # the actual video timestamps or frame numbers saved in the CSV.
        speed_bar = ttk.Frame(control_bar, style="TFrame")
        speed_bar.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(speed_bar, text="Speed:").pack(side="left", padx=(4, 6))

        for speed in SPEED_OPTIONS:
            label = f"{speed:g}x"
            btn = ttk.Button(
                speed_bar,
                text=label,
                width=7,
                style="Speed.TButton",
                command=lambda s=speed: self.set_playback_speed(s),
            )
            btn.pack(side="left", padx=2)
            self.speed_buttons[speed] = btn

        self.speed_label_var = tk.StringVar(value="Current: 1x")
        ttk.Label(speed_bar, textvariable=self.speed_label_var).pack(side="left", padx=10)

        ttk.Button(control_bar, text="Help", command=self.show_help_window).grid(
            row=1, column=3, sticky="e", padx=4, pady=(8, 0)
        )

        # Current time/frame display below controls.
        self.time_var = tk.StringVar(value="00:00:00.000 / 00:00:00.000 | Frame 0 / 0")
        self.time_label = ttk.Label(
            video_area,
            textvariable=self.time_var,
            style="Time.TLabel",
            anchor="center",
            justify="center",
        )
        self.time_label.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        # -----------------------------
        # Right side panel
        # -----------------------------
        side_panel = ttk.Frame(self.root, padding=(0, 0, 8, 8), width=380, style="Panel.TFrame")
        side_panel.grid(row=1, column=1, sticky="ns")
        side_panel.columnconfigure(0, weight=1)

        behavior_frame = ttk.LabelFrame(side_panel, text="Behavior key map", padding=8)
        behavior_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.behavior_text = tk.Text(
            behavior_frame,
            width=42,
            height=5,
            state="disabled",
            wrap="word",
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            font=("Menlo", 12),
        )
        self.behavior_text.pack(fill="both", expand=True)

        active_frame = ttk.LabelFrame(side_panel, text="Currently active bouts", padding=8)
        active_frame.grid(row=1, column=0, sticky="ew", pady=8)
        self.active_list = tk.Listbox(
            active_frame,
            width=46,
            height=4,
            bg=COLORS["input"],
            fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            selectforeground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            font=("Menlo", 12),
        )
        self.active_list.pack(fill="both", expand=True)

        summary_frame = ttk.LabelFrame(side_panel, text="Bout summary", padding=8)
        summary_frame.grid(row=2, column=0, sticky="ew", pady=8)
        self.summary_text = tk.Text(
            summary_frame,
            width=46,
            height=5,
            state="disabled",
            wrap="word",
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            font=("Menlo", 12),
        )
        self.summary_text.pack(fill="both", expand=True)

        log_frame = ttk.LabelFrame(side_panel, text="Completed bouts", padding=8)
        log_frame.grid(row=3, column=0, sticky="nsew", pady=8)
        side_panel.rowconfigure(3, weight=1)
        self.log_list = tk.Listbox(
            log_frame,
            width=46,
            height=36,
            bg=COLORS["input"],
            fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            selectforeground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            font=("Menlo", 12),
            selectmode="extended",
        )
        self.log_list.pack(fill="both", expand=True)
        self.log_list.bind("<Delete>", self.delete_selected_bouts)
        self.log_list.bind("<BackSpace>", self.delete_selected_bouts)

        self.build_photometry_panel()

    def build_photometry_panel(self):
        """Build the bottom dual photometry trace viewer."""
        self.photometry_frame = ttk.LabelFrame(self.root, text="Photometry traces", padding=8)
        self.photometry_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
        self.photometry_frame.columnconfigure(0, weight=1)
        self.photometry_frame.columnconfigure(1, weight=1)

        photometry_top = ttk.Frame(self.photometry_frame, style="TFrame")
        photometry_top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        photometry_top.columnconfigure(8, weight=1)

        self.photometry_status_var = tk.StringVar(value="No photometry CSV loaded")
        ttk.Label(photometry_top, textvariable=self.photometry_status_var, style="Muted.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 12)
        )

        ttk.Label(photometry_top, text="Display:").grid(row=0, column=1, sticky="w", padx=(0, 4))
        self.trace_display_combo = ttk.Combobox(
            photometry_top,
            textvariable=self.trace_display_mode_var,
            values=TRACE_DISPLAY_OPTIONS,
            width=9,
            state="readonly",
        )
        self.trace_display_combo.grid(row=0, column=2, sticky="w", padx=(0, 12))
        self.trace_display_combo.bind("<<ComboboxSelected>>", lambda _event: self.update_trace_display_mode())

        ttk.Label(photometry_top, text="Left:").grid(row=0, column=3, sticky="w", padx=(0, 4))
        self.photometry_signal_combo_left = ttk.Combobox(
            photometry_top,
            textvariable=self.photometry_signal_var_left,
            values=[],
            width=18,
            state="readonly",
        )
        self.photometry_signal_combo_left.grid(row=0, column=4, sticky="w", padx=(0, 12))
        self.photometry_signal_combo_left.bind("<<ComboboxSelected>>", lambda _event: self.draw_photometry_trace(force=True))

        ttk.Label(photometry_top, text="Right:").grid(row=0, column=5, sticky="w", padx=(0, 4))
        self.photometry_signal_combo_right = ttk.Combobox(
            photometry_top,
            textvariable=self.photometry_signal_var_right,
            values=[],
            width=18,
            state="readonly",
        )
        self.photometry_signal_combo_right.grid(row=0, column=6, sticky="w", padx=(0, 12))
        self.photometry_signal_combo_right.bind("<<ComboboxSelected>>", lambda _event: self.draw_photometry_trace(force=True))

        ttk.Label(photometry_top, text="Window:").grid(row=0, column=7, sticky="w", padx=(0, 4))
        self.photometry_window_combo = ttk.Combobox(
            photometry_top,
            textvariable=self.photometry_window_var,
            values=list(PHOTOMETRY_WINDOW_OPTIONS.keys()),
            width=9,
            state="readonly",
        )
        self.photometry_window_combo.grid(row=0, column=8, sticky="w", padx=(0, 12))
        self.photometry_window_combo.bind("<<ComboboxSelected>>", lambda _event: self.update_photometry_window())

        ttk.Button(photometry_top, text="Load photometry CSV", command=self.load_photometry_csv).grid(
            row=0, column=9, sticky="w", padx=(0, 8)
        )
        ttk.Button(photometry_top, text="Clear traces", command=self.clear_photometry_trace).grid(
            row=0, column=10, sticky="w", padx=(0, 8)
        )

        # Two canvases: left and right. Both are synced to the video cursor.
        # Clicking or dragging on either graph seeks the video to that graph time.
        self.photometry_canvas_left = tk.Canvas(
            self.photometry_frame,
            height=170,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.photometry_canvas_left.grid(row=1, column=0, sticky="ew", padx=(0, 4))

        self.photometry_canvas_right = tk.Canvas(
            self.photometry_frame,
            height=170,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.photometry_canvas_right.grid(row=1, column=1, sticky="ew", padx=(4, 0))

        for canvas in (self.photometry_canvas_left, self.photometry_canvas_right):
            canvas.bind("<Configure>", lambda _event: self.draw_photometry_trace(force=True))
            canvas.bind("<Button-1>", self.on_photometry_canvas_seek)
            canvas.bind("<B1-Motion>", self.on_photometry_canvas_seek)

        self.apply_trace_display_mode()
        self.draw_photometry_message("Load a photometry CSV to show the traces here")

    def get_trace_display_mode(self):
        """Return the current trace display mode."""
        mode = self.trace_display_mode_var.get()
        return mode if mode in TRACE_DISPLAY_OPTIONS else "2 traces"

    def update_trace_display_mode(self):
        """Apply No trace / 1 trace / 2 traces layout and redraw."""
        self.apply_trace_display_mode()
        self.draw_photometry_trace(force=True)
        self.root.focus_set()

    def apply_trace_display_mode(self):
        """
        Show/hide the bottom photometry canvases based on the selected mode.

        No trace: no graph canvases are shown.
        1 trace: the left graph spans the full width.
        2 traces: left and right graphs appear side-by-side.
        """
        if not hasattr(self, "photometry_canvas_left") or not hasattr(self, "photometry_canvas_right"):
            return

        mode = self.get_trace_display_mode()

        if mode == "No trace":
            self.photometry_canvas_left.grid_remove()
            self.photometry_canvas_right.grid_remove()
            self.photometry_signal_combo_left.config(state="disabled")
            self.photometry_signal_combo_right.config(state="disabled")
            self.photometry_window_combo.config(state="disabled")
            self.photometry_plot_bounds.clear()
            return

        self.photometry_signal_combo_left.config(state="readonly")
        self.photometry_window_combo.config(state="readonly")

        if mode == "1 trace":
            self.photometry_canvas_right.grid_remove()
            self.photometry_canvas_left.grid(row=1, column=0, columnspan=2, sticky="ew", padx=(0, 0))
            self.photometry_signal_combo_right.config(state="disabled")
        else:
            self.photometry_canvas_left.grid(row=1, column=0, columnspan=1, sticky="ew", padx=(0, 4))
            self.photometry_canvas_right.grid(row=1, column=1, sticky="ew", padx=(4, 0))
            self.photometry_signal_combo_right.config(state="readonly")

    def bind_keys(self):
        """Bind global keyboard controls to the main window."""
        self.root.bind_all("<Key>", self.on_key_press)

    def draw_message_on_canvas(self, message):
        """Show a text message in the middle of the black video canvas."""
        self.video_canvas.delete("all")
        self.video_canvas.update_idletasks()
        width = max(400, self.video_canvas.winfo_width())
        height = max(300, self.video_canvas.winfo_height())
        self.video_canvas.create_text(
            width // 2,
            height // 2,
            text=message,
            fill="white",
            font=("Arial", 18),
            anchor="center",
        )

    def on_canvas_resize(self, event=None):
        """
        Redraw the current frame when the canvas size changes.

        Without this, resizing the app window can leave the old frame at the
        wrong size. We redraw from the last frame already stored in memory
        instead of rereading from disk.
        """
        if self.last_frame_bgr is not None:
            self.draw_frame_on_canvas(self.last_frame_bgr)
        elif self.cap is None:
            self.draw_message_on_canvas("Choose a video to begin")

    def load_photometry_csv(self):
        """Open and load a photometry CSV, then display it below the video."""
        path = filedialog.askopenfilename(
            title="Choose photometry CSV",
            filetypes=[
                ("CSV files", "*.csv"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        loaded = self.read_photometry_csv(path)
        if loaded is None:
            return

        times, signals = loaded
        self.photometry_path = path
        self.photometry_time = times
        self.photometry_signals = signals
        self.photometry_signal_names = list(signals.keys())

        default_left = self.choose_default_photometry_signal(self.photometry_signal_names)
        default_right = self.choose_second_default_photometry_signal(self.photometry_signal_names, default_left)

        self.photometry_signal_var_left.set(default_left)
        self.photometry_signal_var_right.set(default_right)

        self.photometry_signal_combo_left.config(values=self.photometry_signal_names)
        self.photometry_signal_combo_right.config(values=self.photometry_signal_names)

        self.photometry_status_var.set(
            f"Photometry: {Path(path).name}  |  {len(times)} samples  |  window {self.photometry_window_var.get()}"
        )
        self.apply_trace_display_mode()
        self.draw_photometry_trace(force=True)
        self.root.focus_set()

    def read_photometry_csv(self, path):
        """
        Read a photometry CSV.

        Expected format:
        - one time column named timestamp, time, time_sec, t, seconds, etc.
        - one or more numeric signal columns.

        The sample you provided has a timestamp column and signal columns such
        as R_465_F1, R_410_F1, R_560_F1, etc. This reader is intentionally
        flexible so similar files also work.
        """
        try:
            with open(path, "r", newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                raw_fields = reader.fieldnames or []
                if not raw_fields:
                    messagebox.showerror("Photometry CSV problem", "The selected CSV has no header row.")
                    return None

                fields = [field.strip() for field in raw_fields if field is not None]
                lower_to_field = {field.lower(): field for field in fields}

                time_col = None
                preferred_time_names = [
                    "timestamp", "time", "time_sec", "time_s", "time (s)",
                    "time(s)", "seconds", "sec", "t"
                ]
                for name in preferred_time_names:
                    if name in lower_to_field:
                        time_col = lower_to_field[name]
                        break

                # Fallback: derive time from Frame if there is no timestamp column.
                frame_col = lower_to_field.get("frame")
                if time_col is None and frame_col is None:
                    messagebox.showerror(
                        "Photometry CSV problem",
                        "Could not find a time column. Expected something like 'timestamp' or 'time'.",
                    )
                    return None

                candidate_columns = [
                    field for field in fields
                    if field != time_col and field != frame_col
                ]

                times = []
                signals = {field: [] for field in candidate_columns}

                for row_number, row in enumerate(reader, start=2):
                    clean_row = {
                        (key.strip() if key else key): (value.strip() if isinstance(value, str) else value)
                        for key, value in row.items()
                    }

                    try:
                        if time_col is not None:
                            sample_time = float(clean_row.get(time_col, ""))
                        else:
                            if self.fps <= 0:
                                raise ValueError("Cannot derive time from frame because video fps is unknown.")
                            frame_value = float(clean_row.get(frame_col, ""))
                            sample_time = (frame_value - 1.0) / self.fps
                    except Exception:
                        # Skip rows without usable time values.
                        continue

                    times.append(sample_time)

                    for column in candidate_columns:
                        value = clean_row.get(column, "")
                        try:
                            signals[column].append(float(value))
                        except Exception:
                            signals[column].append(None)

                if len(times) < 2:
                    messagebox.showerror(
                        "Photometry CSV problem",
                        "The CSV did not contain enough usable time samples to plot.",
                    )
                    return None

                # Keep only columns that actually have enough numeric values.
                usable_signals = {}
                for column, values in signals.items():
                    numeric_count = sum(value is not None for value in values)
                    if numeric_count >= 2:
                        usable_signals[column] = values

                if not usable_signals:
                    messagebox.showerror(
                        "Photometry CSV problem",
                        "The CSV did not contain any numeric signal columns to plot.",
                    )
                    return None

                # Sort by time, and apply the same order to all signals.
                order = sorted(range(len(times)), key=lambda i: times[i])
                sorted_times = [times[i] for i in order]
                sorted_signals = {
                    column: [values[i] for i in order]
                    for column, values in usable_signals.items()
                }

                return sorted_times, sorted_signals

        except Exception as exc:
            messagebox.showerror("Photometry CSV load error", f"Could not load photometry CSV:\n{exc}")
            return None

    def choose_default_photometry_signal(self, signal_names):
        """Pick a useful default signal from the loaded photometry columns."""
        if not signal_names:
            return ""

        priority_terms = ["r_465", "465", "dff", "df/f", "zscore", "z_score", "signal"]
        for term in priority_terms:
            for name in signal_names:
                if term in name.strip().lower():
                    return name

        return signal_names[0]

    def choose_second_default_photometry_signal(self, signal_names, first_signal):
        """Pick a different default signal for the right graph when possible."""
        if not signal_names:
            return ""

        # Prefer a second fiber/channel if one is available.
        for name in signal_names:
            if name != first_signal and ("f2" in name.lower() or "fiber2" in name.lower()):
                return name

        # Otherwise pick any different numeric signal.
        for name in signal_names:
            if name != first_signal:
                return name

        return first_signal

    def clear_photometry_trace(self):
        """Remove the currently loaded photometry trace from the GUI."""
        self.photometry_path = None
        self.photometry_time = []
        self.photometry_signals = {}
        self.photometry_signal_names = []
        self.photometry_signal_var_left.set("")
        self.photometry_signal_var_right.set("")
        self.photometry_signal_combo_left.config(values=[])
        self.photometry_signal_combo_right.config(values=[])
        self.photometry_plot_bounds.clear()
        self.photometry_status_var.set("No photometry CSV loaded")
        self.apply_trace_display_mode()
        self.draw_photometry_message("Load a photometry CSV to show the traces here")
        self.root.focus_set()

    def draw_photometry_message(self, message):
        """Draw centered helper text in the visible photometry graph area(s)."""
        if self.get_trace_display_mode() == "No trace":
            return

        canvases = []
        if hasattr(self, "photometry_canvas_left"):
            canvases.append(self.photometry_canvas_left)
        if self.get_trace_display_mode() == "2 traces" and hasattr(self, "photometry_canvas_right"):
            canvases.append(self.photometry_canvas_right)

        for canvas in canvases:
            canvas.delete("all")
            canvas.update_idletasks()
            width = max(400, canvas.winfo_width())
            height = max(120, canvas.winfo_height())
            canvas.create_text(
                width // 2,
                height // 2,
                text=message,
                fill=COLORS["muted"],
                font=("Arial", 13),
                anchor="center",
            )

    def draw_photometry_trace(self, force=False):
        """
        Draw visible photometry trace(s) synchronized to the current video time.

        During playback, graph redraw is throttled so speed changes remain smooth.
        Forced redraws are used for seeking, stepping, changing signals/window, and loading.
        """
        if not hasattr(self, "photometry_canvas_left") or not hasattr(self, "photometry_canvas_right"):
            return

        mode = self.get_trace_display_mode()
        if mode == "No trace":
            return

        now = time.perf_counter()
        if self.is_playing and not force:
            if now - self.last_photometry_draw_wall_time < PHOTOMETRY_PLAYBACK_REDRAW_INTERVAL_SEC:
                return
        self.last_photometry_draw_wall_time = now

        if not self.photometry_time or not self.photometry_signals:
            self.draw_photometry_message("Load a photometry CSV to show the traces here")
            return

        self.apply_trace_display_mode()

        self.draw_single_photometry_trace(
            self.photometry_canvas_left,
            self.photometry_signal_var_left.get(),
        )

        if mode == "2 traces":
            self.draw_single_photometry_trace(
                self.photometry_canvas_right,
                self.photometry_signal_var_right.get(),
            )

    def get_selected_photometry_window_sec(self):
        """Return the currently selected photometry window in seconds, or None for full trace."""
        return PHOTOMETRY_WINDOW_OPTIONS.get(self.photometry_window_var.get(), PHOTOMETRY_WINDOW_SEC)

    def update_photometry_window(self):
        """Redraw photometry graphs after the user changes the viewing window."""
        if self.photometry_path and self.photometry_time:
            self.photometry_status_var.set(
                f"Photometry: {Path(self.photometry_path).name}  |  "
                f"{len(self.photometry_time)} samples  |  window {self.photometry_window_var.get()}"
            )
        self.draw_photometry_trace(force=True)
        self.root.focus_set()

    def format_photometry_axis_time(self, seconds, visible_window_sec):
        """
        Format x-axis labels as timestamps instead of raw seconds.

        Short windows keep sub-second detail. Longer windows use HH:MM:SS to
        avoid crowded axis labels.
        """
        timestamp = seconds_to_timestamp(seconds)
        if visible_window_sec <= 30:
            return timestamp
        if visible_window_sec <= 300:
            return timestamp[:-2]  # one decimal place
        return timestamp.split(".")[0]

    def draw_single_photometry_trace(self, canvas, signal_name):
        """
        Draw one photometry trace in a moving window synchronized to video time.

        The vertical cursor is the current video timestamp. Clicking or dragging
        on this canvas uses the stored x-axis bounds to seek the video.
        """
        canvas.delete("all")
        canvas.update_idletasks()
        width = max(400, canvas.winfo_width())
        height = max(120, canvas.winfo_height())

        if not signal_name or signal_name not in self.photometry_signals:
            canvas.create_text(
                width // 2,
                height // 2,
                text="Choose a signal to plot",
                fill=COLORS["muted"],
                font=("Arial", 13),
                anchor="center",
            )
            return

        times = self.photometry_time
        values = self.photometry_signals[signal_name]
        current_time = self.get_current_time_sec() if self.video_path else times[0]

        trace_start = times[0]
        trace_end = times[-1]
        total_trace_sec = max(0.001, trace_end - trace_start)
        selected_window_sec = self.get_selected_photometry_window_sec()
        window_sec = total_trace_sec if selected_window_sec is None else min(selected_window_sec, total_trace_sec)

        x_min = current_time - window_sec / 2
        x_max = current_time + window_sec / 2

        if x_min < trace_start:
            x_min = trace_start
            x_max = trace_start + window_sec
        if x_max > trace_end:
            x_max = trace_end
            x_min = trace_end - window_sec
        x_min = max(trace_start, x_min)
        x_max = min(trace_end, x_max)
        if x_max <= x_min:
            x_max = x_min + 1.0

        left_pad = 56
        right_pad = 16
        top_pad = 18
        bottom_pad = 30
        plot_w = max(10, width - left_pad - right_pad)
        plot_h = max(10, height - top_pad - bottom_pad)

        self.photometry_plot_bounds[canvas] = {
            "x_min": x_min,
            "x_max": x_max,
            "left_pad": left_pad,
            "right_pad": right_pad,
            "plot_w": plot_w,
        }

        visible_indices = [i for i, t in enumerate(times) if x_min <= t <= x_max]
        visible_values = [values[i] for i in visible_indices if values[i] is not None]

        if not visible_indices or not visible_values:
            canvas.create_text(
                width // 2,
                height // 2,
                text="No photometry values in the current video-time window",
                fill=COLORS["muted"],
                font=("Arial", 13),
                anchor="center",
            )
            return

        y_min = min(visible_values)
        y_max = max(visible_values)
        if y_max == y_min:
            pad = abs(y_max) * 0.05 if y_max else 1.0
            y_min -= pad
            y_max += pad
        else:
            pad = (y_max - y_min) * 0.08
            y_min -= pad
            y_max += pad

        canvas.create_rectangle(left_pad, top_pad, width - right_pad, height - bottom_pad, outline=COLORS["border"])

        for frac in [0.25, 0.5, 0.75]:
            y = top_pad + plot_h * frac
            canvas.create_line(left_pad, y, width - right_pad, y, fill=COLORS["grid"])

        tick_fracs = [0, 0.25, 0.5, 0.75, 1.0]
        if plot_w < 420:
            tick_fracs = [0, 0.5, 1.0]

        for frac in tick_fracs:
            x = left_pad + plot_w * frac
            if frac not in (0, 1.0):
                canvas.create_line(x, top_pad, x, height - bottom_pad, fill=COLORS["grid"])

        def x_to_canvas(t):
            return left_pad + ((t - x_min) / (x_max - x_min)) * plot_w

        def y_to_canvas(v):
            return top_pad + (1.0 - ((v - y_min) / (y_max - y_min))) * plot_h

        segment = []
        for i in visible_indices:
            value = values[i]
            if value is None:
                if len(segment) >= 4:
                    canvas.create_line(segment, fill=COLORS["trace"], width=1.5)
                segment = []
                continue
            segment.extend([x_to_canvas(times[i]), y_to_canvas(value)])

        if len(segment) >= 4:
            canvas.create_line(segment, fill=COLORS["trace"], width=1.5)

        cursor_x = x_to_canvas(current_time)
        if left_pad <= cursor_x <= width - right_pad:
            canvas.create_line(cursor_x, top_pad, cursor_x, height - bottom_pad, fill=COLORS["warning"], width=2)
            canvas.create_text(
                cursor_x,
                top_pad + 10,
                text=f"{current_time:.2f}s",
                fill=COLORS["warning"],
                font=("Arial", 10, "bold"),
                anchor="s",
            )

        canvas.create_text(
            left_pad,
            6,
            text=signal_name,
            fill=COLORS["text"],
            font=("Arial", 11, "bold"),
            anchor="nw",
        )
        canvas.create_text(8, top_pad, text=f"{y_max:.3g}", fill=COLORS["muted"], font=("Arial", 10), anchor="nw")
        canvas.create_text(8, height - bottom_pad - 10, text=f"{y_min:.3g}", fill=COLORS["muted"], font=("Arial", 10), anchor="nw")
        for frac in tick_fracs:
            x = left_pad + plot_w * frac
            tick_time = x_min + frac * (x_max - x_min)
            tick_label = self.format_photometry_axis_time(tick_time, x_max - x_min)
            if frac == 0:
                anchor = "sw"
            elif frac == 1.0:
                anchor = "se"
            else:
                anchor = "s"
            canvas.create_text(
                x,
                height - 8,
                text=tick_label,
                fill=COLORS["muted"],
                font=("Arial", 9),
                anchor=anchor,
            )

    def on_photometry_canvas_seek(self, event):
        """
        Seek the video by clicking or dragging on either photometry graph.

        The x-position on the graph is converted back into a photometry time,
        then converted into the closest video frame.
        """
        if self.cap is None or not self.video_path:
            return

        bounds = self.photometry_plot_bounds.get(event.widget)
        if not bounds:
            return

        x = min(max(event.x, bounds["left_pad"]), event.widget.winfo_width() - bounds["right_pad"])
        frac = (x - bounds["left_pad"]) / max(1, bounds["plot_w"])
        target_time = bounds["x_min"] + frac * (bounds["x_max"] - bounds["x_min"])
        self.seek_video_to_time(target_time)

    def seek_video_to_time(self, target_time):
        """Seek the video to a specific timestamp in seconds."""
        if self.cap is None:
            return

        self.pause_video()

        target_time = max(0.0, float(target_time))
        if self.duration_sec > 0:
            target_time = min(target_time, self.duration_sec)

        frame_index = int(round(target_time * self.fps)) if self.fps > 0 else 0
        frame_index = max(0, min(frame_index, max(0, self.total_frames - 1)))
        self.display_frame(frame_index)
        self.draw_photometry_trace(force=True)
        self.root.focus_set()

    def show_help_window(self):
        """Open a detailed help popup explaining how to use the annotator."""
        help_window = tk.Toplevel(self.root)
        help_window.title("How to use Behavior Video Annotator")
        help_window.geometry("760x620")
        help_window.minsize(620, 460)
        help_window.configure(bg=COLORS["bg"])
        help_window.transient(self.root)
        help_window.lift()

        title = tk.Label(
            help_window,
            text="Behavior Video Annotator Help",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("Arial", 18, "bold"),
        )
        title.pack(anchor="w", padx=18, pady=(18, 8))

        help_text = tk.Text(
            help_window,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            wrap="word",
            font=("Arial", 12),
            padx=12,
            pady=12,
        )
        help_text.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        message = """
Basic workflow
1. Click Select video and choose the video you want to annotate.
2. Click CSV folder and choose where the annotation CSV should be saved.
3. Click Define behaviors and enter each behavior name, key, and behavior type.
4. Press Play or use Space to start/pause the video.
5. Press the behavior key while watching the video to annotate.

Duration behaviors
- Use these for behaviors with a start and an end.
- Press the behavior key once to START the behavior.
- Press the same key again to STOP it.
- The CSV saves start time, stop time, duration, start frame, and stop frame.

Single-event behaviors
- Use these for instantaneous events, such as a lick, entry, jump, or contact.
- In Define behaviors, check Single event? for that behavior.
- Pressing the key once immediately saves one row.
- Stop time, duration, stop timestamp, and stop frame stay blank.

Editing an existing annotation CSV
- First load the same video.
- Click Load annotation CSV.
- The app checks that the CSV video_name matches the selected video.
- After loading, you can add more behaviors and save back to the same CSV.

Deleting or undoing annotations
- Undo last bout removes the most recent completed annotation.
- You can select one or more rows in Completed bouts and press Delete or Backspace.

Photometry traces
- Use Load photometry CSV in the bottom Photometry traces panel.
- The CSV should have a time column such as timestamp, time, time_sec, seconds, or t.
- It can contain multiple numeric signal columns.
- Choose one signal for the left graph and another signal for the right graph.
- Use the Display dropdown to choose No trace, 1 trace, or 2 traces.
- Use the Window dropdown to change how much time is shown around the current video time.
- Full shows the entire photometry trace.

Synchronizing video and photometry
- The yellow cursor in each photometry graph shows the current video timestamp.
- As the video plays, pauses, steps, or seeks, the graph cursor updates.
- Click or drag on either photometry graph to jump the video to that timestamp.

Keyboard controls
- Space: play/pause
- Left arrow: go back one frame
- Right arrow: go forward one frame
- Behavior key: start/stop a duration behavior or save a single event

Important note
- Annotation timestamps are based on the video frame currently displayed.
- Playback speed changes how quickly the video is shown, but does not alter saved timestamps.
"""
        help_text.insert("1.0", message.strip())
        help_text.config(state="disabled")

        button_frame = tk.Frame(help_window, bg=COLORS["bg"])
        button_frame.pack(fill="x", padx=18, pady=(0, 18))
        ttk.Button(button_frame, text="Close", command=help_window.destroy).pack(side="right")

    def choose_video(self):
        """Open a file dialog and load the selected video."""
        path = filedialog.askopenfilename(
            title="Choose video file",
            filetypes=[
                ("Video files", "*.mp4 *.mov *.avi *.mkv *.m4v *.mpg *.mpeg"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        self.load_video(path)

    def open_capture(self, path):
        """
        Open a video file using OpenCV, with a backend fallback.

        On macOS, some .mov files work better with AVFoundation. If that fails,
        the function falls back to OpenCV's default backend.
        """
        backends = []

        if sys.platform == "darwin" and hasattr(cv2, "CAP_AVFOUNDATION"):
            backends.append(cv2.CAP_AVFOUNDATION)

        # 0 means default OpenCV backend.
        backends.append(0)

        for backend in backends:
            cap = cv2.VideoCapture(path, backend) if backend else cv2.VideoCapture(path)
            if cap.isOpened():
                return cap
            cap.release()

        return None

    def load_video(self, path):
        """
        Load a video file, read metadata, and display the first frame.

        This resets annotations because each CSV is tied to the selected video.
        """
        self.pause_video()

        # Release any previously opened video before opening a new one.
        if self.cap is not None:
            self.cap.release()
            self.cap = None

        cap = self.open_capture(path)
        if cap is None or not cap.isOpened():
            messagebox.showerror("Video error", f"Could not open video:\n{path}")
            return

        self.cap = cap
        self.video_path = path
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # Some videos do not report frame count correctly. In that case, keep
        # the app from crashing by giving the video at least one frame.
        if self.total_frames <= 0:
            self.total_frames = 1

        self.duration_sec = self.total_frames / self.fps if self.fps > 0 else 0.0
        self.current_frame = 0
        self.last_frame_bgr = None
        self.photo = None

        # Reset annotation state for the new video.
        self.annotations.clear()
        self.active_bouts.clear()
        self.is_playing = False
        self.play_button.config(text="Play")
        self.play_start_time = None

        self.file_label_var.set(f"Video: {Path(path).name}")
        self.frame_slider.config(from_=0, to=max(0, self.total_frames - 1))
        self.update_csv_path()
        self.refresh_all_side_panels()

        # Make sure we can actually decode the first frame.
        # A file can open successfully but still fail to decode because of codec issues.
        ok = self.display_frame(0)
        if not ok:
            messagebox.showerror(
                "Video decode error",
                "The file opened, but OpenCV could not read the first frame.\n\n"
                "This usually means the video codec is not supported by your current OpenCV install.\n"
                "Convert the video to an H.264 .mp4 and try again.\n\n"
                f"File:\n{path}",
            )
            self.draw_message_on_canvas("Could not decode video.\nTry converting to H.264 MP4.")
            return

        self.root.focus_set()

    def load_existing_csv(self):
        """
        Load an already-created annotation CSV for the currently selected video.

        This lets you come back later, open the same video, load its existing
        annotation CSV, and continue adding new behavior bouts. The function
        protects against accidentally loading annotations from the wrong video
        by checking that every row's video_name matches the selected video file.
        """
        if not self.video_path:
            messagebox.showwarning(
                "Choose video first",
                "Choose the video first, then load the existing annotation CSV for that same video.",
            )
            return

        path = filedialog.askopenfilename(
            title="Choose existing annotation CSV",
            filetypes=[
                ("CSV files", "*.csv"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        loaded_rows = self.read_annotation_csv(path)
        if loaded_rows is None:
            return

        expected_video_name = Path(self.video_path).name
        csv_video_names = {row["video_name"] for row in loaded_rows if row.get("video_name")}

        if not csv_video_names:
            messagebox.showerror(
                "CSV problem",
                "This CSV does not contain a usable video_name column, so I cannot verify that it belongs to this video.",
            )
            return

        if csv_video_names != {expected_video_name}:
            messagebox.showerror(
                "Wrong video",
                "This CSV appears to belong to a different video.\n\n"
                f"Selected video:\n{expected_video_name}\n\n"
                f"CSV video name(s):\n{', '.join(sorted(csv_video_names))}\n\n"
                "Load the matching video first, or choose the correct annotation CSV.",
            )
            return

        self.annotations = loaded_rows
        self.csv_path = path
        self.output_folder = str(Path(path).parent)
        self.csv_label_var.set(f"CSV: {self.csv_path}")

        # Rebuild the behavior key map from the CSV. This is useful when you
        # return to an old project and want the app to remember existing keys.
        self.rebuild_behavior_map_from_annotations()

        self.refresh_all_side_panels()
        self.root.focus_set()

        messagebox.showinfo(
            "Existing CSV loaded",
            f"Loaded {len(self.annotations)} existing bout(s).\n\n"
            "You can now define extra behaviors and continue annotating this same video.",
        )

    def read_annotation_csv(self, path):
        """
        Read and validate an annotation CSV.

        The CSV must have the same core columns as this app writes. Extra columns
        are allowed, which means older CSVs that still include video_path can
        still be loaded. Rows are normalized into the current CSV format.
        """
        try:
            with open(path, "r", newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames or []

                missing = [field for field in CSV_FIELDS if field not in fieldnames]
                if missing:
                    messagebox.showerror(
                        "CSV format problem",
                        "This CSV does not match the expected annotation format.\n\n"
                        f"Missing column(s): {', '.join(missing)}",
                    )
                    return None

                rows = []
                for row_number, row in enumerate(reader, start=2):
                    # Skip completely blank rows.
                    if not any((value or "").strip() for value in row.values()):
                        continue

                    try:
                        normalized = {field: (row.get(field, "") or "").strip() for field in CSV_FIELDS}

                        # Standardize numeric fields so the rest of the app can
                        # summarize and sort loaded annotations reliably.
                        # Duration bouts have start/stop/duration values.
                        # Single-event rows intentionally leave stop/duration
                        # columns blank.
                        start_time = float(normalized["start_time_sec"])
                        start_frame = int(float(normalized["start_frame"]))

                        stop_time = float(normalized["stop_time_sec"]) if normalized["stop_time_sec"] else None
                        duration = float(normalized["duration_sec"]) if normalized["duration_sec"] else None
                        stop_frame = int(float(normalized["stop_frame"])) if normalized["stop_frame"] else None

                        normalized["start_time_sec"] = safe_float(start_time)
                        normalized["start_frame"] = start_frame
                        normalized["stop_time_sec"] = safe_float(stop_time) if stop_time is not None else ""
                        normalized["duration_sec"] = safe_float(duration) if duration is not None else ""
                        normalized["stop_frame"] = stop_frame if stop_frame is not None else ""

                        # If timestamp cells are blank for any reason, rebuild
                        # them from seconds when possible.
                        if not normalized["start_timestamp"]:
                            normalized["start_timestamp"] = seconds_to_timestamp(start_time)
                        if stop_time is not None and not normalized["stop_timestamp"]:
                            normalized["stop_timestamp"] = seconds_to_timestamp(stop_time)
                        if stop_time is None:
                            normalized["stop_timestamp"] = ""

                        rows.append(normalized)
                    except Exception as exc:
                        messagebox.showerror(
                            "CSV row problem",
                            f"Could not read row {row_number} from the CSV.\n\n"
                            f"Problem: {exc}",
                        )
                        return None

        except Exception as exc:
            messagebox.showerror("CSV load error", f"Could not load CSV:\n{exc}")
            return None

        rows.sort(
            key=lambda r: (
                int(r["start_frame"]),
                int(r["stop_frame"]) if str(r.get("stop_frame", "")).strip() else int(r["start_frame"]),
            )
        )
        return rows

    def rebuild_behavior_map_from_annotations(self):
        """
        Rebuild behavior keys from loaded annotations.

        If the CSV has rows like key=1, behavior=grooming, this method restores
        that mapping so the user can continue using the same keys. If the same
        key appears with two different behavior names, the first mapping is kept
        and the conflict is reported.
        """
        loaded_map = {}
        loaded_modes = {}
        conflicts = []
        mode_conflicts = []

        for row in self.annotations:
            key = (row.get("key") or "").strip().lower()
            behavior = (row.get("behavior") or "").strip()

            if not key or not behavior:
                continue

            row_mode = "event" if not (
                row.get("stop_time_sec") or row.get("duration_sec") or row.get("stop_frame")
            ) else "duration"

            if key in loaded_map and loaded_map[key] != behavior:
                conflicts.append(f"{key}: {loaded_map[key]} vs {behavior}")
                continue

            if key in loaded_modes and loaded_modes[key] != row_mode:
                mode_conflicts.append(f"{key}: {loaded_modes[key]} vs {row_mode}")
                # Prefer duration if the same key appears as both.
                loaded_modes[key] = "duration"
            else:
                loaded_modes[key] = row_mode

            loaded_map[key] = behavior

        self.behavior_map = loaded_map
        self.behavior_modes = loaded_modes
        self.refresh_behavior_text()

        if conflicts:
            messagebox.showwarning(
                "Behavior key conflicts",
                "Some keys were paired with more than one behavior name in the CSV.\n"
                "The first mapping was kept.\n\n"
                + "\n".join(conflicts[:10]),
            )

        if mode_conflicts:
            messagebox.showwarning(
                "Behavior type conflicts",
                "Some keys appeared as both duration and single-event behaviors in the CSV.\n"
                "Those keys were kept as duration behaviors.\n\n"
                + "\n".join(mode_conflicts[:10]),
            )

    def choose_output_folder(self):
        """Let the user choose where the annotation CSV should be saved."""
        folder = filedialog.askdirectory(title="Choose destination folder for CSV")
        if not folder:
            return

        self.output_folder = folder
        self.update_csv_path()

        # If the default CSV for this selected video already exists, offer to
        # load it instead of starting from a blank annotation set.
        if self.csv_path and os.path.exists(self.csv_path):
            should_load = messagebox.askyesno(
                "Existing annotation CSV found",
                "An annotation CSV already exists for this video in the selected folder.\n\n"
                f"{self.csv_path}\n\n"
                "Load it now so you can continue editing it?",
            )
            if should_load:
                loaded_rows = self.read_annotation_csv(self.csv_path)
                if loaded_rows is not None:
                    expected_video_name = Path(self.video_path).name if self.video_path else None
                    csv_video_names = {row["video_name"] for row in loaded_rows if row.get("video_name")}
                    if expected_video_name and csv_video_names == {expected_video_name}:
                        self.annotations = loaded_rows
                        self.rebuild_behavior_map_from_annotations()
                        self.refresh_all_side_panels()
                        messagebox.showinfo(
                            "Existing CSV loaded",
                            f"Loaded {len(self.annotations)} existing bout(s).",
                        )
                        return
                    else:
                        messagebox.showerror(
                            "Wrong video",
                            "The existing CSV does not match the currently selected video.",
                        )
                        return

        messagebox.showinfo("CSV folder selected", f"CSV folder:\n{folder}")

    def update_csv_path(self):
        """
        Set the CSV file path once both video and output folder are known.

        Example:
            video:  mouse_video_1.mp4
            output: /Users/name/Desktop
            csv:    /Users/name/Desktop/mouse_video_1_behavior_annotations.csv
        """
        if self.video_path and self.output_folder:
            video_stem = Path(self.video_path).stem
            self.csv_path = os.path.join(self.output_folder, f"{video_stem}_behavior_annotations.csv")
            self.csv_label_var.set(f"CSV: {self.csv_path}")
        elif self.output_folder:
            self.csv_path = None
            self.csv_label_var.set(f"CSV folder: {self.output_folder}")
        else:
            self.csv_path = None
            self.csv_label_var.set("CSV: choose output folder")

    def open_behavior_setup(self):
        """Open the behavior/key setup popup."""
        BehaviorSetupWindow(self, self.behavior_map, self.behavior_modes)

    def set_behavior_map(self, behavior_map, behavior_modes=None):
        """Receive the final behavior map and behavior type map from the setup popup."""
        self.behavior_map = behavior_map
        self.behavior_modes = behavior_modes or {
            key: self.behavior_modes.get(key, "duration") for key in behavior_map
        }

        # If a key was active as a duration behavior and is changed to a single
        # event behavior, remove it from active duration tracking.
        for key in list(self.active_bouts.keys()):
            if self.behavior_modes.get(key) == "event" or key not in self.behavior_map:
                self.active_bouts.pop(key, None)

        self.refresh_behavior_text()
        self.refresh_active_list()
        self.root.focus_set()

    def refresh_behavior_text(self):
        """Refresh the behavior key map shown in the right side panel."""
        self.behavior_text.config(state="normal")
        self.behavior_text.delete("1.0", "end")

        if not self.behavior_map:
            self.behavior_text.insert("end", "No behaviors defined yet.")
        else:
            for key, behavior in self.behavior_map.items():
                mode = self.behavior_modes.get(key, "duration")
                mode_label = "single event" if mode == "event" else "duration"
                self.behavior_text.insert("end", f"{behavior}  ⇆  {key}  ({mode_label})\n")

        self.behavior_text.config(state="disabled")

    def refresh_active_list(self):
        """Refresh the list of behaviors that have started but not stopped."""
        self.active_list.delete(0, "end")

        if not self.active_bouts:
            self.active_list.insert("end", "No active bouts")
            return

        for key, bout in self.active_bouts.items():
            start_ts = seconds_to_timestamp(bout["start_time_sec"])
            self.active_list.insert("end", f"{key}: {bout['behavior']} | started {start_ts}")

    def refresh_bout_summary(self):
        """
        Show how many times each behavior has occurred and total completed time.

        This summary uses completed bouts only. A behavior currently running is
        shown in the active-bouts panel and is added here once it is stopped.
        """
        self.summary_text.config(state="normal")
        self.summary_text.delete("1.0", "end")

        if not self.annotations:
            self.summary_text.insert("end", "No completed bouts yet.")
            self.summary_text.config(state="disabled")
            return

        summary = {}
        for row in self.annotations:
            behavior = row["behavior"]
            duration = float(row.get("duration_sec", 0) or 0)
            if behavior not in summary:
                summary[behavior] = {"count": 0, "duration": 0.0}
            summary[behavior]["count"] += 1
            summary[behavior]["duration"] += duration

        for behavior, stats in sorted(summary.items()):
            total_time = seconds_to_timestamp(stats["duration"])
            self.summary_text.insert(
                "end",
                f"{behavior}: {stats['count']} bouts | total {total_time}\n",
            )

        self.summary_text.config(state="disabled")

    def refresh_log_list(self):
        """Refresh the list of completed behavior bouts."""
        self.log_list.delete(0, "end")

        if not self.annotations:
            self.log_list.insert("end", "No completed bouts yet")
            return

        # Show only the most recent 200 in the GUI list to keep the interface responsive.
        # The CSV still stores all annotations.
        # Calculate start index for numbering
        start_idx = max(0, len(self.annotations) - 200)
        
        for i, row in enumerate(self.annotations[-200:], start=start_idx + 1):
            if row.get("duration_sec"):
                line = (
                    f"{i}. {row['behavior']}: {row['key']} | "
                    f"{row['start_timestamp']} → {row['stop_timestamp']} | "
                    f"{row['duration_sec']}s"
                )
            else:
                line = (
                    f"{i}. {row['behavior']}: {row['key']} | "
                    f"event at {row['start_timestamp']}"
                )
            self.log_list.insert("end", line)

        self.log_list.see("end")

    def refresh_all_side_panels(self):
        """Refresh all right-side informational panels."""
        self.refresh_behavior_text()
        self.refresh_active_list()
        self.refresh_bout_summary()
        self.refresh_log_list()

    def read_frame_at(self, frame_index):
        """
        Read a specific frame from the video.

        First, the function tries to seek by frame number. If that fails, it
        tries to seek by timestamp. The timestamp fallback helps with some
        variable-frame-rate videos where exact frame seeking is unreliable.
        """
        if self.cap is None:
            return False, None, 0

        frame_index = max(0, min(int(frame_index), max(0, self.total_frames - 1)))

        # Primary method: seek by frame number.
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ret, frame = self.cap.read()

        # Fallback method: seek by approximate time in milliseconds.
        if not ret and self.fps > 0:
            self.cap.set(cv2.CAP_PROP_POS_MSEC, (frame_index / self.fps) * 1000)
            ret, frame = self.cap.read()

        actual_frame = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1
        if actual_frame < 0:
            actual_frame = frame_index

        return ret, frame, actual_frame

    def display_frame(self, frame_index=None):
        """
        Read and display a video frame.

        Returns True if a frame was successfully displayed and False otherwise.
        """
        if self.cap is None:
            return False

        if frame_index is None:
            frame_index = self.current_frame

        ret, frame, actual_frame = self.read_frame_at(frame_index)
        if not ret or frame is None:
            self.pause_video()
            return False

        self.current_frame = max(0, actual_frame)
        self.last_frame_bgr = frame
        self.draw_frame_on_canvas(frame)

        self.update_time_display()
        self.update_slider()
        return True

    def draw_frame_on_canvas(self, frame_bgr):
        """
        Draw an OpenCV frame on the Tkinter canvas.

        OpenCV stores frames in BGR color order, but Pillow/Tkinter expects RGB.
        This function converts BGR -> RGB, resizes the frame while keeping its
        aspect ratio, then places it in the center of the canvas.
        """
        if frame_bgr is None:
            return

        self.video_canvas.update_idletasks()
        canvas_width = self.video_canvas.winfo_width()
        canvas_height = self.video_canvas.winfo_height()

        # During startup, Tkinter may temporarily report tiny widget sizes.
        # These fallbacks prevent divide-by-zero or invisible images.
        if canvas_width <= 1:
            canvas_width = 800
        if canvas_height <= 1:
            canvas_height = 600

        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(frame_rgb)

        image_width, image_height = image.size
        scale = min(canvas_width / image_width, canvas_height / image_height)
        new_width = max(1, int(image_width * scale))
        new_height = max(1, int(image_height * scale))

        image = image.resize((new_width, new_height), self.resample_filter)

        # Keep a reference to PhotoImage. If this reference is not stored,
        # Tkinter may garbage-collect the image and the canvas will look blank.
        self.photo = ImageTk.PhotoImage(image=image)

        self.video_canvas.delete("all")
        self.video_canvas.create_image(
            canvas_width // 2,
            canvas_height // 2,
            image=self.photo,
            anchor="center",
        )

    def update_time_display(self):
        """Update the readable timestamp, frame counter, and photometry cursor."""
        current_sec = self.get_current_time_sec()
        self.time_var.set(
            f"{seconds_to_timestamp(current_sec)} / {seconds_to_timestamp(self.duration_sec)} "
            f"| Frame {self.current_frame} / {max(0, self.total_frames - 1)}"
        )
        self.draw_photometry_trace(force=not self.is_playing)

    def update_slider(self):
        """Move the frame slider to match the currently displayed frame."""
        self.updating_slider = True
        self.frame_slider.set(self.current_frame)
        self.updating_slider = False

    def get_current_time_sec(self) -> float:
        """
        Convert the current frame number into video time in seconds.

        This is the value used when saving behavior start/stop times.
        """
        if self.fps <= 0:
            return 0.0
        return self.current_frame / self.fps

    def on_slider_release(self, event=None):
        """Seek to the frame selected by the slider after the user releases it."""
        if self.cap is None or self.updating_slider:
            return

        self.pause_video()
        frame_index = int(float(self.frame_slider.get()))
        self.display_frame(frame_index)
        self.root.focus_set()

    def set_playback_speed(self, speed):
        """
        Change video playback speed.

        This changes the delay between displayed frames:
        - 0.5x = frames are shown more slowly
        - 1.0x = normal speed
        - 2.0x = frames are shown faster

        The CSV timestamps remain based on video frame number / fps, so the
        annotation data still refers to true video time.
        """
        self.playback_speed = float(speed)
        self.speed_label_var.set(f"Current: {self.playback_speed:g}x")

        # If the user changes speed while the video is already playing, reset
        # the time anchor so playback does not jump forward or backward.
        if self.is_playing:
            self.play_start_time = time.perf_counter()
            self.play_start_frame = self.current_frame

        self.refresh_speed_buttons()
        self.root.focus_set()

    def refresh_speed_buttons(self):
        """Visually mark the selected speed button."""
        for speed, button in self.speed_buttons.items():
            button.config(text=f"{speed:g}x")
            if speed == self.playback_speed:
                button.config(style="SelectedSpeed.TButton")
            else:
                button.config(style="Speed.TButton")

    def toggle_play(self):
        """Switch between playing and pausing the video."""
        if self.cap is None:
            messagebox.showwarning("No video", "Choose a video first.")
            return

        if self.is_playing:
            self.pause_video()
        else:
            self.play_video()

    def play_video(self):
        """Start video playback."""
        if self.cap is None:
            return

        self.is_playing = True
        self.play_button.config(text="Pause")

        # Anchor playback to wall-clock time. This makes speed buttons reliable
        # because the target frame is computed from elapsed real time.
        self.play_start_time = time.perf_counter()
        self.play_start_frame = self.current_frame

        self.root.focus_set()
        self.play_loop()

    def pause_video(self):
        """Pause video playback and cancel any scheduled playback callback."""
        self.is_playing = False
        self.play_button.config(text="Play")

        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None

    def advance_to_frame_for_playback(self, target_frame):
        """
        Advance playback to a target frame.

        For small jumps, we read frames sequentially because that is smoother
        and faster than seeking. For larger jumps, we seek directly. Larger
        jumps happen naturally at faster playback speeds if the computer cannot
        display every frame in real time.
        """
        target_frame = max(0, min(int(target_frame), max(0, self.total_frames - 1)))

        if target_frame <= self.current_frame:
            return True

        frames_to_advance = target_frame - self.current_frame

        # Sequential read is faster for nearby frames.
        if frames_to_advance <= 5 and self.cap is not None:
            final_frame = None
            actual_frame = self.current_frame

            for _ in range(frames_to_advance):
                ret, frame = self.cap.read()
                if not ret or frame is None:
                    return False
                final_frame = frame
                actual_frame = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1

            self.current_frame = max(0, actual_frame)
            self.last_frame_bgr = final_frame
            self.draw_frame_on_canvas(final_frame)
            self.update_time_display()
            self.update_slider()
            return True

        # If the target frame is far ahead, seek directly.
        return self.display_frame(target_frame)

    def play_loop(self):
        """
        Time-based playback loop.

        The old speed code only shortened the delay between frames. That can
        feel buggy because video decoding and canvas drawing may take longer
        than the requested delay. This version computes which video frame should
        be visible based on real elapsed time and the selected playback speed.
        If needed, it skips frames to keep the video progressing at the chosen
        speed.
        """
        if not self.is_playing:
            return

        if self.current_frame >= self.total_frames - 1:
            self.pause_video()
            return

        if self.play_start_time is None:
            self.play_start_time = time.perf_counter()
            self.play_start_frame = self.current_frame

        elapsed = time.perf_counter() - self.play_start_time
        fps = self.fps if self.fps > 0 else 30.0
        target_frame = self.play_start_frame + int(elapsed * fps * self.playback_speed)
        target_frame = min(target_frame, self.total_frames - 1)

        if target_frame > self.current_frame:
            ok = self.advance_to_frame_for_playback(target_frame)
            if not ok:
                self.pause_video()
                return

        # Check often, but do not rely on this delay alone to determine speed.
        # The actual playback speed comes from the target-frame calculation above.
        # A small but not excessive delay keeps Tkinter responsive and reduces CPU load.
        effective_fps = (self.fps if self.fps > 0 else 30.0) * max(self.playback_speed, 0.1)
        delay_ms = max(8, min(20, int(1000 / max(effective_fps, 1.0) / 2)))
        self.after_id = self.root.after(delay_ms, self.play_loop)

    def step_frame(self, step):
        """Move forward or backward by a small number of frames."""
        if self.cap is None:
            return

        self.pause_video()
        self.display_frame(self.current_frame + step)
        self.root.focus_set()

    def on_key_press(self, event):
        """
        Handle all keyboard input.

        Keyboard rules:
        - Space toggles play/pause.
        - Left arrow moves back one frame.
        - Right arrow moves forward one frame.
        - User-defined behavior keys start/stop behavior bouts.

        If the user is typing into an Entry/Text field, ignore keypresses so
        typing does not accidentally create annotations.
        """
        focused = self.root.focus_get()
        if isinstance(focused, (ttk.Entry, tk.Entry, tk.Text, ttk.Spinbox)):
            return

        if event.keysym == "space":
            self.toggle_play()
            return
        if event.keysym == "Left":
            self.step_frame(-1)
            return
        if event.keysym == "Right":
            self.step_frame(1)
            return

        key = (event.char or "").lower()
        if not key:
            return

        if key in self.behavior_map:
            self.toggle_behavior(key)

    def toggle_behavior(self, key):
        """
        Start or stop a behavior bout for the given key.

        Pressing a behavior key works like a toggle:
        - If behavior is not active, start it.
        - If behavior is already active, stop it and save one CSV row.
        """
        if self.cap is None or not self.video_path:
            messagebox.showwarning("No video", "Choose a video before annotating.")
            return

        if not self.output_folder or not self.csv_path:
            messagebox.showwarning("No CSV folder", "Choose a destination folder for the CSV before annotating.")
            return

        behavior = self.behavior_map[key]
        behavior_mode = self.behavior_modes.get(key, "duration")
        time_sec = self.get_current_time_sec()
        frame = self.current_frame

        # SINGLE-EVENT behavior.
        # One keypress creates one row at the current video time. Stop/duration
        # columns intentionally stay blank so the CSV columns remain unchanged.
        if behavior_mode == "event":
            row = {
                "video_name": Path(self.video_path).name,
                "behavior": behavior,
                "key": key,
                "start_time_sec": safe_float(time_sec),
                "stop_time_sec": "",
                "duration_sec": "",
                "start_timestamp": seconds_to_timestamp(time_sec),
                "stop_timestamp": "",
                "start_frame": frame,
                "stop_frame": "",
                "annotated_at": datetime.now().isoformat(timespec="seconds"),
            }

            self.annotations.append(row)
            self.refresh_active_list()
            self.refresh_bout_summary()
            self.refresh_log_list()
            self.save_csv(show_message=False)
            return

        # START behavior bout.
        if key not in self.active_bouts:
            self.active_bouts[key] = {
                "behavior": behavior,
                "key": key,
                "start_time_sec": time_sec,
                "start_frame": frame,
            }
            self.refresh_active_list()
            return

        # STOP behavior bout.
        start = self.active_bouts.pop(key)
        start_time = start["start_time_sec"]
        stop_time = time_sec
        duration = stop_time - start_time

        start_frame = start["start_frame"]
        stop_frame = frame

        # If the user starts a bout, seeks backward, then stops it, the duration
        # would be negative. Swapping makes the saved row valid instead of crashing.
        if duration < 0:
            start_time, stop_time = stop_time, start_time
            start_frame, stop_frame = stop_frame, start_frame
            duration = stop_time - start_time

        row = {
            "video_name": Path(self.video_path).name,
            "behavior": behavior,
            "key": key,
            "start_time_sec": safe_float(start_time),
            "stop_time_sec": safe_float(stop_time),
            "duration_sec": safe_float(duration),
            "start_timestamp": seconds_to_timestamp(start_time),
            "stop_timestamp": seconds_to_timestamp(stop_time),
            "start_frame": start_frame,
            "stop_frame": stop_frame,
            "annotated_at": datetime.now().isoformat(timespec="seconds"),
        }

        self.annotations.append(row)
        self.refresh_active_list()
        self.refresh_bout_summary()
        self.refresh_log_list()

        # Autosave after every completed bout to reduce risk of data loss.
        self.save_csv(show_message=False)

    def save_csv(self, show_message=True):
        """Write all completed annotations to the CSV file."""
        if not self.csv_path:
            messagebox.showwarning("Missing CSV destination", "Choose a video and CSV folder first.")
            return

        try:
            os.makedirs(os.path.dirname(self.csv_path), exist_ok=True)
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(self.annotations)
        except Exception as exc:
            messagebox.showerror("CSV save error", f"Could not save CSV:\n{exc}")
            return

        if show_message:
            messagebox.showinfo(
                "CSV saved",
                f"Saved {len(self.annotations)} completed bouts to:\n{self.csv_path}",
            )

    def delete_selected_bouts(self, event=None):
        """Delete selected bouts from the completed list."""
        selected_indices = self.log_list.curselection()
        if not selected_indices:
            return
        
        # Get the actual indices in self.annotations
        start_idx = max(0, len(self.annotations) - 200)
        indices_to_delete = [start_idx + i for i in selected_indices]
        
        # Sort in reverse so deletion doesn't mess up indices
        indices_to_delete.sort(reverse=True)
        
        # Get info for confirmation
        deleted_behaviors = []
        for idx in indices_to_delete:
            if 0 <= idx < len(self.annotations):
                deleted_behaviors.append(
                    f"{self.annotations[idx]['behavior']} ({self.annotations[idx]['key']})"
                )
        
        confirm = messagebox.askyesno(
            "Delete selected bouts",
            f"Delete {len(deleted_behaviors)} selected bout(s)?\n\n" + "\n".join(deleted_behaviors),
        )
        if not confirm:
            return
        
        # Delete from annotations
        for idx in indices_to_delete:
            if 0 <= idx < len(self.annotations):
                self.annotations.pop(idx)
        
        self.refresh_bout_summary()
        self.refresh_log_list()
        self.save_csv(show_message=False)

    def undo_last_bout(self):
        """Remove the most recently completed behavior bout."""
        if not self.annotations:
            messagebox.showinfo("Undo", "There are no completed bouts to undo.")
            return

        last = self.annotations[-1]
        confirm = messagebox.askyesno(
            "Undo last bout",
            f"Remove last completed bout?\n\n"
            + (
                f"{last['behavior']} | {last['start_timestamp']} → {last['stop_timestamp']}"
                if last.get("stop_timestamp")
                else f"{last['behavior']} | event at {last['start_timestamp']}"
            ),
        )
        if not confirm:
            return

        self.annotations.pop()
        self.refresh_bout_summary()
        self.refresh_log_list()
        self.save_csv(show_message=False)

    def on_close(self):
        """
        Cleanly close the app.

        If any behavior bout is active, warn the user that it has not been saved
        because it does not have a stop time yet.
        """
        if self.active_bouts:
            active_names = ", ".join([bout["behavior"] for bout in self.active_bouts.values()])
            confirm = messagebox.askyesno(
                "Active bouts not stopped",
                f"These bouts are still active and will not be saved unless stopped:\n\n"
                f"{active_names}\n\nClose anyway?",
            )
            if not confirm:
                return

        if self.annotations and self.csv_path:
            self.save_csv(show_message=False)

        self.pause_video()

        if self.cap is not None:
            self.cap.release()

        self.root.destroy()


def main():
    """Create and run the Tkinter app."""
    root = tk.Tk()
    apply_dark_theme(root)
    set_app_icon(root, APP_ICON_PATH)

    app = BehaviorAnnotatorApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
