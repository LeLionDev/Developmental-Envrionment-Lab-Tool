import functools
import json
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from tkinter import *
from tkinter import font, messagebox

import get_user
from _version import __version__

def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(app_dir(), "poor_man.json")
with open(CONFIG_PATH) as f:
    _config = json.load(f)
ROOT_DIR = _config["poor_man_message_queue_root"]
STATUS_PATH = os.path.join(ROOT_DIR, "status.json")
LAST_MODIFIED = None

WINDOW_CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")
DEFAULT_WINDOW_CORNER = "bottom_right"
WINDOW_CORNER = _config.get("poor_man_window_corner", DEFAULT_WINDOW_CORNER)
if WINDOW_CORNER not in WINDOW_CORNERS:
    WINDOW_CORNER = DEFAULT_WINDOW_CORNER

def save_window_corner(corner):
    _config["poor_man_window_corner"] = corner
    tmp_path = CONFIG_PATH + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(_config, f, indent=4)
    os.replace(tmp_path, CONFIG_PATH)

CURRENT_USER = None

def try_resolve_current_user():
    global CURRENT_USER
    if CURRENT_USER is not None:
        return
    data = get_user.fetch_platform_data()
    if data["full_name"]:
        CURRENT_USER = data["full_name"]

root = Tk(className="Lab Tools")
title = f"Lab Tools {__version__}"
root.title(title)

topmost_enabled = True
popup_open = False  # a dialog or right-click menu is showing

def reassert_topmost():
    # skip while a dialog, menu or the corner picker is up, otherwise re-raising root can bury it
    if topmost_enabled and not popup_open and corner_picker is None:
        root.attributes("-topmost", False)
        root.attributes("-topmost", True)
    root.after(3000, reassert_topmost)

placed_at = None  # where the app last put the window; if it's elsewhere now, the user dragged it

def window_position():
    return root.geometry().split("+", 1)[1]

def apply_window_geometry():
    global placed_at
    if root.state() == "iconic":
        return  # can't be placed while minimized; the <Map> binding does it on restore
    root.update_idletasks()

    window_width = root.winfo_reqwidth()
    window_height = root.winfo_reqheight()

    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()

    # 10px margin on left/right/top edges; 50px on bottom to clear the taskbar
    x = 10 if "left" in WINDOW_CORNER else screen_width - window_width - 10
    y = 10 if "top" in WINDOW_CORNER else screen_height - window_height - 50

    if placed_at is not None and window_position() != placed_at:
        root.geometry(f"{window_width}x{window_height}")
        return

    root.geometry(f"{window_width}x{window_height}+{x}+{y}")
    # apply it now: left pending, Windows keeps the old position when the width changes
    root.update_idletasks()
    placed_at = window_position()

root.bind("<Map>", lambda e: apply_window_geometry() if e.widget is root else None)

corner_picker = None

def close_corner_picker():
    global corner_picker
    if corner_picker is not None:
        corner_picker.destroy()
        corner_picker = None

def move_to_corner(corner):
    global WINDOW_CORNER, placed_at
    WINDOW_CORNER = corner
    placed_at = None  # snap to the corner even if the window was dragged
    save_window_corner(corner)
    close_corner_picker()
    apply_window_geometry()

def show_corner_picker():
    global corner_picker
    if corner_picker is not None:
        close_corner_picker()
        return

    corner_picker = Toplevel(root)
    corner_picker.overrideredirect(True)
    corner_picker.attributes("-topmost", True)
    corner_picker.configure(bg="#2e2e2e")
    corner_picker.bind("<FocusOut>", lambda e: close_corner_picker())

    x = reset_btn.winfo_rootx() + reset_btn.winfo_width() // 2 - 45
    y = reset_btn.winfo_rooty() + reset_btn.winfo_height()
    corner_picker.geometry(f"90x60+{x}+{y}")

    button_grid = {
        "top_left": (0, 0), "top_right": (0, 1),
        "bottom_left": (1, 0), "bottom_right": (1, 1),
    }
    button_label = {
        "top_left": "↖", "top_right": "↗",
        "bottom_left": "↙", "bottom_right": "↘",
    }
    for corner, (row, col) in button_grid.items():
        btn = Button(corner_picker, text=button_label[corner],
                     command=functools.partial(move_to_corner, corner),
                     bg="#2e2e2e", fg="white", bd=0, highlightthickness=0,
                     activebackground="#4a4a4a", activeforeground="white")
        btn.grid(row=row, column=col, sticky="nsew")
        corner_picker.grid_columnconfigure(col, weight=1)
        corner_picker.grid_rowconfigure(row, weight=1)

    corner_picker.focus_set()

def run_background_command(args):
    def _run():
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(args, capture_output=True, text=True, creationflags=creationflags)
        print((result.stdout or result.stderr).strip())
    threading.Thread(target=_run, daemon=True).start()

def kill_all_rdp():
    if not sys.platform.startswith("win32"):
        print("Kill All RDP: only supported on Windows")
        return
    run_background_command(["taskkill", "/IM", "mstsc.exe", "/F"])

def toggle_topmost():
    global topmost_enabled
    topmost_enabled = not topmost_enabled
    root.attributes("-topmost", topmost_enabled)
    topmost_btn.config(text=" 📌 Stay on Top: ON " if topmost_enabled else " 📌 Stay on Top: OFF ")

toolbar = Frame(root, bg="#2e2e2e", height=30)
toolbar.grid(row=0, column=0, columnspan=1, sticky="ew")  # widened to fit lab count once build_lab_widgets runs

reset_btn = Button(toolbar, text=" 🔄 Reset ", command=show_corner_picker, bg="#2e2e2e", fg="white", bd=0, highlightthickness=0, activebackground="#4a4a4a", activeforeground="white")
reset_btn.pack(side="right", fill="y", padx=2)

kill_rdp_btn = Button(toolbar, text=" 💀 Kill All RDP ", command=kill_all_rdp, bg="#2e2e2e", fg="white", bd=0, highlightthickness=0, activebackground="#4a4a4a", activeforeground="white")
kill_rdp_btn.pack(side="right", fill="y", padx=2)

topmost_btn = Button(toolbar, text=" 📌 Stay on Top: ON ", command=toggle_topmost, bg="#2e2e2e", fg="white", bd=0, highlightthickness=0, activebackground="#4a4a4a", activeforeground="white")
topmost_btn.pack(side="right", fill="y", padx=2)

lab_widgets = {}

WAITING_FOR_SERVER_MSG = f"Waiting for server... \nEnsure the {ROOT_DIR} is reachable..."
GATHERING_USER_MSG = "Gathering user details..."

placeholder_label = Label(root, text=WAITING_FOR_SERVER_MSG, anchor="w")
placeholder_label.grid(row=1, column=0, padx=(15, 15), pady=8, sticky="w")

def load_status():
    if not os.path.exists(STATUS_PATH):
        return None

    with open(STATUS_PATH) as f:
        return json.load(f)

request_failed = threading.Event()  # set off the main thread, handled by refresh_status

def write_request(lab, action):
    request = {
        "action": action,
        "user": CURRENT_USER,
        "lab": lab,
        "timestamp": datetime.now().isoformat(),
    }
    uid = uuid.uuid4().hex
    tmp_path = os.path.join(ROOT_DIR, f".req_{uid}.tmp")
    final_path = os.path.join(ROOT_DIR, f"req_{uid}.json")
    try:
        with open(tmp_path, "w") as f:
            json.dump(request, f)
        os.replace(tmp_path, final_path)
    except OSError as e:
        print(f"write_request failed: {e}")
        request_failed.set()

def send_request(lab, action):
    threading.Thread(target=write_request, args=(lab, action), daemon=True).start()

def handle_click(lab, action, button):
    button.config(state="disabled")
    send_request(lab, action)

AVAILABLE_BG = "#2e7d32"
OCCUPIED_BG = "#c62828"
HAZARD_YELLOW = "#f9d71c"
HAZARD_BLACK = "#111111"
HAZARD_STRIPE_WIDTH = 8
HAZARD_FONT = ("Arial", 10, "bold")
HAZARD_TEXT_MARGIN = 4
LAB_PADX = 15

current_status = {}

def lab_info(status, lab):
    # Older servers export {lab: occupant}; newer ones export {lab: {"occupant", "maintenance"}}
    info = status.get(lab)
    if isinstance(info, dict):
        return info.get("occupant"), info.get("maintenance", False)
    return info, False

def hazard_text(lab):
    return f"⚠ {lab} ⚠"

def min_lab_width(lab):
    # room for the whole maintenance label plus a stripe on each side
    text_width = font.Font(font=HAZARD_FONT).measure(hazard_text(lab))
    return text_width + 2 * (HAZARD_TEXT_MARGIN + HAZARD_STRIPE_WIDTH)

def draw_hazard_stripes(canvas, text):
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    canvas.create_rectangle(0, 0, w, h, fill=HAZARD_YELLOW, outline="")
    # diagonal black bands, like crime-scene / caution tape
    for x in range(-h, w + h, HAZARD_STRIPE_WIDTH * 2):
        canvas.create_polygon(x, h, x + HAZARD_STRIPE_WIDTH, h,
                              x + HAZARD_STRIPE_WIDTH + h, 0, x + h, 0,
                              fill=HAZARD_BLACK, outline="")
    label = canvas.create_text(w // 2, h // 2, text=text, fill=HAZARD_YELLOW, font=HAZARD_FONT)
    x1, y1, x2, y2 = canvas.bbox(label)
    backing = canvas.create_rectangle(x1 - HAZARD_TEXT_MARGIN, y1, x2 + HAZARD_TEXT_MARGIN, y2, fill=HAZARD_BLACK, outline="")
    canvas.tag_lower(backing, label)

def ask_yes_no(title, message, **kwargs):
    global popup_open
    popup_open = True
    try:
        root.lift()  # dialog is owned by root, so it stacks directly above it
        return messagebox.askyesno(title, message, parent=root, **kwargs)
    finally:
        popup_open = False

def confirm_kick(lab, occupant, button):
    if ask_yes_no("Force release", f"Kick {occupant} out of {lab}?"):
        handle_click(lab, "force_release", button)

def confirm_maintenance_checkout(lab, button):
    if ask_yes_no("Lab under maintenance",
                  f"{lab} is marked as UNDER MAINTENANCE and may not be fully functional.\n\n"
                  "Check it out anyway?", icon="warning"):
        handle_click(lab, "checkout", button)

def show_lab_menu(lab, event):
    global popup_open
    occupant, maintenance = lab_info(current_status, lab)
    button = lab_widgets[lab][2]

    menu = Menu(root, tearoff=0)  # tearoff=0 removes the dashed "detach" line
    if occupant is not None and occupant != CURRENT_USER:
        menu.add_command(label=f"Kick {occupant}",
                         command=functools.partial(confirm_kick, lab, occupant, button))
    else:
        menu.add_command(label="Kick", state="disabled")
    menu.add_separator()
    if maintenance:
        menu.add_command(label="Clear maintenance",
                         command=functools.partial(send_request, lab, "maintenance_off"))
    else:
        menu.add_command(label="⚠ Mark under maintenance",
                         command=functools.partial(send_request, lab, "maintenance_on"))

    popup_open = True
    try:
        menu.tk_popup(event.x_root, event.y_root)  # on Windows, returns once the menu closes
    finally:
        popup_open = False
        menu.grab_release()

def build_lab_widgets(status):
    placeholder_label.grid_forget()
    toolbar.grid_configure(columnspan=len(status))
    for i, lab in enumerate(sorted(status)):
        # short names would otherwise clip the maintenance label; longer names still widen the lab
        root.grid_columnconfigure(i, minsize=min_lab_width(lab) + 2 * LAB_PADX)

        name_label = Label(root, text=lab, font=("Arial", 10, "bold"), fg="white")
        name_label.grid(row=1, column=i, padx=LAB_PADX, pady=(8, 0), sticky="ew")

        occupant_label = Label(root, anchor="center")
        occupant_label.grid(row=2, column=i, padx=LAB_PADX, pady=(0, 4), sticky="ew")

        button = Button(root)
        button.grid(row=3, column=i, padx=LAB_PADX, pady=(0, 8), sticky="ew")

        # shares name_label's grid cell; swapped in when the lab is under maintenance
        hazard = Canvas(root, width=1, height=name_label.winfo_reqheight(), highlightthickness=0)
        hazard.grid(row=1, column=i, padx=LAB_PADX, pady=(8, 0), sticky="ew")
        hazard.grid_remove()
        hazard.bind("<Configure>", lambda e, c=hazard, t=hazard_text(lab): draw_hazard_stripes(c, t))

        # Button-2 = middle click (Win/Linux), Button-3 = right click (Win/Linux); swapped on macOS
        for widget in (name_label, hazard, occupant_label, button):
            widget.bind("<Button-2>", functools.partial(show_lab_menu, lab))
            widget.bind("<Button-3>", functools.partial(show_lab_menu, lab))

        lab_widgets[lab] = (name_label, occupant_label, button, hazard)

    update_lab_widgets(status)
    apply_window_geometry()

def update_lab_widgets(status):
    global current_status
    current_status = status
    for lab, (name_label, occupant_label, button, hazard) in lab_widgets.items():
        occupant, maintenance = lab_info(status, lab)

        if maintenance:
            name_label.grid_remove()
            hazard.grid()
        else:
            hazard.grid_remove()
            name_label.grid()

        if occupant is None and maintenance:
            name_label.config(bg=AVAILABLE_BG)
            occupant_label.config(text="free (maintenance)")
            button.config(text="⚠ Check Out", state="normal",
                           command=functools.partial(confirm_maintenance_checkout, lab, button))
        elif occupant is None:
            name_label.config(bg=AVAILABLE_BG)
            occupant_label.config(text="free")
            button.config(text="Check Out", state="normal",
                           command=functools.partial(handle_click, lab, "checkout", button))
        elif occupant == CURRENT_USER:
            name_label.config(bg=OCCUPIED_BG)
            occupant_label.config(text=occupant)
            button.config(text="Release", state="normal",
                           command=functools.partial(handle_click, lab, "release", button))
        else:
            name_label.config(bg=OCCUPIED_BG)
            occupant_label.config(text=occupant)
            button.config(text="Occupied", state="disabled")

def refresh_status():
    global LAST_MODIFIED

    try_resolve_current_user()

    if request_failed.is_set():
        # the clicked button was disabled waiting for a change that will never come
        request_failed.clear()
        update_lab_widgets(current_status)

    try:
        modified = os.path.getmtime(STATUS_PATH) if os.path.exists(STATUS_PATH) else None

        if not lab_widgets:
            if modified is None:
                placeholder_label.config(text=WAITING_FOR_SERVER_MSG)
            elif CURRENT_USER is None:
                placeholder_label.config(text=GATHERING_USER_MSG)

        if modified != LAST_MODIFIED and CURRENT_USER is not None:
            status = load_status()
            if status is not None:
                if not lab_widgets:
                    build_lab_widgets(status)
                else:
                    update_lab_widgets(status)
                    apply_window_geometry()
                LAST_MODIFIED = modified
    except Exception as e:
        print(f"refresh_status failed: {e}")
    finally:
        root.after(3000, refresh_status)


refresh_status()
apply_window_geometry()
reassert_topmost()

root.mainloop()
