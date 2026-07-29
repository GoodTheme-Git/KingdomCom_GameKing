#!/usr/bin/env python3
"""
TCF FINANCE TOOL
(C) 2026 TCF Workgroup
Modern Python/Tkinter port of the IBM PCjr BASIC original
Now with spreadsheet support!
"""

import tkinter as tk
from tkinter import simpledialog, messagebox, filedialog, ttk
import os

# Try to import openpyxl for Excel support
try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


class SpreadsheetEditor(tk.Frame):
    """Simple spreadsheet editor widget"""
    def __init__(self, parent, rows=20, cols=10):
        super().__init__(parent)
        self.rows = rows
        self.cols = cols
        self.cells = {}
        self.current_file = None
        
        # Create toolbar
        toolbar = tk.Frame(self, bg="#DDDDDD")
        toolbar.pack(fill=tk.X, padx=2, pady=2)
        
        tk.Label(toolbar, text="Cell:", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        self.cell_ref = tk.Label(toolbar, text="A1", bg="#FFFFFF", width=6, relief=tk.SUNKEN)
        self.cell_ref.pack(side=tk.LEFT, padx=2)
        
        tk.Label(toolbar, text="Value:", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        self.formula_bar = tk.Entry(toolbar, width=50)
        self.formula_bar.pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        self.formula_bar.bind('<Return>', self.apply_formula)
        
        # Create scrollable grid area
        container = tk.Frame(self)
        container.pack(fill=tk.BOTH, expand=True)
        
        # Canvas with scrollbars
        self.canvas = tk.Canvas(container, bg="#FFFFFF")
        v_scroll = tk.Scrollbar(container, orient=tk.VERTICAL, command=self.canvas.yview)
        h_scroll = tk.Scrollbar(container, orient=tk.HORIZONTAL, command=self.canvas.xview)
        
        self.canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # Frame inside canvas for grid
        self.grid_frame = tk.Frame(self.canvas, bg="#FFFFFF")
        self.canvas.create_window((0, 0), window=self.grid_frame, anchor=tk.NW)
        
        self.create_grid()
        
        self.grid_frame.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
    
    def create_grid(self):
        # Column headers (A, B, C, ...)
        for col in range(self.cols):
            header = tk.Label(
                self.grid_frame, 
                text=chr(65 + col),  # A, B, C...
                width=12, 
                relief=tk.RAISED,
                bg="#CCCCCC",
                font=("Consolas", 10, "bold")
            )
            header.grid(row=0, column=col + 1, sticky="nsew")
        
        # Row headers and cells
        for row in range(self.rows):
            # Row number
            header = tk.Label(
                self.grid_frame,
                text=str(row + 1),
                width=4,
                relief=tk.RAISED,
                bg="#CCCCCC",
                font=("Consolas", 10, "bold")
            )
            header.grid(row=row + 1, column=0, sticky="nsew")
            
            # Cells
            for col in range(self.cols):
                cell = tk.Entry(
                    self.grid_frame,
                    width=12,
                    font=("Consolas", 10),
                    relief=tk.SUNKEN
                )
                cell.grid(row=row + 1, column=col + 1, sticky="nsew")
                cell.bind('<FocusIn>', lambda e, r=row, c=col: self.on_cell_focus(r, c))
                cell.bind('<Return>', lambda e, r=row, c=col: self.on_cell_enter(r, c))
                self.cells[(row, col)] = cell
    
    def on_cell_focus(self, row, col):
        col_letter = chr(65 + col)
        self.cell_ref.config(text=f"{col_letter}{row + 1}")
        self.formula_bar.delete(0, tk.END)
        self.formula_bar.insert(0, self.cells[(row, col)].get())
    
    def on_cell_enter(self, row, col):
        # Move to next row
        next_row = row + 1
        if next_row < self.rows:
            self.cells[(next_row, col)].focus_set()
    
    def apply_formula(self, event=None):
        # Get current cell from cell_ref
        ref = self.cell_ref.cget("text")
        col = ord(ref[0]) - 65
        row = int(ref[1:]) - 1
        
        value = self.formula_bar.get()
        
        # Simple formula evaluation (SUM, basic math)
        if value.startswith('='):
            try:
                result = self.evaluate_formula(value[1:])
                self.cells[(row, col)].delete(0, tk.END)
                self.cells[(row, col)].insert(0, str(result))
            except:
                self.cells[(row, col)].delete(0, tk.END)
                self.cells[(row, col)].insert(0, "#ERROR")
        else:
            self.cells[(row, col)].delete(0, tk.END)
            self.cells[(row, col)].insert(0, value)
    
    def evaluate_formula(self, formula):
        # Handle SUM(A1:A5) style formulas
        formula_upper = formula.upper()
        if formula_upper.startswith('SUM(') and formula_upper.endswith(')'):
            range_str = formula_upper[4:-1]
            if ':' in range_str:
                start, end = range_str.split(':')
                return self.sum_range(start.strip(), end.strip())
        
        # Try basic math evaluation (be careful with this in production!)
        # Replace cell references with values
        import re
        cell_pattern = r'([A-Z])(\d+)'
        
        def replace_cell(match):
            col = ord(match.group(1)) - 65
            row = int(match.group(2)) - 1
            val = self.cells.get((row, col))
            if val:
                cell_val = val.get()
                try:
                    return str(float(cell_val))
                except:
                    return '0'
            return '0'
        
        expr = re.sub(cell_pattern, replace_cell, formula.upper())
        return eval(expr)  # Note: eval is dangerous, just for demo
    
    def sum_range(self, start, end):
        start_col = ord(start[0]) - 65
        start_row = int(start[1:]) - 1
        end_col = ord(end[0]) - 65
        end_row = int(end[1:]) - 1
        
        total = 0
        for row in range(start_row, end_row + 1):
            for col in range(start_col, end_col + 1):
                cell = self.cells.get((row, col))
                if cell:
                    try:
                        total += float(cell.get())
                    except:
                        pass
        return total
    
    def save_to_excel(self, filename):
        if not HAS_OPENPYXL:
            messagebox.showerror("Error", "openpyxl not installed!\n\nRun: pip install openpyxl")
            return False
        
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"
        
        for (row, col), cell in self.cells.items():
            value = cell.get()
            if value:
                try:
                    ws.cell(row=row + 1, column=col + 1, value=float(value))
                except:
                    ws.cell(row=row + 1, column=col + 1, value=value)
        
        wb.save(filename)
        self.current_file = filename
        return True
    
    def load_from_excel(self, filename):
        if not HAS_OPENPYXL:
            messagebox.showerror("Error", "openpyxl not installed!\n\nRun: pip install openpyxl")
            return False
        
        wb = openpyxl.load_workbook(filename)
        ws = wb.active
        
        # Clear existing
        for cell in self.cells.values():
            cell.delete(0, tk.END)
        
        # Load data
        for row in range(1, min(ws.max_row + 1, self.rows + 1)):
            for col in range(1, min(ws.max_column + 1, self.cols + 1)):
                value = ws.cell(row=row, column=col).value
                if value is not None:
                    self.cells[(row - 1, col - 1)].insert(0, str(value))
        
        self.current_file = filename
        return True


class TextEditor(tk.Frame):
    """Simple text editor widget"""
    def __init__(self, parent, rich=False):
        super().__init__(parent)
        self.rich = rich
        self.current_file = None
        
        # Toolbar
        toolbar = tk.Frame(self, bg="#DDDDDD")
        toolbar.pack(fill=tk.X, padx=2, pady=2)
        
        if rich:
            tk.Button(toolbar, text="Bold", command=self.toggle_bold).pack(side=tk.LEFT, padx=2)
            tk.Button(toolbar, text="Italic", command=self.toggle_italic).pack(side=tk.LEFT, padx=2)
            tk.Label(toolbar, text="|", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        
        tk.Label(toolbar, text="Font:", bg="#DDDDDD").pack(side=tk.LEFT, padx=2)
        self.font_var = tk.StringVar(value="Consolas")
        font_combo = ttk.Combobox(toolbar, textvariable=self.font_var, width=15)
        font_combo['values'] = ('Consolas', 'Arial', 'Times New Roman', 'Courier New')
        font_combo.pack(side=tk.LEFT, padx=2)
        font_combo.bind('<<ComboboxSelected>>', self.change_font)
        
        tk.Label(toolbar, text="Size:", bg="#DDDDDD").pack(side=tk.LEFT, padx=2)
        self.size_var = tk.StringVar(value="12")
        size_combo = ttk.Combobox(toolbar, textvariable=self.size_var, width=5)
        size_combo['values'] = ('8', '10', '12', '14', '16', '18', '24', '36')
        size_combo.pack(side=tk.LEFT, padx=2)
        size_combo.bind('<<ComboboxSelected>>', self.change_font)
        
        # Text area with scrollbar
        text_frame = tk.Frame(self)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        
        scrollbar = tk.Scrollbar(text_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.text = tk.Text(
            text_frame,
            font=("Consolas", 12),
            wrap=tk.WORD,
            yscrollcommand=scrollbar.set
        )
        self.text.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.text.yview)
        
        # Configure tags for rich text
        self.text.tag_configure("bold", font=("Consolas", 12, "bold"))
        self.text.tag_configure("italic", font=("Consolas", 12, "italic"))
    
    def toggle_bold(self):
        try:
            self.text.tag_add("bold", tk.SEL_FIRST, tk.SEL_LAST)
        except tk.TclError:
            pass
    
    def toggle_italic(self):
        try:
            self.text.tag_add("italic", tk.SEL_FIRST, tk.SEL_LAST)
        except tk.TclError:
            pass
    
    def change_font(self, event=None):
        font_name = self.font_var.get()
        font_size = int(self.size_var.get())
        self.text.configure(font=(font_name, font_size))
    
    def get_content(self):
        return self.text.get("1.0", tk.END)
    
    def set_content(self, content):
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", content)


class DrawingEditor(tk.Frame):
    """Simple drawing program widget"""
    def __init__(self, parent):
        super().__init__(parent)
        self.current_file = None
        
        # Drawing state
        self.current_tool = "pencil"
        self.current_color = "#000000"
        self.brush_size = 3
        self.last_x = None
        self.last_y = None
        self.shape_start = None
        self.temp_shape = None
        
        # Toolbar
        toolbar = tk.Frame(self, bg="#DDDDDD")
        toolbar.pack(fill=tk.X, padx=2, pady=2)
        
        # Tool buttons
        tk.Label(toolbar, text="Tool:", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        
        self.tool_var = tk.StringVar(value="pencil")
        tools = [
            ("✏️ Pencil", "pencil"),
            ("━ Line", "line"),
            ("▭ Rect", "rectangle"),
            ("◯ Oval", "oval"),
            ("▮ Fill Rect", "fillrect"),
            ("● Fill Oval", "filloval"),
            ("🧽 Eraser", "eraser"),
        ]
        
        for text, tool in tools:
            btn = tk.Radiobutton(
                toolbar,
                text=text,
                variable=self.tool_var,
                value=tool,
                indicatoron=0,
                width=10,
                bg="#CCCCCC",
                selectcolor="#FF8800",
                command=lambda t=tool: self.set_tool(t)
            )
            btn.pack(side=tk.LEFT, padx=2)
        
        tk.Label(toolbar, text="  |  ", bg="#DDDDDD").pack(side=tk.LEFT)
        
        # Color picker
        tk.Label(toolbar, text="Color:", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        self.color_btn = tk.Button(
            toolbar,
            text="  ",
            bg=self.current_color,
            width=3,
            command=self.pick_color
        )
        self.color_btn.pack(side=tk.LEFT, padx=2)
        
        # Quick colors
        quick_colors = ["#000000", "#FFFFFF", "#FF0000", "#00FF00", "#0000FF", 
                        "#FFFF00", "#FF00FF", "#00FFFF", "#FF8800", "#888888"]
        for color in quick_colors:
            btn = tk.Button(
                toolbar,
                text="",
                bg=color,
                width=2,
                height=1,
                command=lambda c=color: self.set_color(c)
            )
            btn.pack(side=tk.LEFT, padx=1)
        
        tk.Label(toolbar, text="  |  ", bg="#DDDDDD").pack(side=tk.LEFT)
        
        # Brush size
        tk.Label(toolbar, text="Size:", bg="#DDDDDD").pack(side=tk.LEFT, padx=5)
        self.size_var = tk.IntVar(value=3)
        size_scale = tk.Scale(
            toolbar,
            from_=1,
            to=20,
            orient=tk.HORIZONTAL,
            variable=self.size_var,
            length=100,
            bg="#DDDDDD",
            command=lambda v: self.set_brush_size(int(v))
        )
        size_scale.pack(side=tk.LEFT, padx=2)
        
        tk.Label(toolbar, text="  |  ", bg="#DDDDDD").pack(side=tk.LEFT)
        
        # Clear button
        tk.Button(toolbar, text="🗑️ Clear", command=self.clear_canvas).pack(side=tk.LEFT, padx=5)
        
        # Canvas
        canvas_frame = tk.Frame(self, bg="#FFFFFF")
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        
        # Scrollbars
        h_scroll = tk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        v_scroll = tk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.canvas = tk.Canvas(
            canvas_frame,
            bg="#FFFFFF",
            width=800,
            height=600,
            scrollregion=(0, 0, 1600, 1200),
            xscrollcommand=h_scroll.set,
            yscrollcommand=v_scroll.set,
            cursor="crosshair"
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        h_scroll.config(command=self.canvas.xview)
        v_scroll.config(command=self.canvas.yview)
        
        # Bind mouse events
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        
        # Status bar for coordinates
        self.status = tk.Label(self, text="Ready - Click and drag to draw", anchor=tk.W, bg="#EEEEEE")
        self.status.pack(fill=tk.X)
    
    def set_tool(self, tool):
        self.current_tool = tool
        if tool == "eraser":
            self.canvas.config(cursor="circle")
        else:
            self.canvas.config(cursor="crosshair")
    
    def set_color(self, color):
        self.current_color = color
        self.color_btn.config(bg=color)
    
    def pick_color(self):
        from tkinter import colorchooser
        color = colorchooser.askcolor(color=self.current_color, title="Pick a Color")
        if color[1]:
            self.set_color(color[1])
    
    def set_brush_size(self, size):
        self.brush_size = size
    
    def get_canvas_coords(self, event):
        # Convert screen coords to canvas coords (for scrolling)
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        return x, y
    
    def on_mouse_down(self, event):
        x, y = self.get_canvas_coords(event)
        self.last_x = x
        self.last_y = y
        self.shape_start = (x, y)
        self.status.config(text=f"Drawing at ({int(x)}, {int(y)})")
    
    def on_mouse_drag(self, event):
        x, y = self.get_canvas_coords(event)
        
        if self.current_tool == "pencil":
            if self.last_x and self.last_y:
                self.canvas.create_line(
                    self.last_x, self.last_y, x, y,
                    fill=self.current_color,
                    width=self.brush_size,
                    capstyle=tk.ROUND,
                    smooth=True
                )
            self.last_x = x
            self.last_y = y
            
        elif self.current_tool == "eraser":
            if self.last_x and self.last_y:
                self.canvas.create_line(
                    self.last_x, self.last_y, x, y,
                    fill="#FFFFFF",
                    width=self.brush_size * 3,
                    capstyle=tk.ROUND,
                    smooth=True
                )
            self.last_x = x
            self.last_y = y
            
        elif self.current_tool in ["line", "rectangle", "oval", "fillrect", "filloval"]:
            # Delete temporary shape
            if self.temp_shape:
                self.canvas.delete(self.temp_shape)
            
            sx, sy = self.shape_start
            
            if self.current_tool == "line":
                self.temp_shape = self.canvas.create_line(
                    sx, sy, x, y,
                    fill=self.current_color,
                    width=self.brush_size
                )
            elif self.current_tool == "rectangle":
                self.temp_shape = self.canvas.create_rectangle(
                    sx, sy, x, y,
                    outline=self.current_color,
                    width=self.brush_size
                )
            elif self.current_tool == "oval":
                self.temp_shape = self.canvas.create_oval(
                    sx, sy, x, y,
                    outline=self.current_color,
                    width=self.brush_size
                )
            elif self.current_tool == "fillrect":
                self.temp_shape = self.canvas.create_rectangle(
                    sx, sy, x, y,
                    fill=self.current_color,
                    outline=self.current_color
                )
            elif self.current_tool == "filloval":
                self.temp_shape = self.canvas.create_oval(
                    sx, sy, x, y,
                    fill=self.current_color,
                    outline=self.current_color
                )
        
        self.status.config(text=f"Drawing at ({int(x)}, {int(y)}) - Size: {self.brush_size}px")
    
    def on_mouse_up(self, event):
        self.temp_shape = None  # Keep the shape (don't delete on release)
        self.last_x = None
        self.last_y = None
        self.shape_start = None
        self.status.config(text="Ready - Click and drag to draw")
    
    def clear_canvas(self):
        self.canvas.delete("all")
    
    def save_to_file(self, filename):
        """Save canvas as PostScript (can be converted to image)"""
        try:
            # Try to save as PNG using PIL if available
            from PIL import Image
            import io
            
            # Get canvas as PostScript
            ps = self.canvas.postscript(colormode='color')
            
            # This is a simplified approach - save as .ps and note about conversion
            if filename.endswith('.ps') or filename.endswith('.eps'):
                with open(filename, 'w') as f:
                    f.write(ps)
                return True
            else:
                # For PNG, we need ghostscript or save raw PS with note
                ps_file = filename.rsplit('.', 1)[0] + '.ps'
                with open(ps_file, 'w') as f:
                    f.write(ps)
                return True
        except ImportError:
            # Just save as PostScript
            ps_file = filename.rsplit('.', 1)[0] + '.ps'
            ps = self.canvas.postscript(colormode='color')
            with open(ps_file, 'w') as f:
                f.write(ps)
            return True
        except Exception as e:
            print(f"Error saving: {e}")
            return False


class SplashScreen:
    """Retro-style splash screen with loading animation"""
    def __init__(self, on_complete):
        self.on_complete = on_complete
        self.root = tk.Tk()
        self.root.title("TCF Finance Tool")
        
        # Fullscreen splash
        self.root.attributes('-fullscreen', True)
        self.root.configure(bg="#0000AA")
        
        # Also bind Escape to skip
        self.root.bind('<Escape>', self.skip_splash)
        self.root.bind('<Return>', self.skip_splash)
        self.root.bind('<space>', self.skip_splash)
        
        # Main frame
        self.frame = tk.Frame(self.root, bg="#0000AA")
        self.frame.pack(expand=True, fill=tk.BOTH)
        
        # Logo area - TCF arranged as user described
        logo_text = """




                                        ╔═══════════════════════════════════════╗
                                        ║                                       ║
                                        ║                 - C -                 ║
                                        ║                                       ║
                                        ║            T           F              ║
                                        ║                                       ║
                                        ╚═══════════════════════════════════════╝



                                           T C F   F I N A N C E   T O O L
                                                      v2.0

                                            (C) 2026 TCF Workgroup

"""
        
        self.logo_label = tk.Label(
            self.frame,
            text=logo_text,
            font=("Consolas", 10),
            fg="#FFFFFF",
            bg="#0000AA",
            justify=tk.CENTER
        )
        self.logo_label.pack(pady=20)
        
        # Loading text area (scrolling rapid-fire text)
        self.loading_frame = tk.Frame(self.frame, bg="#000000", relief=tk.SUNKEN, bd=2)
        self.loading_frame.pack(fill=tk.X, padx=50, pady=10)
        
        self.loading_text = tk.Text(
            self.loading_frame,
            font=("Consolas", 9),
            fg="#00FF00",
            bg="#000000",
            height=8,
            width=80,
            state=tk.DISABLED
        )
        self.loading_text.pack(padx=5, pady=5)
        
        # Status label
        self.status_label = tk.Label(
            self.frame,
            text="Initializing...",
            font=("Consolas", 12),
            fg="#FFFF00",
            bg="#0000AA"
        )
        self.status_label.pack(pady=10)
        
        # Skip hint
        self.skip_label = tk.Label(
            self.frame,
            text="Press ENTER, SPACE, or ESC to skip",
            font=("Consolas", 9),
            fg="#888888",
            bg="#0000AA"
        )
        self.skip_label.pack(side=tk.BOTTOM, pady=20)
        
        # Loading messages to cycle through
        self.loading_messages = [
            "Initializing TCF Finance Core...",
            "Loading spreadsheet engine...",
            "Initializing cell parser...",
            "Loading formula evaluator...",
            "SUM() function loaded",
            "AVERAGE() function loaded",
            "Loading text editor module...",
            "Initializing rich text formatter...",
            "Loading font manager...",
            "Loading drawing canvas...",
            "Initializing brush engine...",
            "Loading shape tools...",
            "Rectangle tool loaded",
            "Oval tool loaded",
            "Line tool loaded",
            "Pencil tool loaded",
            "Eraser tool loaded",
            "Loading color picker...",
            "Initializing workgroup system...",
            "Loading TCF branding templates...",
            "Verifying workgroup credentials...",
            "Loading calculator module...",
            "Initializing menu system...",
            "Loading file handlers...",
            "Checking for openpyxl...",
            "Excel support: checking...",
            "Loading preferences...",
            "Initializing display manager...",
            "Loading color schemes...",
            "Blue background: OK",
            "White bars: OK",
            "Orange selector: OK",
            "Setting up keyboard shortcuts...",
            "F11 fullscreen: bound",
            "ESC exit fullscreen: bound",
            "Loading status bar...",
            "Initializing document manager...",
            "Memory allocation: OK",
            "System check: PASSED",
            "All modules loaded successfully",
        ]
        
        self.current_line = 0
        self.skipped = False
        self.start_time = None
        
        # Start the loading animation
        self.root.after(100, self.start_loading)
    
    def skip_splash(self, event=None):
        self.skipped = True
        self.finish()
    
    def start_loading(self):
        import time
        self.start_time = time.time()
        self.animate_loading()
    
    def animate_loading(self):
        import time
        import random
        
        if self.skipped:
            return
        
        elapsed = time.time() - self.start_time
        
        # Run for 3-5 seconds
        if elapsed >= 4.0:
            self.finish()
            return
        
        # Occasionally show "Loading, please wait..." for 1 second
        if random.random() < 0.08 and elapsed < 3.0:
            self.status_label.config(text="Loading, please wait . . .")
            self.root.after(1000, self.continue_loading)
            return
        
        self.continue_loading()
    
    def continue_loading(self):
        import random
        
        if self.skipped:
            return
        
        # Add rapid-fire text
        if self.current_line < len(self.loading_messages):
            msg = self.loading_messages[self.current_line]
            self.current_line += 1
        else:
            # Random technical-looking messages
            random_msgs = [
                f"Memory block 0x{random.randint(0x1000, 0xFFFF):04X}: OK",
                f"Sector {random.randint(1, 999)}: verified",
                f"Module check: PASSED",
                f"Buffer allocated: {random.randint(64, 512)}KB",
                f"Cache initialized: {random.randint(1, 8)}MB",
                "Checksum: valid",
                "Integrity check: OK",
                f"Thread {random.randint(1, 16)} ready",
            ]
            msg = random.choice(random_msgs)
        
        # Add to text widget
        self.loading_text.config(state=tk.NORMAL)
        self.loading_text.insert(tk.END, f"> {msg}\n")
        self.loading_text.see(tk.END)
        self.loading_text.config(state=tk.DISABLED)
        
        # Update status
        statuses = [
            "Initializing...",
            "Loading modules...",
            "Please wait...",
            "Almost ready...",
            "Configuring system...",
        ]
        self.status_label.config(text=random.choice(statuses))
        
        # Schedule next update (rapid fire: 50-150ms)
        delay = random.randint(50, 150)
        self.root.after(delay, self.animate_loading)
    
    def finish(self):
        self.status_label.config(text="Ready!")
        self.root.after(300, self.close_and_start)
    
    def close_and_start(self):
        self.root.destroy()
        self.on_complete()
    
    def run(self):
        self.root.mainloop()


class TCFFinance:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("TCF Finance Tool")
        
        # Start fullscreen
        self.root.attributes('-fullscreen', True)
        self.fullscreen = True
        
        # Bind Escape to exit fullscreen, F11 to toggle
        self.root.bind('<Escape>', self.exit_fullscreen)
        self.root.bind('<F11>', self.toggle_fullscreen)
        
        self.workgroup = "TCF"
        self.color_on = True
        self.current_editor = None
        self.current_doc_type = None
        
        # Colors matching original PCjr version
        self.colors = {
            "bar_bg": "#FFFFFF",
            "bar_fg": "#000000",
            "main_bg": "#0000AA",
            "main_fg": "#FFFFFF",
            "select_bg": "#FF8800",
            "select_fg": "#000000",
            "mono_bg": "#000000",
            "mono_fg": "#AAAAAA"
        }
        
        self.setup_ui()
        self.apply_colors()
        self.show_welcome()
    
    def toggle_fullscreen(self, event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes('-fullscreen', self.fullscreen)
        return "break"
    
    def exit_fullscreen(self, event=None):
        self.fullscreen = False
        self.root.attributes('-fullscreen', False)
        self.root.geometry("1024x768")
        return "break"
    
    def setup_ui(self):
        # Create menubar
        self.menubar = tk.Menu(self.root)
        self.root.config(menu=self.menubar)
        
        # File menu (index 0)
        self.file_menu = tk.Menu(self.menubar, tearoff=0)
        self.file_menu.add_command(label="New", command=self.new_document)
        self.file_menu.add_command(label="Open", command=self.open_file)
        self.file_menu.add_command(label="Save", command=self.save_file)
        self.file_menu.add_command(label="Save As", command=self.save_as)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit", command=self.root.quit)
        self.menubar.add_cascade(label="File", menu=self.file_menu)
        
        # Edit menu (index 1)
        self.edit_menu = tk.Menu(self.menubar, tearoff=0)
        self.edit_menu.add_command(label="Preferences", command=self.preferences)
        self.menubar.add_cascade(label="Edit", menu=self.edit_menu)
        
        # View menu (index 2)
        self.view_menu = tk.Menu(self.menubar, tearoff=0)
        self.view_menu.add_command(label="Color On/Off", command=self.toggle_color)
        self.view_menu.add_separator()
        self.view_menu.add_command(label="Toggle Fullscreen (F11)", command=self.toggle_fullscreen)
        self.view_menu.add_command(label="Exit Fullscreen (Esc)", command=self.exit_fullscreen)
        self.menubar.add_cascade(label="View", menu=self.view_menu)
        
        # Tool menu (index 3)
        self.tool_menu = tk.Menu(self.menubar, tearoff=0)
        self.tool_menu.add_command(label="Calculator", command=self.show_calculator)
        self.tool_menu.add_separator()
        self.tool_menu.add_command(label="Mouse", state=tk.DISABLED)
        self.tool_menu.add_command(label="Select", state=tk.DISABLED)
        self.tool_menu.add_command(label="Fill", state=tk.DISABLED)
        self.menubar.add_cascade(label="Tool", menu=self.tool_menu)
        
        # Workgroup menu (index 4)
        self.workgroup_menu = tk.Menu(self.menubar, tearoff=0)
        self.workgroup_menu.add_command(label="Set Workgroup...", command=self.set_workgroup)
        self.workgroup_menu.add_command(label="Workgroup Info", command=self.workgroup_info)
        self.menubar.add_cascade(label=f"Workgroup ({self.workgroup})", menu=self.workgroup_menu)
        
        # Help menu (index 5)
        self.help_menu = tk.Menu(self.menubar, tearoff=0)
        self.help_menu.add_command(label="About", command=self.show_about)
        self.menubar.add_cascade(label="Help", menu=self.help_menu)
        
        # Main content area
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Status bar
        self.status_frame = tk.Frame(self.root, height=25)
        self.status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        self.status_frame.pack_propagate(False)
        
        self.status_label = tk.Label(
            self.status_frame,
            text=f"TCF Finance Tool running. (C) 2026 {self.workgroup} Workgroup.  |  F11: Toggle Fullscreen  |  Esc: Exit Fullscreen",
            anchor=tk.W,
            padx=10,
            font=("Consolas", 10)
        )
        self.status_label.pack(fill=tk.BOTH, expand=True)
    
    def show_welcome(self):
        # Clear main frame
        for widget in self.main_frame.winfo_children():
            widget.destroy()
        
        self.current_editor = None
        self.current_doc_type = None
        
        # Welcome content
        welcome = tk.Label(
            self.main_frame,
            text=f"""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║                    TCF FINANCE TOOL                          ║
║                                                              ║
║              Welcome to the {self.workgroup} Workgroup              ║
║                   Finance System                             ║
║                                                              ║
║         ─────────────────────────────────────────            ║
║                                                              ║
║              Use File → New to create:                       ║
║                                                              ║
║              • Spreadsheet Document                          ║
║              • Rich Text Document                            ║
║              • ASCII Text Document                           ║
║              • TCF Branded Guide                             ║
║              • Drawing Document                              ║
║                                                              ║
║         ─────────────────────────────────────────            ║
║                                                              ║
║                    (C) 2026 {self.workgroup} Workgroup              ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
""",
            font=("Consolas", 14),
            justify=tk.CENTER
        )
        welcome.pack(expand=True)
        self.apply_colors()
    
    def update_workgroup_menu(self):
        # Workgroup menu is at index 5 (1-based: File=1, Edit=2, View=3, Tool=4, Workgroup=5, Help=6)
        self.menubar.entryconfig(5, label=f"Workgroup ({self.workgroup})")
        if hasattr(self, 'status_label'):
            self.status_label.config(
                text=f"TCF Finance Tool running. (C) 2026 {self.workgroup} Workgroup.  |  F11: Toggle Fullscreen  |  Esc: Exit Fullscreen"
            )
    
    def apply_colors(self):
        if self.color_on:
            bg = self.colors["main_bg"]
            fg = self.colors["main_fg"]
            bar_bg = self.colors["bar_bg"]
            bar_fg = self.colors["bar_fg"]
        else:
            bg = self.colors["mono_bg"]
            fg = self.colors["mono_fg"]
            bar_bg = self.colors["mono_fg"]
            bar_fg = self.colors["mono_bg"]
        
        self.root.configure(bg=bg)
        self.main_frame.configure(bg=bg)
        
        # Apply to all children that support it
        for widget in self.main_frame.winfo_children():
            try:
                if isinstance(widget, tk.Label):
                    widget.configure(bg=bg, fg=fg)
            except:
                pass
        
        self.status_frame.configure(bg=bar_bg)
        self.status_label.configure(bg=bar_bg, fg=bar_fg)
    
    def toggle_color(self):
        self.color_on = not self.color_on
        self.apply_colors()
        mode = "Color" if self.color_on else "Monochrome"
        self.set_status(f"Display mode: {mode}")
    
    def set_status(self, message):
        self.status_label.config(text=message)
        self.root.after(3000, lambda: self.status_label.config(
            text=f"TCF Finance Tool running. (C) 2026 {self.workgroup} Workgroup.  |  F11: Toggle Fullscreen  |  Esc: Exit Fullscreen"
        ))
    
    def new_document(self):
        popup = tk.Toplevel(self.root)
        popup.title("New Document")
        popup.geometry("350x320")
        popup.transient(self.root)
        popup.grab_set()
        
        # Center
        popup.update_idletasks()
        x = (self.root.winfo_screenwidth() - 350) // 2
        y = (self.root.winfo_screenheight() - 320) // 2
        popup.geometry(f"+{x}+{y}")
        
        tk.Label(popup, text="Select Document Type:", font=("Consolas", 12, "bold")).pack(pady=15)
        
        doc_types = [
            ("Spreadsheet Document", "spreadsheet"),
            ("Rich Text Document", "richtext"),
            ("ASCII Text Document", "ascii"),
            ("TCF Branded Guide", "guide"),
            ("Drawing Document", "drawing"),
        ]
        
        for label, doc_type in doc_types:
            btn = tk.Button(
                popup,
                text=label,
                width=30,
                font=("Consolas", 10),
                command=lambda t=doc_type, p=popup: self.create_document(t, p)
            )
            btn.pack(pady=5)
        
        tk.Button(popup, text="Cancel", command=popup.destroy).pack(pady=15)
    
    def create_document(self, doc_type, popup):
        popup.destroy()
        
        # Clear main frame
        for widget in self.main_frame.winfo_children():
            widget.destroy()
        
        self.current_doc_type = doc_type
        
        if doc_type == "spreadsheet":
            self.current_editor = SpreadsheetEditor(self.main_frame)
            self.current_editor.pack(fill=tk.BOTH, expand=True)
            self.set_status("New Spreadsheet created. Use =SUM(A1:A5) for formulas!")
            
        elif doc_type == "richtext":
            self.current_editor = TextEditor(self.main_frame, rich=True)
            self.current_editor.pack(fill=tk.BOTH, expand=True)
            self.set_status("New Rich Text Document created.")
            
        elif doc_type == "ascii":
            self.current_editor = TextEditor(self.main_frame, rich=False)
            self.current_editor.pack(fill=tk.BOTH, expand=True)
            self.set_status("New ASCII Text Document created.")
            
        elif doc_type == "guide":
            self.current_editor = TextEditor(self.main_frame, rich=True)
            self.current_editor.pack(fill=tk.BOTH, expand=True)
            # Pre-fill with TCF template
            template = f"""═══════════════════════════════════════════════
           {self.workgroup} WORKGROUP GUIDE
═══════════════════════════════════════════════

TITLE: [Enter Title Here]

DATE: [Enter Date]

AUTHOR: [Enter Author]

───────────────────────────────────────────────

SECTION 1: Introduction



───────────────────────────────────────────────

SECTION 2: Details



───────────────────────────────────────────────

SECTION 3: Conclusion



═══════════════════════════════════════════════
           (C) 2026 {self.workgroup} Workgroup
═══════════════════════════════════════════════
"""
            self.current_editor.set_content(template)
            self.set_status("New TCF Branded Guide created.")
        
        elif doc_type == "drawing":
            self.current_editor = DrawingEditor(self.main_frame)
            self.current_editor.pack(fill=tk.BOTH, expand=True)
            self.set_status("New Drawing created. Select a tool and draw!")
    
    def open_file(self):
        if self.current_doc_type == "spreadsheet":
            filename = filedialog.askopenfilename(
                title="Open Spreadsheet",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")]
            )
            if filename and self.current_editor:
                if self.current_editor.load_from_excel(filename):
                    self.set_status(f"Opened: {os.path.basename(filename)}")
        elif self.current_doc_type == "drawing":
            messagebox.showinfo("Open Drawing", "Drawing open not yet supported.\nCreate a new drawing instead!")
        else:
            filename = filedialog.askopenfilename(
                title="Open File",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if filename and self.current_editor:
                with open(filename, 'r') as f:
                    self.current_editor.set_content(f.read())
                self.current_editor.current_file = filename
                self.set_status(f"Opened: {os.path.basename(filename)}")
    
    def save_file(self):
        if not self.current_editor:
            messagebox.showinfo("Save", "No document open!")
            return
        
        if hasattr(self.current_editor, 'current_file') and self.current_editor.current_file:
            self._do_save(self.current_editor.current_file)
        else:
            self.save_as()
    
    def save_as(self):
        if not self.current_editor:
            messagebox.showinfo("Save", "No document open!")
            return
        
        if self.current_doc_type == "spreadsheet":
            filename = filedialog.asksaveasfilename(
                title="Save Spreadsheet",
                defaultextension=".xlsx",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")]
            )
        elif self.current_doc_type == "drawing":
            filename = filedialog.asksaveasfilename(
                title="Save Drawing",
                defaultextension=".ps",
                filetypes=[("PostScript", "*.ps"), ("EPS", "*.eps"), ("All files", "*.*")]
            )
        else:
            filename = filedialog.asksaveasfilename(
                title="Save File",
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
        
        if filename:
            self._do_save(filename)
    
    def _do_save(self, filename):
        if self.current_doc_type == "spreadsheet":
            if self.current_editor.save_to_excel(filename):
                self.set_status(f"Saved: {os.path.basename(filename)}")
        elif self.current_doc_type == "drawing":
            if self.current_editor.save_to_file(filename):
                self.set_status(f"Saved: {os.path.basename(filename)} (PostScript format)")
        else:
            with open(filename, 'w') as f:
                f.write(self.current_editor.get_content())
            self.current_editor.current_file = filename
            self.set_status(f"Saved: {os.path.basename(filename)}")
    
    def preferences(self):
        messagebox.showinfo("Preferences", "User preferences coming soon!")
    
    def show_calculator(self):
        calc = tk.Toplevel(self.root)
        calc.title("Calculator")
        calc.geometry("250x320")
        calc.resizable(False, False)
        
        display = tk.Entry(calc, font=("Consolas", 18), justify=tk.RIGHT)
        display.pack(fill=tk.X, padx=5, pady=5)
        
        def click(char):
            if char == '=':
                try:
                    result = eval(display.get())
                    display.delete(0, tk.END)
                    display.insert(0, str(result))
                except:
                    display.delete(0, tk.END)
                    display.insert(0, "Error")
            elif char == 'C':
                display.delete(0, tk.END)
            else:
                display.insert(tk.END, char)
        
        btn_frame = tk.Frame(calc)
        btn_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        buttons = [
            ['7', '8', '9', '/'],
            ['4', '5', '6', '*'],
            ['1', '2', '3', '-'],
            ['0', '.', '=', '+'],
            ['C']
        ]
        
        for row_idx, row in enumerate(buttons):
            for col_idx, char in enumerate(row):
                btn = tk.Button(
                    btn_frame,
                    text=char,
                    font=("Consolas", 14),
                    width=4,
                    height=2,
                    command=lambda c=char: click(c)
                )
                colspan = 4 if char == 'C' else 1
                btn.grid(row=row_idx, column=col_idx, columnspan=colspan, sticky="nsew", padx=1, pady=1)
        
        for i in range(4):
            btn_frame.columnconfigure(i, weight=1)
        for i in range(5):
            btn_frame.rowconfigure(i, weight=1)
    
    def set_workgroup(self):
        new_name = simpledialog.askstring(
            "Set Workgroup",
            f"Current workgroup: {self.workgroup}\n\nEnter new workgroup name:",
            parent=self.root
        )
        if new_name and len(new_name) <= 12:
            self.workgroup = new_name
            self.update_workgroup_menu()
            self.show_welcome()  # Refresh welcome screen
            self.set_status(f"Workgroup set to: {self.workgroup}")
        elif new_name and len(new_name) > 12:
            messagebox.showwarning("Warning", "Workgroup name must be 12 characters or less.")
    
    def workgroup_info(self):
        info = f"""═══ WORKGROUP INFO ═══

Name: {self.workgroup}
Status: Active
Members: --
Created: 2026

TCF Finance Tool
Workgroup Edition"""
        messagebox.showinfo("Workgroup Info", info)
    
    def show_about(self):
        about = f"""═══ TCF FINANCE TOOL ═══

Version 2.0 (Modern Port)

Original: IBM PCjr BASIC
Port: Python 3 + Tkinter

(C) 2026 {self.workgroup} Workgroup

─────────────────────────

Features:
• Spreadsheet with formulas
• Rich Text editing
• ASCII Text editing
• TCF Branded Guides
• Drawing program
• Calculator tool

─────────────────────────

Excel support: {"Yes (openpyxl)" if HAS_OPENPYXL else "No - run: pip install openpyxl"}"""
        messagebox.showinfo("About TCF Finance Tool", about)
    
    def run(self):
        self.root.mainloop()


def main():
    def start_app():
        app = TCFFinance()
        app.run()
    
    # Show splash screen first
    splash = SplashScreen(on_complete=start_app)
    splash.run()


if __name__ == "__main__":
    main()
